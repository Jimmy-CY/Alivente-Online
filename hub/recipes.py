"""hub/recipes.py - RA96, 20 Dec 2026. Recipes on the phone, in the one
Alivente app (design canvas, page Recipes; Demetri, 20 Dec: "I like Recipes
too").

    app/recipes/                 find: search, quick filters, tonight from
                                 the meal plan, favourites, cooked lately
    app/recipes/<id>/            one recipe: servings, nutrition, pantry
                                 ticks, favourite, the method
    app/recipes/<id>/cook/       cook mode: big steps, timers, screen on
    app/recipes/<id>/favourite/  (POST) favourite on/off   - your own
    app/recipes/<id>/cooked/     (POST) "I cooked it"     - your own

The same recipes as Personal -> Recipes on the computer, read the same way
(ingredient_rows, instruction_rows - RD-1's one read, here its fifth
reader). Favourites, pantry and "cooked" are each person's own. The meal
plan and the shopping list come in RA97, What can I make? and adding a
recipe in RA98.
"""
import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count, Max, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from pages.models import (CustomProtein, MealEntry, PantryStaple, Recipe,
                          RecipeCook, RecipeFavourite)

ACCENT, SOFT = '#A8492A', '#F8ECE6'
VIEW = 'auth.can_access_recipes'


def _ctx(**kw):
    kw.update({'accent': ACCENT, 'accent_soft': SOFT})
    return kw


def minutes(r):
    """The recipe's total time in minutes, or None."""
    if r.total_time:
        return r.total_time
    t = (r.prep_time or 0) + (r.cook_time or 0)
    return t or None


