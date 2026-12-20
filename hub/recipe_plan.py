"""hub/recipe_plan.py - RA97, 20 Dec 2026. The meal plan and the shopping
list on the phone (design canvas: Recipes - this week's plan, shopping
list).

    app/recipes/plan/                 the week, a day at a row
    app/recipes/plan/add/?d=          put a recipe (or a note) on a day
    app/recipes/plan/meal/<id>/       one meal: servings, move, remove
    app/recipes/plan/menu/            stamp a saved menu onto the week
    app/recipes/shopping/             the week's shopping list by aisle,
                                      ticked off in the shop
    app/recipes/shopping/tick/        (POST) tick / untick  - shared

The same plan as Personal -> Recipes -> Meal planner on the computer: the
person's own meal plan or one shared with them (pages.meal_calendar - the
one chosen is remembered, as on the computer). The list is the planner's
own (aggregate_meal_entries: shopping units, rounding up, leftovers and
notes not bought twice), less the person's pantry staples. Ticks belong to
the plan and the week, so everyone shopping from the same plan sees the
same ticks (hub.ShopTick).

Viewing needs Recipes access; changing the plan needs Recipes edit rights,
as on the computer.
"""
import datetime as dt
import re
from collections import OrderedDict
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db import transaction
from django.db.models import Max, Q
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from pages import meal_calendar as MC
from pages.models import MealEntry, Menu, PantryStaple, Recipe, RecipeFavourite

from .recipes import ACCENT, SOFT, VIEW, hm, minutes

EDIT = 'auth.can_edit_recipes'
MENU_MAX_DAYS = 92


def _ctx(**kw):
    kw.update({'accent': ACCENT, 'accent_soft': SOFT})
    return kw


def monday(d):
    return d - dt.timedelta(days=d.weekday())


def _day(s, fallback=None):
    try:
        return dt.date.fromisoformat((s or '').strip()[:10])
    except ValueError:
        return fallback


def calendar(request):
    """(the plan this request is about, every plan they can open)."""
    return MC.choose(request)


def entries(cal):
    return (MealEntry.objects.filter(Q(calendar=cal) | Q(calendar__isnull=True))
            .select_related('recipe'))


def short(d, today):
    if d == today:
        return 'Today'
    if d == today + dt.timedelta(days=1):
        return 'Tomorrow'
    return '%s %d %s' % (d.strftime('%a'), d.day, d.strftime('%b'))


# ---- the week ----------------------------------------------------------------
@login_required
@permission_required(VIEW, raise_exception=True)
def plan(request):
    cal, cals = calendar(request)
    today = timezone.localdate()
    # From today, as the design does ("20 - 26 Dec"): on a Sunday a
    # Monday-to-Sunday week would hide tomorrow.
    start = _day(request.GET.get('w'), today)
    end = start + dt.timedelta(days=6)
    rows = list(entries(cal).filter(date__gte=start, date__lte=end)
                .order_by('date', 'sort_order', 'meal_entry_id'))
    days = []
    for i in range(7):
        d = start + dt.timedelta(days=i)
        days.append({'d': d, 'today': d == today, 'meals': [e for e in rows if e.date == d]})
    return render(request, 'hub/recipes/plan.html', _ctx(
        cal=cal, cals=cals, days=days, start=start, end=end,
        prev=(start - dt.timedelta(days=7)).isoformat(), next=(start + dt.timedelta(days=7)).isoformat(),
        this_week=start == today, count=len(rows),
        can_edit=request.user.has_perm(EDIT), tab='plan'))


def _last(cal, when):
    return entries(cal).filter(date=when).aggregate(Max('sort_order'))['sort_order__max'] or 0


def _back_to_week(d):
    today = timezone.localdate()
    start = today if today <= d <= today + dt.timedelta(days=6) else d
    return '%s?w=%s' % (reverse('hub:recipe_plan'), start.isoformat())


