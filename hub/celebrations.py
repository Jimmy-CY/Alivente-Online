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
    return render(request, 'hub/celebrations/gifts.html', _ctx(
        to_buy=to_buy, later=later, given=given, spent=spent,
        year=today.year, tab='gifts'))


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
