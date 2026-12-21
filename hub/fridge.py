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
    """RB04 - Demetri, 21 Dec, with chicken thighs, cream and spinach added
    and meringues on top: "This does not look correct???" Ranked now by
    what of YOURS a recipe uses: your main thing (chicken, pork, fish... -
    added with a quick button, or typed and one of those) first, then how
    many of your things, then how complete it is. Each says what it uses."""
    """[{'recipe', 'pct', 'missing', 'swaps', 'mine'}], best first - only
    recipes that use at least one thing you added."""
    from pages.services import wcim
    picked = {i.ingredient_id: i for i in Ingredient.objects.filter(ingredient_id__in=picked_ids)}
    full = set(picked)                                  # counts fully, and is "yours"
    label = {i: picked[i].name for i in picked}         # what each of yours is called
    main = {i for i, ing in picked.items() if groups_of(ing)}
    for g in any_groups:
        for m in members(g):
            full.add(m.ingredient_id)
            main.add(m.ingredient_id)
            label.setdefault(m.ingredient_id, 'any ' + GROUP_LABEL[g].lower())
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
        seen, uses, uses_main = set(), [], False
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
                uses_main = uses_main or ing.ingredient_id in main
                name = label.get(ing.ingredient_id, ing.name)
                if name not in uses:
                    uses.append(name)
            elif ing.ingredient_id in staples:
                have += w
            elif ing.ingredient_id in swap_from:
                have += w * SWAP
                mine = True
                uses_main = True
                if swap_from[ing.ingredient_id] not in uses:
                    uses.append(swap_from[ing.ingredient_id])
                swaps.append('%s \u2013 you have %s' % (ing.name, swap_from[ing.ingredient_id].lower()))
            elif ing.family_id and ing.family_id in fam:
                have += w * SWAP
                mine = True
                if fam[ing.family_id] not in uses:
                    uses.append(fam[ing.family_id])
                swaps.append('%s \u2013 you have %s' % (ing.name, fam[ing.family_id].lower()))
            else:
                missing.append(ing.name)
        if not mine or not total:
            continue
        score = have / total
        if score < 0.4:
            continue
        out.append({'recipe': r, 'score': score, 'pct': int(round(100 * min(1.0, score))),
                    'missing': missing, 'swaps': swaps, 'uses': uses, 'main': uses_main})
    out.sort(key=lambda x: (not x['main'], -len(x['uses']), -x['score'], len(x['missing']),
                            x['recipe'].recipe_name.lower()))
    return out


# ===========================================================================
# RB05, 21 Dec 2026 - the guided steps, on the phone and on the computer
# (design canvas, page "What can I make?"; Demetri: "Looks perfect").
#
#   1  What's the main thing?   one choice: a group, Vegetarian, Dessert or
#                                Anything
#   2  Which chicken?           Any, or tick the cuts you have (groups only)
#   3  What else do you have?   the ingredients most used with it, ticked
#   =  Make it now / Almost there / Worth a shop - by what is missing
#
# A selection travels in the address: main=chicken&c=<id>&c=<id>&any=1&x=<id>
# Pantry staples count quietly and are never listed as missing.
# ===========================================================================
MAINS_EXTRA = [('vegetarian', 'Vegetarian', ''), ('dessert', 'Dessert', ''), ('anything', 'Anything', 'Surprise me')]
ALMOST = 2                       # missing 1-2: Almost there; 3 or more: Worth a shop
SHOP_MAX = 6                     # more missing than this is not worth showing
GROUP_ICON = {'chicken': 'fa-drumstick-bite', 'pork': 'fa-bacon', 'beef': 'fa-hamburger', 'lamb': 'fa-drumstick-bite',
              'mince': 'fa-blender', 'fish': 'fa-fish', 'eggs': 'fa-egg', 'vegetarian': 'fa-leaf',
              'dessert': 'fa-cookie-bite', 'anything': 'fa-utensils'}


class Pick:
    """One selection, read from the address."""

    def __init__(self, get):
        if not hasattr(get, 'getlist'):            # a plain dict, in code
            from django.http import QueryDict
            q = QueryDict(mutable=True)
            for k, v in get.items():
                q.setlist(k, [str(i) for i in v] if isinstance(v, (list, tuple)) else [str(v)])
            get = q
        self.main = get.get('main') or ''
        if self.main not in GROUP_LABEL and self.main not in ('vegetarian', 'dessert', 'anything'):
            self.main = ''
        self.any = get.get('any') == '1'
        self.cuts = [int(c) for c in get.getlist('c') if str(c).isdigit()][:20]
        self.extras = [int(x) for x in get.getlist('x') if str(x).isdigit()][:40]

    @property
    def is_group(self):
        return self.main in GROUP_LABEL

    @property
    def label(self):
        return GROUP_LABEL.get(self.main) or dict((k, n) for k, n, _ in MAINS_EXTRA).get(self.main, '')

    def query(self, **more):
        from urllib.parse import urlencode
        q = [('main', self.main)] if self.main else []
        if self.any:
            q.append(('any', '1'))
        q += [('c', c) for c in self.cuts] + [('x', x) for x in self.extras]
        q += list(more.items())
        return urlencode(q)

    def main_ids(self):
        """The ingredients that ARE your main thing (full credit)."""
        if not self.is_group:
            return set()
        if self.any or not self.cuts:
            return {i.ingredient_id for i in members(self.main)}
        return set(self.cuts)

    def words(self):
        """'chicken thighs, breasts', 'any chicken', 'vegetarian'."""
        if self.is_group:
            if self.any or not self.cuts:
                return 'any ' + self.label.lower()
            return ', '.join(i.name.lower() for i in Ingredient.objects.filter(ingredient_id__in=self.cuts))
        return self.label.lower()


