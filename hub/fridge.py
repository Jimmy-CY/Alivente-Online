"""hub/fridge.py - RB03, 21 Dec 2026. What can I make?, starting from what you
have.

Demetri, 21 Dec: "The what can I make part is a bit confusing. The pills
under the search bar... Then, like if i choose boneless, skinless thighs
instead of chicken in general??" Decided the same morning:

  * nothing is shown until something is added under "I have";
  * only recipes that use at least one of the things added are shown;
  * the quick buttons (Chicken, Pork...) are things you HAVE, and ask
    "Any chicken" or a cut. "Any" counts every chicken ingredient as a full
    match; a cut counts itself fully and the other cuts as a swap.

Pantry staples still count as there (they fill in the rest of a recipe);
ingredient families set on the computer still give a swap; scoring weighs
ingredients as the computer's engine does (idf; pages.services.wcim).
"""
import re

from django.db.models import Count

from pages.models import Ingredient, PantryStaple, Recipe

SWAP = 0.7

# key, label, words that make an ingredient one of these
GROUPS = [
    ('chicken', 'Chicken', ['chicken']),
    ('pork', 'Pork', ['pork', 'bacon', 'ham', 'gammon', 'sausage', 'sausages', 'chorizo', 'pancetta', 'loukanika']),
    ('beef', 'Beef', ['beef', 'steak', 'steaks', 'brisket', 'veal']),
    ('lamb', 'Lamb', ['lamb', 'mutton']),
    ('mince', 'Mince', ['mince', 'minced']),
    ('fish', 'Fish & seafood', ['fish', 'salmon', 'cod', 'tuna', 'haddock', 'sea bass', 'seabass', 'bream',
                                'trout', 'sardines', 'anchovies', 'prawn', 'prawns', 'shrimp', 'shrimps',
                                'calamari', 'squid', 'octopus', 'mussels', 'swordfish']),
    ('eggs', 'Eggs', ['egg', 'eggs']),
]
GROUP_LABEL = {k: n for k, n, _ in GROUPS}


def in_group(name, key):
    words = dict((k, w) for k, _, w in GROUPS)[key]
    low = (name or '').lower()
    return any(re.search(r'\b%s\b' % re.escape(w), low) for w in words)


def members(key):
    """Every ingredient that is one of these (by its name)."""
    return [i for i in Ingredient.objects.all() if in_group(i.name, key)]


def cuts(key):
    """The ingredients of a group that recipes use, most used first."""
    ids = [i.ingredient_id for i in members(key)]
    return list(Ingredient.objects.filter(ingredient_id__in=ids)
                .annotate(n=Count('recipeingredient__recipe', distinct=True))
                .filter(n__gt=0).order_by('-n', 'name'))


def groups_of(ing):
    return [k for k, _, _ in GROUPS if in_group(ing.name, k)]


def match(user, picked_ids, any_groups, dish=''):
    """[{'recipe', 'pct', 'missing', 'swaps', 'mine'}], best first - only
    recipes that use at least one thing you added."""
    from pages.services import wcim
    picked = {i.ingredient_id: i for i in Ingredient.objects.filter(ingredient_id__in=picked_ids)}
    full = set(picked)                                  # counts fully, and is "yours"
    for g in any_groups:
        full |= {i.ingredient_id for i in members(g)}
    if not full:
        return []
    swap_from = {}                                      # ingredient id -> the cut you have
    for i in picked.values():
        for g in groups_of(i):
            for m in members(g):
                if m.ingredient_id not in full:
                    swap_from.setdefault(m.ingredient_id, i.name)
    fam = {}                                            # family id -> a name you have
    for i in Ingredient.objects.filter(ingredient_id__in=full, family__isnull=False):
        fam.setdefault(i.family_id, i.name)
    staples = set(PantryStaple.objects.filter(user=user).values_list('ingredient_id', flat=True))

    qs = Recipe.objects.all()
    if dish:
        qs = wcim.filter_by_anchors(qs, [dish])
    qs = qs.prefetch_related('recipe_ingredients__ingredient').distinct()
    out = []
    for r in qs:
        have = total = 0.0
        missing, swaps, mine = [], [], False
        seen = set()
        for ri in r.recipe_ingredients.all():
            ing = ri.ingredient
            if ing.ingredient_id in seen:
                continue
            seen.add(ing.ingredient_id)
            w = ing.idf or 1.0
            total += w
            if ing.ingredient_id in full:
                have += w
                mine = True
            elif ing.ingredient_id in staples:
                have += w
            elif ing.ingredient_id in swap_from:
                have += w * SWAP
                mine = True
                swaps.append('%s \u2013 you have %s' % (ing.name, swap_from[ing.ingredient_id].lower()))
            elif ing.family_id and ing.family_id in fam:
                have += w * SWAP
                mine = True
                swaps.append('%s \u2013 you have %s' % (ing.name, fam[ing.family_id].lower()))
            else:
                missing.append(ing.name)
        if not mine or not total:
            continue
        score = have / total
        if score < 0.4:
            continue
        out.append({'recipe': r, 'score': score, 'pct': int(round(100 * min(1.0, score))),
                    'missing': missing, 'swaps': swaps})
    out.sort(key=lambda x: (-x['score'], len(x['missing']), x['recipe'].recipe_name.lower()))
    return out