@login_required
@permission_required(EDIT, raise_exception=True)
def add(request):
    cal, cals = calendar(request)
    today = timezone.localdate()
    when = _day(request.GET.get('d') or request.POST.get('d'), today)
    if request.method == 'POST':
        note = ' '.join((request.POST.get('note') or '').split())[:200]
        rid = request.POST.get('recipe_id')
        recipe = Recipe.objects.filter(recipe_id=rid).first() if rid else None
        if recipe is None and not note:
            messages.error(request, 'Choose a recipe, or type a note.')
            return redirect('%s?d=%s' % (reverse('hub:recipe_plan_add'), when.isoformat()))
        try:
            serves = int(request.POST.get('servings') or 0)
        except ValueError:
            serves = 0
        serves = min(99, serves) if serves > 0 else 0
        if not serves:
            serves = (recipe.servings if recipe else None) or 4
        MealEntry.objects.create(calendar=cal, date=when, recipe=recipe, note=note if not recipe else '',
                                 servings=serves, sort_order=_last(cal, when) + 1, created_by=request.user)
        messages.success(request, '%s added to %s.' % (recipe.recipe_name if recipe else note, short(when, today)))
        return redirect(_back_to_week(when))
    q = (request.GET.get('q') or '').strip()[:80]
    if q:
        rs = Recipe.objects.all()
        for w in q.split()[:5]:
            rs = rs.filter(Q(recipe_name__icontains=w) | Q(recipe_ingredients__ingredient__name__icontains=w))
        found = list(rs.distinct().order_by('recipe_name')[:40])
    else:
        found = None
    favs = [f.recipe for f in RecipeFavourite.objects.filter(user=request.user)
            .select_related('recipe').order_by('recipe__recipe_name')]
    recent = list(Recipe.objects.filter(meal_entries__in=entries(cal).filter(
        date__gte=today - dt.timedelta(days=42))).distinct().order_by('recipe_name')[:12])
    return render(request, 'hub/recipes/plan_add.html', _ctx(
        when=when, label=short(when, today), q=q, found=found, favs=favs, recent=recent,
        hm=hm, minutes=minutes, tab='plan'))


def _meal(request, cal, pk):
    e = entries(cal).filter(meal_entry_id=pk).first()
    if e is None:
        raise Http404()
    return e


@login_required
@permission_required(VIEW, raise_exception=True)
def meal(request, pk):
    cal, cals = calendar(request)
    e = _meal(request, cal, pk)
    can = request.user.has_perm(EDIT)
    if request.method == 'POST':
        if not can:
            raise Http404()
        act = request.POST.get('action')
        if act == 'remove':
            what, when = (e.recipe.recipe_name if e.recipe else e.note or 'Meal'), e.date
            e.delete()
            messages.success(request, 'Removed %s.' % what)
            return redirect(_back_to_week(when))
        if act == 'servings':
            try:
                e.servings = max(1, min(99, int(request.POST.get('servings'))))
                e.save(update_fields=['servings', 'updated_at'])
            except (TypeError, ValueError):
                pass
            return JsonResponse({'servings': e.servings})
        if act == 'move':
            to = _day(request.POST.get('to'))
            if to and to != e.date:
                e.date, e.sort_order = to, _last(cal, to) + 1
                e.save(update_fields=['date', 'sort_order', 'updated_at'])
                messages.success(request, 'Moved to %s.' % short(to, timezone.localdate()))
            return redirect(_back_to_week(e.date))
    return render(request, 'hub/recipes/plan_meal.html', _ctx(
        e=e, can_edit=can, when=short(e.date, timezone.localdate()), tab='plan'))


