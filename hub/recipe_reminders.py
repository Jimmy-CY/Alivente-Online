"""hub/recipe_reminders.py - RB01, 20 Dec 2026. Recipes on the phone,
through the Alivente app's notifications (switch: Recipes).

Once an evening (18:00-20:00, the server's time zone), for each meal plan
with something on it tomorrow: what is planned, and what to take out of the
freezer tonight - the meat and fish in tomorrow's recipes. It goes to
everyone on that plan (Demetri, 20 Dec: "Everyone on that meal plan") - its
owner and the people it is shared with - who have Recipes access. Sent once
per person, plan and day (study.ReminderSent).
"""
import datetime as dt
import re

from django.utils import timezone

FROZEN = re.compile(r'\b(chicken|beef|pork|lamb|mince|minced|veal|turkey|duck|sausages?|bacon|'
                    r'fish|salmon|cod|tuna|haddock|sea ?bass|bream|prawns?|shrimps?|calamari|squid|'
                    r'octopus|mussels|steaks?|chops?|ribs|fillets?|thighs?|breasts?|drumsticks?|wings?)\b', re.I)
FROZEN_AISLES = ('meat', 'fish', 'seafood', 'poultry', 'frozen')


def defrost(entries):
    """Names of tomorrow's ingredients that usually live in the freezer."""
    out = []
    for e in entries:
        if not (e.recipe_id and e.counts_on_shopping_list):
            continue
        for ri in e.recipe.recipe_ingredients.all():
            ing = ri.ingredient
            cat = (ing.category.name if ing.category_id and ing.category else '').lower()
            if any(a in cat for a in FROZEN_AISLES) or FROZEN.search(ing.name):
                if ing.name not in out:
                    out.append(ing.name)
    return out


def words(entries):
    meals = []
    for e in entries:
        if e.recipe_id:
            meals.append('%s (%d)' % (e.recipe.recipe_name, e.servings) if e.servings else e.recipe.recipe_name)
        elif e.note:
            meals.append(e.note)
    line = 'Tomorrow: %s.' % ', '.join(meals)
    ice = defrost(entries)
    if ice:
        line += ' Take out to defrost tonight: %s.' % ', '.join(ice[:5])
    return line, ice


def people(cal):
    from .recipes import VIEW
    out = [cal.owner] + list(cal.shared_with.all())
    seen, ok = set(), []
    for u in out:
        if u and u.is_active and u.pk not in seen and u.has_perm(VIEW):
            seen.add(u.pk)
            ok.append(u)
    return ok


def run(now=None, dry_run=False, write=print, push_ok=True):
    from pages.models import MealCalendar, MealEntry
    from study.models import ReminderSent
    from . import notify as N
    now = timezone.localtime(now or timezone.now())
    if not (dt.time(18, 0) <= now.time() < dt.time(20, 0)):
        return 0
    tomorrow = now.date() + dt.timedelta(days=1)
    sent = 0
    for cal in MealCalendar.objects.select_related('owner').prefetch_related('shared_with'):
        es = list(MealEntry.objects.filter(calendar=cal, date=tomorrow)
                  .select_related('recipe').prefetch_related('recipe__recipe_ingredients__ingredient__category')
                  .order_by('sort_order', 'meal_entry_id'))
        if not es:
            continue
        text, ice = words(es)
        title = 'Defrost tonight' if ice else 'Tomorrow\u2019s meals'
        for u in people(cal):
            key = 'meal:%d:%s' % (cal.pk, tomorrow.isoformat())
            if ReminderSent.objects.filter(user=u, key=key).exists():
                continue
            if dry_run:
                write('Recipes: would tell %s - %s' % (u.username, text))
                continue
            if not push_ok:
                continue
            if N.send_to_user(u, 'recipes', title, text,
                              '/app/recipes/plan/?calendar=%d' % cal.pk, 'meal-%d' % cal.pk):
                sent += 1
            ReminderSent.objects.get_or_create(user=u, key=key)
    return sent
