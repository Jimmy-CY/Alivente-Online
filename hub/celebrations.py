"""hub/celebrations.py - RA94, 20 Dec 2026. Celebrations on the phone, in
the one Alivente app (design canvas, page Celebrations; Demetri, 20 Dec:
"I am happy with Celebrations").

    app/celebrations/              what is coming up in the next month
    app/celebrations/people/       everyone, with a search
    app/celebrations/<pk>/         one person: call, WhatsApp, days, gifts
    app/celebrations/gifts/        my gifts: to buy, ideas, given
    app/celebrations/gift/         add an idea / bought it / remove (POST)

The same people and days as Personal -> Celebrations on the computer (the
person's workspace, Contact.objects.for_user). Gifts stay private to the
person who noted them (Demetri, 12 Nov: "Gifts must be private to the
person capturing them") - every gift read here is filtered by owner.

RA95 adds the greeting, adding from phone contacts, Secret Santa and AI
gift ideas.
"""
import datetime as dt
import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from pages.models import Contact, Gift
from pages.views.celebration_gifts import money, wa_number

ACCENT, SOFT = '#9A2C66', '#F6E9F0'
VIEW = 'auth.can_access_celebrations'
AHEAD = 30                                     # days Upcoming looks ahead

KIND = {'birthday': 'Birthday', 'nameday': 'Name day',
        'anniversary': 'Anniversary', 'custom': 'Celebration'}
# The gift's occasion for each kind of day.
OCCASION = {'birthday': 'birthday', 'nameday': 'nameday',
            'anniversary': 'anniversary', 'custom': 'other'}


def initials(name):
    words = [w for w in re.split(r'[\s&+,]+', name or '') if w and w[0].isalpha()]
    if not words:
        return '?'
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[-1][0]).upper()


def short_day(d, left):
    if left == 0:
        return 'Today'
    if left == 1:
        return 'Tomorrow'
    return '%s %d %s' % (d.strftime('%a'), d.day, d.strftime('%b'))


