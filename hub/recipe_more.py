"""hub/recipe_more.py - RA98, 20 Dec 2026. What can I make?, the pantry, and
adding a recipe - on the phone (design canvas: Recipes - what can I make?,
add a recipe).

    app/recipes/fridge/            what can I make from what I have
    app/recipes/pantry/            my pantry staples: add, remove
    app/recipes/ingredients/       ingredient names for a search (JSON)
    app/recipes/add/               a photo of a page, or a web link
    app/recipes/add/<temp>/        check what was read, then save

What can I make? is the computer's own engine (pages.services.wcim.run_match:
pantry staples plus what is ticked here, family substitutes at partial
credit, best first). The pantry is the same list as Recipes -> What Can I
Make? -> Pantry staples on the computer. Adding reads the photo or the page
with the computer's own reader (ai_extract.extract_recipe_with_ai) and saves
the recipe the way the computer's import does.
"""
import ipaddress
import json
import logging
import re
import socket
import uuid
from urllib.parse import urljoin, urlparse

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from pages.models import Ingredient, PantryStaple, Recipe, RecipeIngredient, RecipeInstruction

from .recipes import ACCENT, SOFT, VIEW, hm, minutes

log = logging.getLogger(__name__)
EDIT = 'auth.can_edit_recipes'
FRIDGE = 'hub_fridge'                 # session: ingredient ids ticked as "I have"


def _ctx(**kw):
    kw.update({'accent': ACCENT, 'accent_soft': SOFT})
    return kw


# ---- ingredient search ---------------------------------------------------------
@login_required
@permission_required(VIEW, raise_exception=True)
def ingredients(request):
    q = ' '.join((request.GET.get('q') or '').split())[:40]
    if len(q) < 2:
        return JsonResponse({'items': []})
    rs = Ingredient.objects.filter(name__icontains=q).order_by('name')
    starts = [i for i in rs[:60] if i.name.lower().startswith(q.lower())]
    rest = [i for i in rs[:60] if i not in starts]
    return JsonResponse({'items': [{'id': i.ingredient_id, 'name': i.name} for i in (starts + rest)[:10]]})


# ---- What can I make? ------------------------------------------------------------
# RB03 - rebuilt from what you have (hub/fridge.py has the why).
FRIDGE_ANY = 'hub_fridge_any'          # session: quick groups added as "any" (e.g. any chicken)


def _have(request):
    ids = [i for i in request.session.get(FRIDGE, []) if isinstance(i, int)]
    return list(Ingredient.objects.filter(ingredient_id__in=ids).order_by('name'))


@login_required
@permission_required(VIEW, raise_exception=True)
def fridge(request):
    from pages.services import wcim
    from . import fridge as F
    if request.method == 'POST':
        ids = [i.ingredient_id for i in _have(request)]
        anys = [g for g in request.session.get(FRIDGE_ANY, []) if g in F.GROUP_LABEL]
        act = request.POST.get('action')
        try:
            iid = int(request.POST.get('id') or 0)
        except ValueError:
            iid = 0
        g = request.POST.get('group') or ''
        if act == 'add' and iid and Ingredient.objects.filter(ingredient_id=iid).exists() and iid not in ids:
            ids.append(iid)
        elif act == 'remove' and iid in ids:
            ids.remove(iid)
        elif act == 'add_any' and g in F.GROUP_LABEL and g not in anys:
            anys.append(g)
        elif act == 'remove_any' and g in anys:
            anys.remove(g)
        elif act == 'clear':
            ids, anys = [], []
        request.session[FRIDGE] = ids[:40]
        request.session[FRIDGE_ANY] = anys
        q = '?a=' + request.POST.get('a') if request.POST.get('a') else ''
        return redirect(request.path + q)
    have = _have(request)
    anys = [g for g in request.session.get(FRIDGE_ANY, []) if g in F.GROUP_LABEL]
    # The meat comes from what you have now; the dish filter keeps only what it cannot say.
    dishes = [(a['slug'], a['label']) for a in wcim.ANCHOR_DEFINITIONS if a['slug'] in ('vegetarian', 'dessert')]
    a = request.GET.get('a') or ''
    a = a if a in dict(dishes) else ''
    pick = request.GET.get('pick') or ''
    pick = pick if pick in F.GROUP_LABEL else ''
    rows = []
    for m in F.match(request.user, [i.ingredient_id for i in have], anys, a)[:40]:
        r, miss = m['recipe'], m['missing']
        rows.append({'r': r, 'pct': m['pct'], 'time': hm(minutes(r)),
                     'miss': ('You have everything' if not miss else
                              'Missing: ' + ', '.join(miss[:3]) + (' +%d more' % (len(miss) - 3) if len(miss) > 3 else '')),
                     'swaps': m['swaps'][:2]})
    return render(request, 'hub/recipes/fridge.html', _ctx(
        have=have, anys=[(g, F.GROUP_LABEL[g]) for g in anys], groups=[(k, n) for k, n, _ in F.GROUPS],
        pick=pick, pick_label=F.GROUP_LABEL.get(pick, ''), cuts=F.cuts(pick) if pick else [],
        dishes=dishes, a=a, rows=rows, anything=bool(have or anys),
        staples=PantryStaple.objects.filter(user=request.user).count(), tab='fridge'))