def hm(m):
    if not m:
        return ''
    if m < 60:
        return '%d min' % m
    return '%d h %02d' % (m // 60, m % 60) if m % 60 else '%d h' % (m // 60)


def tonight(user, today=None):
    """Today's planned meals with a recipe, in the person's own plan or a
    plan shared with them (pages.meal_calendar), dinner last."""
    from pages import meal_calendar as MC
    today = today or timezone.localdate()
    cals = MC.accessible(user)
    return list(MealEntry.objects.filter(date=today, recipe__isnull=False)
                .filter(Q(calendar__in=cals) | Q(calendar__isnull=True))
                .select_related('recipe').order_by('sort_order', 'meal_entry_id'))


def cooked_lately(user, n=5):
    rows = (RecipeCook.objects.filter(user=user).values('recipe')
            .annotate(times=Count('id'), last=Max('cooked_on')).order_by('-last')[:n])
    by_id = Recipe.objects.in_bulk([r['recipe'] for r in rows])
    return [{'r': by_id[x['recipe']], 'times': x['times'], 'last': x['last'],
             'sub': 'Cooked %s' % ('once' if x['times'] == 1 else '%d times' % x['times'])}
            for x in rows if x['recipe'] in by_id]


def favourites(user):
    return [f.recipe for f in RecipeFavourite.objects.filter(user=user)
            .select_related('recipe').order_by('recipe__recipe_name')]


QUICK = [('quick', 'Under 30 min'), ('veg', 'Vegetarian')]


def chips():
    """The quick filters: time, vegetarian, then the three proteins with
    the most recipes."""
    top = (CustomProtein.objects.annotate(n=Count('recipes')).filter(n__gt=0)
           .order_by('-n', 'name')[:3])
    return QUICK + [('p%d' % p.pk, p.name) for p in top]


def search(q, f):
    """Recipes where every word is in the name or an ingredient.

    RB01 - Demetri, 20 Dec, on "Chicken soup" listing Butternut Soup
    first: "How does the Search work?" Best first now - the whole phrase in
    the name, then every word in the name, then the rest - and a recipe
    found through an ingredient says which ("with chicken stock").
    """
    rs = Recipe.objects.all()
    words = [w for w in (q or '').split() if w][:5]
    for w in words:
        rs = rs.filter(Q(recipe_name__icontains=w) |
                       Q(recipe_ingredients__ingredient__name__icontains=w))
    if f == 'veg':
        rs = rs.filter(is_vegetarian=True)
    elif f and f.startswith('p') and f[1:].isdigit():
        rs = rs.filter(proteins__pk=int(f[1:]))
    rs = list(rs.distinct().prefetch_related('recipe_ingredients__ingredient'))
    if f == 'quick':
        rs = [r for r in rs if minutes(r) and minutes(r) <= 30]
    phrase = ' '.join(words).lower()

    def rank(r):
        name = r.recipe_name.lower()
        r.why = ''
        if not words:
            return (0, name)
        if phrase in name:
            return (0, name)
        missing = [w for w in words if w.lower() not in name]
        if not missing:
            return (1, name)
        hits = []
        for w in missing:
            for ri in r.recipe_ingredients.all():
                n = ri.ingredient.name
                if w.lower() in n.lower() and n not in hits:
                    hits.append(n)
                    break
        r.why = 'with ' + ', '.join(h.lower() for h in hits) if hits else ''
        return (2, name)
    return sorted(rs, key=rank)


@login_required
@permission_required(VIEW, raise_exception=True)
def find(request):
    q = (request.GET.get('q') or '').strip()[:80]
    f = request.GET.get('f') or ''
    every = request.GET.get('all') == '1'
    results = None
    if q or f or every:
        results = search(q, f)
    total = Recipe.objects.count()
    t = tonight(request.user)
    return render(request, 'hub/recipes/find.html', _ctx(
        q=q, f=f, every=every, results=results, total=total,
        chips=chips(), tonight=t[-1] if t else None,
        favs=favourites(request.user)[:12], lately=cooked_lately(request.user),
        hm=hm, tab='recipes'))


@login_required
@permission_required(VIEW, raise_exception=True)
def favourite_list(request):
    favs = favourites(request.user)
    return render(request, 'hub/recipes/favourites.html', _ctx(
        favs=favs, tab='favourites'))


# ---- one recipe -------------------------------------------------------------
def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def ingredient_view(r, user):
    """[(group, [row])] - each row with what scaling and ticking need."""
    from pages.views.recipes._recipe_read import ingredient_rows
    staple = set(PantryStaple.objects.filter(user=user).values_list('ingredient_id', flat=True))
    groups, order = {}, []
    for ing in ingredient_rows(r):
        g = ing.ingredient_group or ''
        if g not in groups:
            groups[g] = []
            order.append(g)
        u = ing.unit
        prep = (ing.preparation.name if ing.preparation_id and ing.preparation else '')
        note = ', '.join(x for x in (prep, ing.preparation_note or '') if x)
        groups[g].append({
            'amount': _num(ing.amount), 'shown': ing.get_amount_display(),
            'one': (u.abbreviation or u.name) if u else '',
            'many': (u.abbreviation_plural or u.abbreviation or u.name_plural or u.name) if u else '',
            'name': ing.ingredient.name, 'note': note,
            'have': ing.ingredient_id in staple,
        })
    out = [(g, groups[g]) for g in order]
    if not out:
        texts = list(r.text_ingredients.order_by('order'))
        if texts:
            out = [('', [{'amount': None, 'shown': '', 'one': '', 'many': '',
                          'name': t.ingredient_text, 'note': '', 'have': False} for t in texts])]
    return out


def nutrition(r):
    try:
        c = r.nutrition_cache
    except Exception:                                   # noqa: BLE001
        c = None
    # RA97 - Demetri, 20 Dec: "can we make the nutritional values per
    # 100g and not per serving?" Per 100 g, so recipes compare whatever
    # their servings - and it does not change with the servings stepper.
    if c is None or c.calories_per_100g is None:
        return None
    f = lambda v: None if v is None else round(float(v), 1 if float(v) < 10 else 0)  # noqa: E731
    g = lambda v: None if v is None else ('%g' % f(v))  # noqa: E731
    return {'kcal': g(c.calories_per_100g), 'protein': g(c.protein_per_100g),
            'carbs': g(c.carbs_per_100g), 'fat': g(c.fat_per_100g),
            'complete': c.is_complete}


@login_required
@permission_required(VIEW, raise_exception=True)
def recipe(request, pk):
    from pages.views.recipes._recipe_read import instruction_rows
    r = get_object_or_404(Recipe.objects.prefetch_related('proteins', 'courses'), recipe_id=pk)
    cooks = list(RecipeCook.objects.filter(recipe=r, user=request.user))
    try:
        serves = max(1, min(int(request.GET.get('s') or r.servings or 4), 50))
    except ValueError:
        serves = r.servings or 4
    return render(request, 'hub/recipes/recipe.html', _ctx(
        r=r, time=hm(minutes(r)), groups=ingredient_view(r, request.user),
        steps=list(instruction_rows(r)), serves=serves, base=r.servings or 4,
        nut=nutrition(r), fav=RecipeFavourite.objects.filter(user=request.user, recipe=r).exists(),
        cooks=cooks[:3], cooks_total=len(cooks), last=cooks[0] if cooks else None,
        tab='recipes'))


# ---- cook mode -------------------------------------------------------------
MINS = re.compile(r'(\d+)(?:\s*(?:-|to|\u2013)\s*(\d+))?\s*(?:min(?:ute)?s?\b|\u03bb\u03b5\u03c0\u03c4)', re.I)
HOURS = re.compile(r'(\d+(?:[.,]\d+)?)\s*(?:hours?|hrs?\b|\u03ce\u03c1)', re.I)


def step_minutes(s):
    """The minutes a step's timer starts at: its own estimate, else the
    longest time its words give ("10-12 minutes" -> 12), else None."""
    if s.time_estimate:
        return s.time_estimate
    text = s.instruction_text or ''
    best = 0
    for a, b in MINS.findall(text):
        best = max(best, int(b or a))
    for h in HOURS.findall(text):
        best = max(best, round(float(h.replace(',', '.')) * 60))
    return best or None


def for_step(text, names):
    """The ingredients a step's words mention, in recipe order."""
    low = (text or '').lower()
    out = []
    for n in names:
        key = n.lower()
        words = [w for w in re.split(r'[\s,()]+', key) if len(w) > 3]
        if key in low or (words and any(re.search(r'\b%s' % re.escape(w[:-1]), low) for w in words[-1:])):
            out.append(n)
    return out


@login_required
@permission_required(VIEW, raise_exception=True)
def cook(request, pk):
    from pages.views.recipes._recipe_read import instruction_rows
    r = get_object_or_404(Recipe, recipe_id=pk)
    try:
        serves = max(1, min(int(request.GET.get('s') or r.servings or 4), 50))
    except ValueError:
        serves = r.servings or 4
    groups = ingredient_view(r, request.user)
    names = [i['name'] for _, rows in groups for i in rows]
    steps = [{'n': i + 1, 'text': s.instruction_text, 'group': s.instruction_group or '',
              'mins': step_minutes(s), 'uses': for_step(s.instruction_text, names)}
             for i, s in enumerate(instruction_rows(r))]
    return render(request, 'hub/recipes/cook.html', _ctx(
        r=r, steps=steps, serves=serves, base=r.servings or 4, groups=groups,
        today=timezone.localdate()))


# ---- your own: favourite, cooked ---------------------------------------------
@login_required
@permission_required(VIEW, raise_exception=True)
@require_POST
def favourite(request, pk):
    r = get_object_or_404(Recipe, recipe_id=pk)
    f, made = RecipeFavourite.objects.get_or_create(user=request.user, recipe=r)
    if not made:
        f.delete()
    return JsonResponse({'favourite': made})


@login_required
@permission_required(VIEW, raise_exception=True)
@require_POST
def cooked(request, pk):
    r = get_object_or_404(Recipe, recipe_id=pk)
    try:
        rating = int(request.POST.get('rating') or 0)
    except ValueError:
        rating = 0
    RecipeCook.objects.create(
        user=request.user, recipe=r, cooked_on=timezone.localdate(),
        rating=rating if 1 <= rating <= 5 else None,
        note=' '.join((request.POST.get('note') or '').split())[:200])
    messages.success(request, 'Saved \u2013 cooked today. Enjoy!')
    return redirect('hub:recipe', pk=r.recipe_id)


# ---- a recipe as a PDF, to send --------------------------------------------------
# RB02, 21 Dec 2026 - Demetri: "I want the ability to be able to forward a
# recipe from the App to a Whatsapp or a email, in PDF format". The
# computer's own PDF (recipe_pdf.html, the same read), at the servings
# chosen on the phone; the phone's share sheet sends it, as the person.
FRACS = [(0.125, '\u215b'), (0.25, '\u00bc'), (1 / 3, '\u2153'), (0.5, '\u00bd'),
         (2 / 3, '\u2154'), (0.75, '\u00be')]


def nice(v):
    if v >= 20:
        return str(int(round(v)))
    w, f = int(v), v - int(v)
    if f < 0.06:
        return str(w or '\u215b')
    if f > 0.94:
        return str(w + 1)
    for x, s in FRACS:
        if abs(f - x) < 0.06:
            return ('%d' % w if w else '') + s
    return ('%.1f' % v).rstrip('0').rstrip('.')


@login_required
@permission_required(VIEW, raise_exception=True)
def recipe_pdf(request, pk):
    import os
    from django.conf import settings
    from django.http import HttpResponse
    from django.template.loader import get_template
    from django.utils.text import slugify
    from xhtml2pdf import pisa
    from pages.views.recipes._recipe_read import ingredient_rows, instruction_rows
    r = get_object_or_404(Recipe.objects.prefetch_related('courses', 'categories', 'proteins'), recipe_id=pk)
    base = r.servings or 4
    try:
        serves = max(1, min(int(request.GET.get('s') or base), 50))
    except ValueError:
        serves = base
    ings = ingredient_rows(r)
    if serves != base:
        k = serves / base
        for ing in ings:
            if ing.amount is not None:
                ing.formatted_amount = nice(float(ing.amount) * k)
                ing.weight_equivalent = None          # worked out for the recipe's own servings
        r.servings = serves                           # shown on the PDF; never saved
    html = get_template('recipe_pdf.html').render({'recipe': r, 'ingredients': ings,
                                                   'instructions': instruction_rows(r)})

    def link_callback(uri, rel):
        for url, root in ((getattr(settings, 'MEDIA_URL', ''), getattr(settings, 'MEDIA_ROOT', '')),
                          (getattr(settings, 'STATIC_URL', ''), getattr(settings, 'STATIC_ROOT', ''))):
            if url and root and uri.startswith(url):
                path = os.path.join(root, uri[len(url):])
                if os.path.isfile(path):
                    return path
        return uri

    name = '%s.pdf' % (slugify(r.recipe_name) or 'recipe')
    resp = HttpResponse(content_type='application/pdf')
    resp['Content-Disposition'] = 'inline; filename="%s"' % name
    if pisa.CreatePDF(html, dest=resp, link_callback=link_callback).err:
        return HttpResponse('The PDF could not be made.', status=500)
    return resp