def in_words(left):
    if left == 0:
        return 'today'
    if left == 1:
        return 'tomorrow'
    if left < 14:
        return 'in %d days' % left
    if left < 60:
        return 'in %d weeks' % (left // 7)
    return 'in %d months' % round(left / 30.4)


def what_day(e, when):
    """'Birthday · turns 50', 'Anniversary · 25 years', 'Name day'."""
    out = KIND.get(e.event_type, 'Celebration')
    if e.event_type == 'custom' and e.notes:
        out = e.notes.split('\n')[0][:40]
    age, years = e.age_at(when), e.years_at(when)
    if age:
        out += ' \u00b7 turns %d' % age
    elif years:
        out += ' \u00b7 %d year%s' % (years, '' if years == 1 else 's')
    return out


def gift_state(gifts, e, when, left):
    """(words, colour) for this person's gifts for this day this year."""
    occ = OCCASION.get(e.event_type, 'other')
    mine = [g for g in gifts if g.year == when.year and g.occasion == occ]
    if any(g.given or g.gift for g in mine):
        return 'Gift bought', 'green'
    if any(g.idea for g in mine):
        return 'Gift idea', 'amber'
    return 'No gift yet', ('red' if left <= 7 and e.priority == 'high' else 'grey')


def _gifts_by_contact(user):
    out = {}
    for g in Gift.objects.filter(owner=user, contact__isnull=False):
        out.setdefault(g.contact_id, []).append(g)
    return out


def coming(user, today=None, ahead=AHEAD):
    """Every day of every person in the next `ahead` days, soonest first."""
    today = today or timezone.localdate()
    gifts = _gifts_by_contact(user)
    out = []
    for c in Contact.objects.for_user(user).prefetch_related('celebration_events'):
        for e in c.celebration_events.all():
            when = e.get_next_occurrence()
            if not when:
                continue
            left = (when - today).days
            if 0 <= left <= ahead:
                words, colour = gift_state(gifts.get(c.pk, []), e, when, left)
                out.append({'c': c, 'e': e, 'when': when, 'left': left,
                            'ini': initials(c.name), 'what': what_day(e, when),
                            'rel': c.get_relationship_display().lower(),
                            'short': short_day(when, left),
                            'gift': words, 'gift_colour': colour})
    out.sort(key=lambda r: (r['left'], r['c'].name.lower()))
    return out


def _ctx(**kw):
    kw.update({'accent': ACCENT, 'accent_soft': SOFT})
    return kw


@login_required
@permission_required(VIEW, raise_exception=True)
def upcoming(request):
    rows = coming(request.user)
    groups = []
    for title, lo, hi in (('Today', 0, 0), ('This week', 1, 6),
                          ('Next week', 7, 13), ('Later this month', 14, AHEAD)):
        rs = [r for r in rows if lo <= r['left'] <= hi]
        if rs:
            groups.append((title, rs))
    soon = len([r for r in rows if r['left'] <= 21])
    return render(request, 'hub/celebrations/upcoming.html', _ctx(
        groups=groups, soon=soon, any_people=Contact.objects.for_user(request.user).exists(),
        tab='upcoming'))


@login_required
@permission_required(VIEW, raise_exception=True)
def people(request):
    today = timezone.localdate()
    out = []
    for c in Contact.objects.for_user(request.user).prefetch_related(
            'celebration_events').order_by('name'):
        nxt = None
        for e in c.celebration_events.all():
            when = e.get_next_occurrence()
            if when and (nxt is None or when < nxt[1]):
                nxt = (e, when)
        line = c.get_relationship_display()
        if nxt:
            line += ' \u00b7 %s %s' % (KIND.get(nxt[0].event_type, 'Celebration'),
                                       in_words((nxt[1] - today).days))
        out.append({'c': c, 'ini': initials(c.name), 'line': line})
    return render(request, 'hub/celebrations/people.html', _ctx(
        people=out, tab='people'))


@login_required
@permission_required(VIEW, raise_exception=True)
def person(request, pk):
    c = get_object_or_404(Contact.objects.for_user(request.user), pk=pk)
    today = timezone.localdate()
    days, who = [], {}
    for e in c.celebration_events.prefetch_related('relevant_to'):
        when = e.get_next_occurrence()
        for m in e.relevant_to.all():
            who[m.pk] = m.name
        if not when:
            continue
        left = (when - today).days
        every = 'every year' if e.is_recurring else 'once'
        sub = '%s %d %s' % (when.strftime('%a'), when.day, when.strftime('%B'))
        extra = what_day(e, when).partition(' \u00b7 ')[2]
        days.append({'e': e, 'when': when, 'left': left,
                     'name': what_day(e, when).partition(' \u00b7 ')[0],
                     'sub': '%s \u00b7 %s' % (sub, extra or every),
                     'chip': in_words(left),
                     'colour': 'amber' if left <= 7 else 'grey'})
    days.sort(key=lambda d: d['left'])
    gifts = list(Gift.objects.filter(owner=request.user, contact=c)
                 .order_by('given', '-year', '-id'))
    nxt = days[0] if days else None
    return render(request, 'hub/celebrations/person.html', _ctx(
        c=c, ini=initials(c.name), days=days, gifts=gifts,
        who=sorted(who.values()),
        tel=re.sub(r'[^\d+]', '', c.phone or ''), wa=wa_number(c.phone),
        occasions=Gift.OCCASION_CHOICES,
        next_occasion=OCCASION.get(nxt['e'].event_type, 'other') if nxt else 'birthday',
        next_year=nxt['when'].year if nxt else today.year,
        tab='people'))


@login_required
@permission_required(VIEW, raise_exception=True)
def gifts(request):
    today = timezone.localdate()
    soon = {r['c'].pk for r in coming(request.user, today)}
    christmas = dt.date(today.year, 12, 1) <= today <= dt.date(today.year, 12, 25)
    mine = list(Gift.objects.filter(owner=request.user).select_related('contact')
                .order_by('contact_name', '-year'))
    ideas = [g for g in mine if not (g.given or g.gift)]
    to_buy = [g for g in ideas if g.year >= today.year and (
        g.contact_id in soon or (christmas and g.occasion == 'christmas'
                                 and g.year == today.year))]
    later = [g for g in ideas if g not in to_buy and g.year >= today.year]
    given = [g for g in mine if (g.given or g.gift) and g.year == today.year]
    spent = sum((g.cost for g in given if g.cost is not None), 0)
    # RA95 - Demetri, 20 Dec: "Should the gifts not be grouped by Contact
    # within the various sections?" Each section: person, then their gifts.
    return render(request, 'hub/celebrations/gifts.html', _ctx(
        to_buy=by_person(to_buy), later=by_person(later), given=by_person(given),
        n_buy=len(to_buy), n_given=len(given), spent=spent,
        year=today.year, tab='gifts'))


def by_person(gifts):
    """[{'who', 'contact_id', 'ini', 'gifts'}], A to Z."""
    groups = {}
    for g in gifts:
        key = g.contact_id or ('name', g.who.lower())
        if key not in groups:
            groups[key] = {'who': g.who, 'contact_id': g.contact_id,
                           'ini': initials(g.who), 'gifts': []}
        groups[key]['gifts'].append(g)
    return sorted(groups.values(), key=lambda x: x['who'].lower())


def _back(request, fallback):
    nxt = request.POST.get('next') or ''
    if nxt.startswith('/app/celebrations/') and '//' not in nxt:
        return redirect(nxt)
    return redirect(fallback)


@login_required
@permission_required(VIEW, raise_exception=True)
@require_POST
def gift_save(request):
    """Add an idea, mark one bought, or remove one - only your own."""
    action = request.POST.get('action')
    today = timezone.localdate()
    if action == 'idea':
        c = get_object_or_404(Contact.objects.for_user(request.user),
                              pk=request.POST.get('contact_id') or 0)
        text = ' '.join((request.POST.get('what') or '').split())[:200]
        if not text:
            messages.error(request, 'Say what the gift idea is.')
            return _back(request, 'hub:celebrations')
        occasion = request.POST.get('occasion') or 'birthday'
        if occasion not in dict(Gift.OCCASION_CHOICES):
            occasion = 'other'
        try:
            year = int(request.POST.get('year'))
        except (TypeError, ValueError):
            year = today.year
        year = min(max(year, today.year - 1), today.year + 5)
        Gift.objects.create(owner=request.user, contact=c, contact_name=c.name,
                            year=year, occasion=occasion, idea=text,
                            budget=money(request.POST.get('amount')))
        messages.success(request, 'Gift idea added \u2013 only you can see it.')
        return _back(request, 'hub:celebrations')
    g = get_object_or_404(Gift, owner=request.user, pk=request.POST.get('gift_id') or 0)
    if action == 'bought':
        g.gift = (' '.join((request.POST.get('what') or '').split()) or g.idea)[:200]
        g.cost = money(request.POST.get('amount'))
        g.given = True
        g.save()
        messages.success(request, 'Marked as bought.')
    elif action == 'delete':
        g.delete()
        messages.success(request, 'Removed.')
    return _back(request, 'hub:celebration_gifts')


# ===========================================================================
# RA95, 20 Dec 2026 - greeting, gift ideas from Claude, adding a person
# (from the phone's contacts, with the name day from the built-in list -
# Demetri: "Built-in list"), and Secret Santa with wish lists.
# ===========================================================================
import json                                                # noqa: E402
import logging                                             # noqa: E402
import os                                                  # noqa: E402
import sys                                                 # noqa: E402

from django.db import transaction                           # noqa: E402
from django.http import Http404, JsonResponse               # noqa: E402

from pages.models import (CelebrationEvent, HouseholdMember,  # noqa: E402
                          SantaPair, SantaPerson)
from pages.views import celebration_gifts as CG             # noqa: E402
from pages.workspace import ensure_workspace                # noqa: E402

from . import namedays as ND                                # noqa: E402

log = logging.getLogger(__name__)
EDIT = 'auth.can_edit_celebrations'
IDEAS_MODEL = os.environ.get('GIFT_IDEAS_MODEL', 'claude-haiku-4-5')
LANGS = {'el': 'Greek', 'en': 'English'}


def _no_store(r):
    r['Cache-Control'] = 'no-store, private'
    return r


def _event(request, pk):
    return get_object_or_404(CelebrationEvent.objects.select_related('contact'), pk=pk,
                             contact__in=Contact.objects.for_user(request.user))


# ---- greeting -------------------------------------------------------------
@login_required
@permission_required(VIEW, raise_exception=True)
def greeting(request, pk):
    c = get_object_or_404(Contact.objects.for_user(request.user), pk=pk)
    events = list(c.celebration_events.all())
    e = None
    want = request.GET.get('e')
    if want:
        e = next((x for x in events if str(x.pk) == want), None)
    if e is None:
        dated = [(x.get_next_occurrence(), x) for x in events]
        dated = sorted((d for d in dated if d[0]), key=lambda d: d[0])
        e = dated[0][1] if dated else None
    if e is None:
        messages.error(request, 'No day is noted for %s yet.' % c.name)
        return redirect('hub:celebration_person', pk=c.pk)
    when = e.get_next_occurrence() or timezone.localdate()
    big = {'birthday': 'Χρόνια πολλά!', 'nameday': 'Χρόνια πολλά!',
           'anniversary': 'Happy anniversary!'}.get(e.event_type, 'Congratulations!')
    return render(request, 'hub/celebrations/greeting.html', _ctx(
        c=c, e=e, when=when, big=big, what=what_day(e, when),
        wa=wa_number(c.phone), tel=re.sub(r'[^\d+]', '', c.phone or ''),
        tab='upcoming'))


@login_required
@permission_required(VIEW, raise_exception=True)
@require_POST
def greeting_write(request, pk):
    e = _event(request, pk)
    lang = LANGS.get(request.POST.get('lang'), '')
    when = e.get_next_occurrence() or timezone.localdate()
    text = None
    try:
        text = CG.ask_greeting(CG.greeting_prompt(e, when, lang))
    except Exception as exc:                               # noqa: BLE001
        log.warning('Phone greeting failed: %s', type(exc).__name__)
    if not text:
        return _no_store(JsonResponse({'error': 'Claude could not write one just now.'}, status=503))
    return _no_store(JsonResponse({'text': text}))


# ---- gift ideas from Claude -------------------------------------------------
IDEAS_SYSTEM = (
    "You suggest gift ideas for one person. Give four ideas that suit who "
    "they are, the occasion and the budget, bought in Cyprus or online in "
    "Europe. Each idea is short and concrete (at most 8 words, e.g. 'Silk "
    "scarf in a deep blue'), with a typical price in euros as a whole "
    "number. Never repeat a past gift. Use what the note says about them.")

IDEAS_TOOL = {
    'name': 'record_ideas', 'description': 'The gift ideas.',
    'input_schema': {'type': 'object', 'properties': {'ideas': {
        'type': 'array', 'maxItems': 4, 'items': {'type': 'object', 'properties': {
            'idea': {'type': 'string'}, 'price': {'type': 'integer'}},
            'required': ['idea', 'price']}}}, 'required': ['ideas']},
}


def _ideas_client(client=None):
    if client is not None:
        return client
    if os.path.basename(sys.argv[0] or '').startswith('test_'):
        raise RuntimeError('Not from a test.')
    from django.conf import settings
    key = getattr(settings, 'ANTHROPIC_API_KEY', None) or os.environ.get('ANTHROPIC_API_KEY')
    if not key:
        raise RuntimeError('No key.')
    import anthropic
    return anthropic.Anthropic(api_key=key, timeout=40.0, max_retries=1)


def ideas_prompt(c, e, when, past, budget):
    bits = ['Person: %s' % c.name.split(' ')[0],
            'Relationship: %s' % c.get_relationship_display()]
    if e is not None:
        bits.append('Occasion: %s' % what_day(e, when))
    if c.notes:
        bits.append('About them: %s' % ' '.join(c.notes.split())[:300])
    if past:
        bits.append('Past gifts (do not repeat): %s' % '; '.join(past[:12]))
    if budget:
        bits.append('Budget: up to about EUR %s' % budget)
    return '\n'.join(bits)


def ask_ideas(prompt, client=None):
    client = _ideas_client(client)
    msg = client.messages.create(
        model=IDEAS_MODEL, max_tokens=400, system=IDEAS_SYSTEM, tools=[IDEAS_TOOL],
        tool_choice={'type': 'tool', 'name': 'record_ideas'},
        messages=[{'role': 'user', 'content': prompt}])
    for b in getattr(msg, 'content', None) or []:
        if getattr(b, 'type', '') == 'tool_use' and isinstance(getattr(b, 'input', None), dict):
            out = []
            for it in (b.input.get('ideas') or [])[:4]:
                idea = ' '.join(str(it.get('idea') or '').split())[:80]
                if idea and not re.search(r'https?://|[<>]', idea):
                    try:
                        price = max(0, min(int(it.get('price') or 0), 99999))
                    except (TypeError, ValueError):
                        price = 0
                    out.append({'idea': idea, 'price': price})
            return out
    return []


@login_required
@permission_required(VIEW, raise_exception=True)
@require_POST
def ideas(request, pk):
    c = get_object_or_404(Contact.objects.for_user(request.user), pk=pk)
    dated = sorted(((x.get_next_occurrence(), x) for x in c.celebration_events.all()
                    if x.get_next_occurrence()), key=lambda d: d[0])
    when, e = dated[0] if dated else (timezone.localdate(), None)
    past = [g.what for g in Gift.objects.filter(owner=request.user, contact=c) if g.what]
    budget = money(request.POST.get('budget'))
    try:
        got = ask_ideas(ideas_prompt(c, e, when, past, budget))
    except Exception as exc:                               # noqa: BLE001
        log.warning('Gift ideas failed: %s', type(exc).__name__)
        got = []
    if not got:
        return _no_store(JsonResponse({'error': 'Claude could not suggest any just now.'}, status=503))
    return _no_store(JsonResponse({'ideas': got,
                                   'occasion': OCCASION.get(e.event_type, 'other') if e else 'other',
                                   'year': when.year}))


# ---- the name day for a name ---------------------------------------------
def nameday_json(name, today=None):
    today = today or timezone.localdate()
    d = ND.for_name(name)
    if d is None:
        return {}
    when = ND.next_on(d, today)
    return {'saint': d.saint, 'date': when.isoformat(),
            'words': '%d %s' % (when.day, when.strftime('%B')), 'note': d.note}


@login_required
@permission_required(VIEW, raise_exception=True)
def nameday(request):
    return JsonResponse(nameday_json(request.GET.get('name', '')))


# ---- adding a person --------------------------------------------------------
def _day(s):
    try:
        return dt.date.fromisoformat((s or '').strip())
    except ValueError:
        return None


@login_required
@permission_required(EDIT, raise_exception=True)
def add_person(request):
    ws = ensure_workspace(request.user)
    members = list(HouseholdMember.objects.filter(workspace=ws, is_active=True).order_by('name'))
    mine = {m.pk for m in members if m.user_id == request.user.pk}
    v = {'name': '', 'relationship': 'family', 'phone': '', 'email': '', 'birthday': '',
         'no_year': '', 'nameday': '', 'has_nameday': '1', 'notes': '',
         'who': [str(p) for p in mine]}
    err = []
    if request.method == 'POST':
        P = request.POST
        v.update({k: ' '.join((P.get(k) or '').split()) for k in
                  ('name', 'relationship', 'phone', 'email', 'birthday', 'nameday')})
        v['notes'] = (P.get('notes') or '').strip()[:1000]
        v['no_year'] = P.get('no_year') or ''
        v['has_nameday'] = P.get('has_nameday') or ''
        v['who'] = P.getlist('who')
        if not v['name']:
            err.append('Type their name.')
        elif Contact.objects.for_user(request.user).filter(name__iexact=v['name']).exists():
            err.append('%s is already in Celebrations.' % v['name'])
        if v['relationship'] not in dict(Contact.RELATIONSHIP_CHOICES):
            v['relationship'] = 'other'
        if v['email'] and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', v['email']):
            err.append('That email address does not look right.')
        bday, nday = _day(v['birthday']), _day(v['nameday'])
        if v['birthday'] and not bday:
            err.append('The birthday could not be read.')
        if v['has_nameday'] and v['nameday'] and not nday:
            err.append('The name day could not be read.')
        if not (bday or (v['has_nameday'] and nday)):
            err.append('Add a birthday or a name day.')
        who = [m for m in members if str(m.pk) in v['who']]
        if not err:
            with transaction.atomic():
                c = Contact.objects.create(
                    workspace=ws, name=v['name'][:200], relationship=v['relationship'],
                    phone=v['phone'][:50], email=v['email'][:254], notes=v['notes'],
                    created_by=request.user)
                made = []
                if bday:
                    made.append(CelebrationEvent(
                        contact=c, event_type='birthday', created_by=request.user,
                        event_date=bday.replace(year=1900) if v['no_year'] else bday))
                if v['has_nameday'] and nday:
                    d = ND.for_name(v['name'])
                    note = d.note if (d and (d.easter is not None or d.note)) else ''
                    made.append(CelebrationEvent(
                        contact=c, event_type='nameday', created_by=request.user,
                        event_date=nday.replace(year=1900), notes=note))
                for ev in made:
                    ev.save()
                    ev.relevant_to.set(who)
            messages.success(request, '%s added to Celebrations.' % c.name)
            return redirect('hub:celebration_person', pk=c.pk)
    hint = nameday_json(v['name']) if v['name'] else {}
    return render(request, 'hub/celebrations/add.html', _ctx(
        v=v, errors=err, members=members, hint=hint,
        relationships=Contact.RELATIONSHIP_CHOICES, tab='people'),
        status=400 if err else 200)


# ---- Secret Santa -----------------------------------------------------------
def _my_places(user):
    """My places in Secret Santas that have been drawn: by my login email."""
    mail = (user.email or '').strip()
    if not mail:
        return []
    today = timezone.localdate()
    out = []
    for p in (SantaPerson.objects.filter(email__iexact=mail, exchange__drawn_at__isnull=False)
              .select_related('exchange').order_by('-exchange__year', '-exchange_id')):
        ex = p.exchange
        if ex.event_date and ex.event_date < today - dt.timedelta(days=14):
            continue
        if not ex.event_date and ex.year < today.year:
            continue
        out.append(p)
    return out


def _wish(person):
    from .models import SantaWish
    w = SantaWish.objects.filter(person=person).first()
    return w.text if w else ''


@login_required
@permission_required(VIEW, raise_exception=True)
def santa(request):
    from pages import santa as SS
    from .models import SantaWish
    places = []
    for p in _my_places(request.user):
        ex = p.exchange
        pair = SantaPair.objects.filter(giver=p).select_related('receiver').first()
        people = list(ex.people.all())
        filled = SantaWish.objects.filter(person__in=people).exclude(text='').count()
        places.append({'p': p, 'ex': ex, 'to': pair.receiver if pair else None,
                       'their_wish': _wish(pair.receiver) if pair else '',
                       'my_wish': _wish(p), 'n': len(people), 'filled': filled,
                       'budget': SS.euros(ex.budget) if ex.budget else '',
                       'ini': initials(pair.receiver.called) if pair else ''})
    mine_ids = {pl['ex'].pk for pl in places}
    organised = [ex for ex in request.user.santa_exchanges.filter(
        year__gte=timezone.localdate().year).prefetch_related('people')
        if ex.pk not in mine_ids]
    return render(request, 'hub/celebrations/santa.html', _ctx(
        places=places, organised=organised, has_email=bool(request.user.email),
        tab='santa'))


@login_required
@permission_required(VIEW, raise_exception=True)
@require_POST
def santa_wish(request, pk):
    from .models import SantaWish
    p = next((x for x in _my_places(request.user) if x.pk == pk), None)
    if p is None:
        raise Http404()
    text = (request.POST.get('text') or '').strip()[:600]
    SantaWish.objects.update_or_create(person=p, defaults={'text': text})
    messages.success(request, 'Your wish list is saved.' if text else 'Your wish list is cleared.')
    return redirect('hub:celebration_santa')