@login_required
@permission_required(EDIT, raise_exception=True)
def menu(request):
    cal, cals = calendar(request)
    today = timezone.localdate()
    onto = _day(request.GET.get('onto') or request.POST.get('onto'), today)
    if request.method == 'POST':
        m = Menu.objects.prefetch_related('items__recipe').filter(menu_id=request.POST.get('menu_id')).first()
        if m is None:
            messages.error(request, 'That menu no longer exists.')
            return redirect('hub:recipe_plan_menu')
        made, tails = 0, {}
        with transaction.atomic():
            for it in m.items.all():
                if not 0 <= it.day_index < MENU_MAX_DAYS:
                    continue
                when = onto + dt.timedelta(days=it.day_index)
                if when not in tails:
                    tails[when] = _last(cal, when)
                tails[when] += 1
                MealEntry.objects.create(calendar=cal, date=when, recipe=it.recipe, note=it.note,
                                         servings=it.servings, sort_order=tails[when], created_by=request.user)
                made += 1
        messages.success(request, 'Added %d meal%s from \u201c%s\u201d.' % (made, '' if made == 1 else 's', m.name))
        return redirect(_back_to_week(onto))
    menus = list(Menu.objects.prefetch_related('items').order_by('name'))
    for m in menus:
        m.n = len(m.items.all())
        m.days = max((i.day_index for i in m.items.all()), default=0) + 1
    return render(request, 'hub/recipes/plan_menu.html', _ctx(
        menus=menus, onto=onto, tab='plan'))


# ---- the shopping list ---------------------------------------------------------
def shopping_rows(cal, start, end, user):
    es = list(entries(cal).filter(date__gte=start, date__lte=end)
              .prefetch_related('recipe__recipe_ingredients__ingredient__category',
                                'recipe__recipe_ingredients__ingredient__default_unit',
                                'recipe__recipe_ingredients__unit'))
    return rows_for(es, user)


class OneMeal:
    """RA98 - one recipe at N servings, shaped as a MealEntry for the
    planner's own list (Demetri, 20 Dec: "generate the shopping list for one
    recipe (when I am viewing it)")."""
    leftover_of_id = None

    def __init__(self, recipe, servings):
        self.recipe = recipe
        self.servings = servings
        self.servings_multiplier = Decimal(servings) / Decimal(recipe.servings or 4)

    @property
    def counts_on_shopping_list(self):
        return True


def rows_for(es, user):
    """([(aisle, [{'key', 'name', 'qty', 'pantry'}])], the pantry staples on
    it). RA97 - Demetri, 20 Dec: "I don't want pantry items to be
    automatically removed from the shopping list. They need to be ticked
    off by the user." So they stay, marked "in pantry", unticked."""
    from pages.views.recipes.meal_planning import aggregate_meal_entries
    cats, *_rest = aggregate_meal_entries(es)
    staples = {n.lower() for n in PantryStaple.objects.filter(user=user)
               .values_list('ingredient__name', flat=True)}
    out, skipped = [], set()
    # Lines the planner's list can only warn about are counted here, in
    # the recipe's own unit: no unit at all ("4 large tomatoes"), or an
    # ingredient with no shopping unit set up yet. A shop needs them.
    loose = OrderedDict()
    for e in es:
        if not e.counts_on_shopping_list:
            continue
        mult = e.servings_multiplier
        for ri in e.recipe.recipe_ingredients.all():
            ing = ri.ingredient
            if ri.unit_id and ing.default_unit_id:
                continue
            cat = ing.category.name if ing.category_id and ing.category else 'Other'
            u = ri.unit
            k = (cat, ing.name, (u.abbreviation or u.name) if u else '',
                 (u.abbreviation_plural or u.abbreviation or u.name_plural or u.name) if u else '')
            loose[k] = loose.get(k, Decimal('0')) + Decimal(ri.amount or 0) * mult
    merged = OrderedDict()
    for cat, items in cats.items():
        for it in items:
            merged.setdefault(cat, []).append((it['ingredient'], '%s %s' % (_n(it['quantity']), it['unit'])))
    for (cat, name, one, many), qty in loose.items():
        if qty > 0:
            q = _up(qty)
            unit = (many if q > 1 else one)
            merged.setdefault(cat, []).append((name, ('%s %s' % (_n(q), unit)).strip()))
    for cat in sorted(merged, key=lambda c: (c == 'Other', c)):
        items = []
        for name, qty in sorted(merged[cat], key=lambda x: x[0].lower()):
            have = name.lower() in staples
            if have:
                skipped.add(name)
            items.append({'key': key(name, qty), 'name': name[:1].upper() + name[1:], 'qty': qty,
                          'pantry': have})
        if items:
            out.append((cat, items))
    return out, sorted(skipped, key=str.lower)