def main_counts():
    """How many recipes each main thing has - for the tiles."""
    from pages.services import wcim
    out = {}
    for k, _, _ in GROUPS:
        ids = [i.ingredient_id for i in members(k)]
        out[k] = Recipe.objects.filter(recipe_ingredients__ingredient__in=ids).distinct().count()
    out['vegetarian'] = wcim.filter_by_anchors(Recipe.objects.all(), ['vegetarian']).count()
    out['dessert'] = wcim.filter_by_anchors(Recipe.objects.all(), ['dessert']).count()
    out['anything'] = Recipe.objects.count()
    return out


def mains():
    n = main_counts()
    rows = [(k, l, n.get(k, 0)) for k, l, _ in GROUPS] + [(k, l, n.get(k, 0)) for k, l, _ in MAINS_EXTRA]
    return [{'key': k, 'label': l, 'n': c, 'icon': GROUP_ICON.get(k, 'fa-utensils'),
             'sub': 'Surprise me' if k == 'anything' else '%d recipe%s' % (c, '' if c == 1 else 's')}
            for k, l, c in rows if c or k == 'anything']


def candidates(pick):
    from pages.services import wcim
    qs = Recipe.objects.all()
    if pick.is_group:
        ids = [i.ingredient_id for i in members(pick.main)]
        qs = qs.filter(recipe_ingredients__ingredient__in=ids)
    elif pick.main in ('vegetarian', 'dessert'):
        qs = wcim.filter_by_anchors(qs, [pick.main])
    return qs.distinct()


def extras_for(pick, user, n=16):
    """The ingredients most used with the main thing - not the main thing
    itself, not pantry staples."""
    staples = set(PantryStaple.objects.filter(user=user).values_list('ingredient_id', flat=True))
    group = {i.ingredient_id for i in members(pick.main)} if pick.is_group else set()
    rows = (Ingredient.objects.filter(recipeingredient__recipe__in=candidates(pick))
            .exclude(ingredient_id__in=staples | group)
            .annotate(n=Count('recipeingredient__recipe', distinct=True))
            .order_by('-n', 'name')[:n])
    return list(rows)


def results(user, pick):
    """{'now': [...], 'almost': [...], 'shop': [...]} - each row: recipe,
    missing names, swaps."""
    staples = set(PantryStaple.objects.filter(user=user).values_list('ingredient_id', flat=True))
    full = pick.main_ids() | set(pick.extras)
    group = {i.ingredient_id: i.name for i in members(pick.main)} if pick.is_group else {}
    # The swap names the shortest of your ticked cuts ("you have chicken
    # thighs"), so the line stays one line.
    chosen = min((i.name.lower() for i in Ingredient.objects.filter(ingredient_id__in=pick.cuts)), key=len) \
        if pick.is_group and pick.cuts and not pick.any else ''
    out = {'now': [], 'almost': [], 'shop': []}
    if not pick.main:
        return out
    for r in candidates(pick).prefetch_related('recipe_ingredients__ingredient'):
        missing, swaps, uses_mine = [], [], False
        seen = set()
        for ri in r.recipe_ingredients.all():
            i = ri.ingredient
            if i.ingredient_id in seen:
                continue
            seen.add(i.ingredient_id)
            if i.ingredient_id in full:
                uses_mine = True
            elif i.ingredient_id in staples:
                pass
            elif i.ingredient_id in group:
                swaps.append('%s \u2013 you have %s' % (i.name.lower(), chosen))
                uses_mine = True
            else:
                missing.append(i.name)
        # Anything: only what uses something you ticked, or the pantry floods it.
        if pick.main == 'anything' and not uses_mine:
            continue
        if len(missing) > SHOP_MAX:
            continue
        row = {'recipe': r, 'missing': missing, 'swaps': swaps[:1], 'time': None}
        key = 'now' if not missing else ('almost' if len(missing) <= ALMOST else 'shop')
        out[key].append(row)
    for k in out:
        out[k].sort(key=lambda x: (len(x['swaps']), len(x['missing']), x['recipe'].recipe_name.lower()))
    return out