# ---- the pantry ------------------------------------------------------------------
@login_required
@permission_required(VIEW, raise_exception=True)
def pantry(request):
    from pages.views.wcim import _seed_default_staples
    if request.method == 'POST':
        act = request.POST.get('action')
        try:
            iid = int(request.POST.get('id') or 0)
        except ValueError:
            iid = 0
        if act == 'add':
            ing = Ingredient.objects.filter(ingredient_id=iid).first()
            if ing:
                PantryStaple.objects.get_or_create(user=request.user, ingredient=ing)
                messages.success(request, '%s added to your pantry.' % ing.name)
        elif act == 'remove':
            PantryStaple.objects.filter(user=request.user, ingredient_id=iid).delete()
        if request.POST.get('json'):
            return JsonResponse({'ok': True})
        return redirect('hub:recipe_pantry')
    seeded = 0
    if not PantryStaple.objects.filter(user=request.user).exists():
        seeded = _seed_default_staples(request.user)
    rows = (PantryStaple.objects.filter(user=request.user)
            .select_related('ingredient', 'ingredient__category')
            .order_by('ingredient__category__name', 'ingredient__name'))
    groups = {}
    for s in rows:
        c = s.ingredient.category.name if s.ingredient.category_id and s.ingredient.category else 'Other'
        groups.setdefault(c, []).append(s.ingredient)
    return render(request, 'hub/recipes/pantry.html', _ctx(
        groups=sorted(groups.items(), key=lambda g: (g[0] == 'Other', g[0])),
        count=sum(len(v) for v in groups.values()), seeded=seeded, tab='fridge'))


# ---- adding a recipe ------------------------------------------------------------------
class FetchError(Exception):
    pass


BIGGEST_PAGE = 3 * 1024 * 1024


def _public(host):
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        raise FetchError('That web address could not be found.')
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise FetchError('That address is not a public web page.')


def fetch(url):
    """The page's HTML, from a public http(s) address only, following at
    most three redirects, each checked the same way."""
    import requests
    for _ in range(4):
        u = urlparse(url)
        if u.scheme not in ('http', 'https') or not u.hostname:
            raise FetchError('Paste a web address starting with http:// or https://')
        _public(u.hostname)
        try:
            r = requests.get(url, timeout=12, allow_redirects=False, stream=True,
                             headers={'User-Agent': 'Mozilla/5.0 (Alivente recipe reader)',
                                      'Accept': 'text/html,application/xhtml+xml'})
        except requests.RequestException as e:
            raise FetchError('The page could not be opened (%s).' % type(e).__name__)
        if r.status_code in (301, 302, 303, 307, 308) and r.headers.get('Location'):
            url = urljoin(url, r.headers['Location'])
            continue
        if r.status_code != 200:
            raise FetchError('The page answered %d.' % r.status_code)
        body = b''
        for chunk in r.iter_content(65536):
            body += chunk
            if len(body) > BIGGEST_PAGE:
                break
        return body.decode(r.encoding or 'utf-8', errors='replace')
    raise FetchError('The page redirected too many times.')


def page_text(html):
    """What to hand the reader: the page's own Recipe data (JSON-LD), which
    most recipe sites publish, else the page's visible words."""
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            d = stack.pop(0)
            if not isinstance(d, dict):
                continue
            stack.extend(d.get('@graph') or [])
            t = d.get('@type')
            if t == 'Recipe' or (isinstance(t, list) and 'Recipe' in t):
                steps = []
                for s in d.get('recipeInstructions') or []:
                    if isinstance(s, dict):
                        steps.extend([x.get('text', '') for x in s.get('itemListElement', [])] or [s.get('text', '')])
                    else:
                        steps.append(str(s))
                bits = ['Name: %s' % d.get('name', ''), 'Description: %s' % d.get('description', ''),
                        'Yield: %s' % d.get('recipeYield', ''), 'Prep time: %s' % d.get('prepTime', ''),
                        'Cook time: %s' % d.get('cookTime', ''), 'Total time: %s' % d.get('totalTime', ''),
                        'Ingredients:'] + ['- %s' % i for i in d.get('recipeIngredient') or []] + \
                       ['Method:'] + ['%d. %s' % (n + 1, s) for n, s in enumerate(steps) if s]
                return re.sub(r'<[^>]+>', ' ', '\n'.join(bits))[:20000]
    text = re.sub(r'(?is)<(script|style|noscript|svg|nav|footer|header)[^>]*>.*?</\1>', ' ', html)
    text = re.sub(r'<[^>]+>', '\n', text)
    import html as H
    text = H.unescape(text)
    text = re.sub(r'\n\s*\n+', '\n', re.sub(r'[ \t]+', ' ', text))
    return text.strip()[:20000]