def _up(q):
    q = float(q)
    return int(q) if q == int(q) else (int(q) + 1 if q > 1 else round(q, 2))


FRACTIONS = {0.25: '\u00bc', 0.5: '\u00bd', 0.75: '\u00be'}


def _n(q):
    try:
        f = float(q)
    except (TypeError, ValueError):
        return str(q)
    if f == int(f):
        return str(int(f))
    whole, part = int(f), round(f - int(f), 2)
    if part in FRACTIONS:
        return ('%d' % whole if whole else '') + FRACTIONS[part]
    return ('%.2f' % f).rstrip('0').rstrip('.')


def key(name, qty):
    """A tick's name: the item and its amount, so a changed amount is a new
    line to buy rather than one already ticked."""
    return re.sub(r'\s+', ' ', ('%s|%s' % (name, qty)).lower())[:200]


@login_required
@permission_required(VIEW, raise_exception=True)
def shopping(request):
    from .models import ShopTick
    cal, cals = calendar(request)
    today = timezone.localdate()
    start = _day(request.GET.get('w'), today)
    end = start + dt.timedelta(days=6)
    aisles, skipped = shopping_rows(cal, start, end, request.user)
    ticked = set(ShopTick.objects.filter(calendar=cal, week=start).values_list('key', flat=True))
    total = sum(len(i) for _, i in aisles)
    done = sum(1 for _, i in aisles for x in i if x['key'] in ticked)
    if request.GET.get('state') == '1':
        return JsonResponse({'ticked': sorted(ticked)})
    text = 'Shopping %s \u2013 %s' % (start.strftime('%d %b').lstrip('0'), end.strftime('%d %b').lstrip('0'))
    return render(request, 'hub/recipes/shopping.html', _ctx(
        cal=cal, cals=cals, aisles=aisles, skipped=skipped, ticked=ticked, start=start, end=end,
        total=total, done=done, text=text,
        prev=(start - dt.timedelta(days=7)).isoformat(), next=(start + dt.timedelta(days=7)).isoformat(),
        tab='shopping'))


@login_required
@permission_required(VIEW, raise_exception=True)
def recipe_list(request, pk):
    from django.shortcuts import get_object_or_404
    r = get_object_or_404(Recipe, recipe_id=pk)
    try:
        serves = max(1, min(99, int(request.GET.get('s') or r.servings or 4)))
    except ValueError:
        serves = r.servings or 4
    aisles, staples = rows_for([OneMeal(r, serves)], request.user)
    return render(request, 'hub/recipes/shopping.html', _ctx(
        one=r, serves=serves, aisles=aisles, skipped=staples, ticked=set(),
        total=sum(len(i) for _, i in aisles), done=0,
        text='Shopping for %s (serves %d)' % (r.recipe_name, serves), tab='recipes'))


@login_required
@permission_required(VIEW, raise_exception=True)
@require_POST
def tick(request):
    from .models import ShopTick
    cal, cals = calendar(request)
    week = _day(request.POST.get('w'), timezone.localdate())
    k = (request.POST.get('key') or '')[:200]
    if not k:
        raise Http404()
    if request.POST.get('on') == '1':
        ShopTick.objects.get_or_create(calendar=cal, week=week, key=k, defaults={'by': request.user})
    else:
        ShopTick.objects.filter(calendar=cal, week=week, key=k).delete()
    return JsonResponse({'ok': True})