def _store(request, data, source):
    tid = uuid.uuid4().hex[:16]
    request.session['hub_recipe_%s' % tid] = {'data': data, 'source': source}
    return tid


@login_required
@permission_required(EDIT, raise_exception=True)
def add(request):
    from pages.views.recipes.ai_extract import (RecipeExtractionError, extract_recipe_with_ai,
                                                extract_text_from_image)
    if request.method == 'POST':
        how = request.POST.get('how')
        try:
            if how == 'photo':
                f = request.FILES.get('photo')
                if f is None:
                    raise FetchError('Take or choose a photo first.')
                if f.size > 15 * 1024 * 1024:
                    raise FetchError('The photo is too big (15 MB at most).')
                b64, media = extract_text_from_image(f)
                data, source = extract_recipe_with_ai(b64, 'jpg', media), 'photo'
            elif how == 'link':
                url = (request.POST.get('url') or '').strip()
                m = re.search(r'https?://\S+', url)
                if not m:
                    raise FetchError('Paste a web address starting with http:// or https://')
                url = m.group(0).rstrip(').,;')
                data, source = extract_recipe_with_ai(page_text(fetch(url)), 'html'), url
            else:
                raise FetchError('Choose a photo or a web link.')
        except (FetchError, RecipeExtractionError) as e:
            messages.error(request, str(e))
            return redirect('hub:recipe_add')
        except Exception as e:                           # noqa: BLE001
            log.warning('phone recipe add: %s', type(e).__name__)
            messages.error(request, 'It could not be read just now \u2013 try again, or another photo or page.')
            return redirect('hub:recipe_add')
        return redirect('hub:recipe_add_check', tid=_store(request, data, source))
    shared = request.GET.get('url') or request.GET.get('text') or ''
    m = re.search(r'https?://\S+', shared)
    return render(request, 'hub/recipes/add.html', _ctx(url=m.group(0) if m else '', tab='add'))


def _int(v):
    try:
        n = int(float(str(v).strip()))
    except (TypeError, ValueError):
        return None
    return n if 0 < n < 10000 else None


@login_required
@permission_required(EDIT, raise_exception=True)
def check(request, tid):
    from pages.views.recipes._helpers import (convert_to_decimal, get_or_create_ingredient,
                                              get_or_create_preparation, get_or_create_unit)
    key = 'hub_recipe_%s' % tid
    held = request.session.get(key)
    if not held:
        messages.error(request, 'That reading has expired \u2013 add it again.')
        return redirect('hub:recipe_add')
    d = held['data']
    if request.method == 'POST':
        P = request.POST
        name = ' '.join((P.get('recipe_name') or '').split())[:255]
        if not name:
            messages.error(request, 'The recipe needs a name.')
            return redirect('hub:recipe_add_check', tid=tid)
        names = P.getlist('ing_name')
        with transaction.atomic():
            r = Recipe.objects.create(
                recipe_name=name, recipe_description=(P.get('description') or '').strip(),
                prep_time=_int(P.get('prep_time')), cook_time=_int(P.get('cook_time')),
                total_time=_int(P.get('total_time')), servings=_int(P.get('servings')) or 4,
                is_vegetarian=P.get('is_vegetarian') == '1', is_ai_imported=True,
                ai_extracted_data=d, created_by=request.user.username)
            qty, unit, prep = P.getlist('ing_qty'), P.getlist('ing_unit'), P.getlist('ing_prep')
            n = 0
            for i, nm in enumerate(names):
                nm = ' '.join(nm.split())
                if not nm:
                    continue
                RecipeIngredient.objects.create(
                    recipe=r, ingredient=get_or_create_ingredient(nm),
                    unit=get_or_create_unit(unit[i] if i < len(unit) else ''),
                    amount=convert_to_decimal(qty[i] if i < len(qty) else ''),
                    preparation=(get_or_create_preparation(prep[i]) if i < len(prep) and prep[i].strip() else None),
                    ingredient_order=n)
                n += 1
            k = 0
            for s in P.getlist('step'):
                s = s.strip()
                if s:
                    k += 1
                    RecipeInstruction.objects.create(recipe=r, step_number=k, instruction_text=s)
        request.session.pop(key, None)
        messages.success(request, '%s added to Recipes.' % r.recipe_name)
        return redirect('hub:recipe', pk=r.recipe_id)
    ings = [{'qty': str(i.get('quantity') or ''), 'unit': i.get('measurement') or '',
             'name': i.get('ingredient') or '', 'prep': i.get('preparation') or ''}
            for i in (d.get('ingredients') or []) if isinstance(i, dict)]
    steps = [s if isinstance(s, str) else (s.get('text') or '') for s in d.get('instructions') or []]
    source = held.get('source') or ''
    return render(request, 'hub/recipes/add_check.html', _ctx(
        d=d, ings=ings, steps=steps, tid=tid, source=source,
        from_link=source.startswith('http'), tab='add'))
