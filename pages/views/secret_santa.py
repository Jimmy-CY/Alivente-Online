# -*- coding: utf-8 -*-
"""pages/views/secret_santa.py - RA31, 26 Nov 2026. Secret Santa, in Celebrations.

One page per Christmas: the event (date, time, place, budget, rules,
reminders), the people (up to 20, from contacts or added by hand), who must
not buy for whom, then Draw and send. Demetri takes part, so the page never
shows a pairing unless he presses Reveal - and revealed_at records that he
did. Personal, so nothing here goes in the activity log.

RA32, 27 Nov 2026 - Demetri: "Each user can create and edit their own
secret santa events only. They can however view another users' secret
santa event, but do not have the rights to edit another user's event."
So: Celebrations access is enough to run your own (edit rights are no
longer asked for); every save is still the signed-in owner's own row; and
?ex= opens someone else's in your household READ-ONLY - never a pairing,
never a button that sends. And a redraw after the people change.

RB11, 26 Dec 2026 - Demetri: "should we not have a page the shows a table
with all the Secret Santa's, historical and current?" and "If I wanted to
copy an old secret santa, with it's people and exclusions in order to
create a new one". So the page with no address is now the list of every
Secret Santa - his and the household's - with a Copy on each; Who drew
whom shows the pairs year by year, only for events already revealed.
"""
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .. import santa as SS
from ..models import Contact, SantaExchange, SantaExclusion, SantaPair, SantaPerson
from ..workspace import _user_workspace

PERM = 'auth.can_access_celebrations'
# RA32 - Celebrations access runs your own; edit rights are not asked for.

__all__ = ['secret_santa', 'secret_santa_save', 'secret_santa_preview', 'secret_santa_history']

# RA32 - where Back goes, by the ?from= the entry link carries.
BACK = {
    'dashboard': ('celebration_dashboard', 'Back to Celebrations'),
    'contacts': ('celebration_management', 'Back to Contacts'),
}


def _year(raw):
    try:
        y = int(raw)
    except (TypeError, ValueError):
        return None
    return y if 2000 <= y <= 2100 else None


def _this_christmas():
    today = timezone.localdate()
    return today.year if today.month >= 2 else today.year - 1


def _money(raw):
    t = re.sub(r'[^\d.,]', '', (raw or '').strip()).replace(',', '.')
    if not t:
        return None
    try:
        v = Decimal(t).quantize(Decimal('0.01'))
    except InvalidOperation:
        return None
    return v if Decimal('0') <= v < Decimal('100000') else None


def _date(raw):
    try:
        return datetime.strptime((raw or '').strip(), '%Y-%m-%d').date()
    except ValueError:
        return None


def _time(raw):
    try:
        return datetime.strptime((raw or '').strip(), '%H:%M').time()
    except ValueError:
        return None


def _email(raw):
    v = (raw or '').strip()
    try:
        validate_email(v)
    except ValidationError:
        return ''
    return v


def _split_name(name):
    bits = (name or '').strip().split(' ', 1)
    return bits[0], (bits[1] if len(bits) > 1 else '')


def _url(ex):
    # RA32 - an event is named by its id now: there may be several a Christmas.
    return '%s?ex=%s' % (reverse('secret_santa'), ex.pk)


def _christmas_of(d):
    """The Christmas a date belongs to: January counts with the December before."""
    return (d.year if d.month >= 2 else d.year - 1) if d else _this_christmas()


def _mine(request, raw):
    """One of the signed-in user's own events, by id; None otherwise."""
    raw = str(raw or '')
    if not raw.isdigit():
        return None
    return SantaExchange.objects.filter(owner=request.user, pk=int(raw)).first()


def _people_rows(ex, people, banned):
    names = {p.pk: p for p in people}
    rows = []
    for p in people:
        mine, last = [], []
        for (g, r), why in banned.items():
            if g != p.pk or r not in names:
                continue
            both = banned.get((r, g)) == 'yours' and why == 'yours'
            if why == 'yours':
                mine.append({'id': r, 'name': names[r].called, 'both': both})
            else:
                last.append(names[r].called)
        rows.append({'p': p, 'mine': mine, 'last': last})
    return rows


@login_required
@permission_required(PERM, raise_exception=True)
def secret_santa(request):
    year = _year(request.GET.get('year')) or _this_christmas()
    # RA32 - Back goes where he came from. The page is reached from the
    # Celebrations dashboard and from Contacts; the link says which with
    # ?from=, and the session remembers it across the page's own saves
    # and year chips, which redirect without it. Only known names count.
    src = request.GET.get('from')
    if src in BACK:
        request.session['santa_back'] = src
    back = BACK.get(request.session.get('santa_back'), BACK['dashboard'])
    # RA32 - several events a Christmas: ?ex= names one (his own, or one
    # of the household's to view); ?new=1 opens a blank one; ?year= (the
    # RA31 address) and no address open his latest of that Christmas.
    events = list(SantaExchange.objects.filter(owner=request.user).order_by('-year', '-id'))
    others = _others(request.user)
    viewing, ex, new = None, None, request.GET.get('new') == '1'
    key = request.GET.get('ex')
    # RB11 - no address: the list of every Secret Santa. (?year=, the RA31
    # address, still opens that Christmas.)
    if not key and not new and request.GET.get('year') is None:
        return _list_page(request, events, others, back)
    if key and not new:
        ex = next((e for e in events if str(e.pk) == key), None)
        if ex is None:
            viewing = next((o for o in others if str(o.pk) == key), None)
            if viewing is None:
                messages.error(request, 'That Secret Santa is not one you can see.')
                return redirect(reverse('secret_santa'))
            ex = viewing
    elif not new:
        ex = next((e for e in events if e.year == year), None)
    if ex is not None:
        year = ex.year
    mine = viewing is None
    ctx = {'year': year, 'events': events, 'new': new,
           'copy': _copy_data(ex) if ex is not None else None,
           'occasions': SantaExchange.OCCASIONS,
           'sender': SS.santa_name(ex) if ex is not None else '',
           'xmas': ex is None or SS.occasion(ex) == SantaExchange.CHRISTMAS,
           'ask_details': bool(ex is not None and mine and ex.details_due and request.GET.get('ask') == 'details'),
           'ex': ex, 'can_edit': mine, 'viewing': viewing, 'others': others,
           'max_people': SantaExchange.MAX_PEOPLE,
           # RB11 - an event's Back goes to the list; the list's Back to
           # where he came from.
           'back_url': reverse('secret_santa'), 'back_label': 'Back to all Secret Santas'}
    if ex is not None:
        people = list(ex.people.all())
        ok, banned = SS.allowed(ex, people)
        now = SS.current(ex) if ex.drawn_at else {}
        need = SS.stale(ok, now) if ex.drawn_at else 0
        fix = SS.repair(ok, now) if (mine and need and len(people) >= 3) else None
        ctx.update(
            people=people, rows=_people_rows(ex, people, banned),
            missing_email=[p for p in people if not p.email],
            draw_ok=len(people) >= 3 and SS.draw(ok) is not None,
            too_few=len(people) < 3,
            # Pairings: the owner's own, and only once he chose Reveal.
            pairs=(list(ex.pairs.select_related('giver', 'receiver').order_by('giver__first_name'))
                   if (mine and ex.revealed_at) else []),
            paired=set(now),
            redraw_needed=bool(need), redraw_ok=fix is not None,
            redraw_emails=(sum(1 for g in fix if now.get(g) != fix[g]) if fix else 0),
            budget_text=SS.euros(ex.budget),
            event_over=bool(ex.event_date and ex.event_date < timezone.localdate()))
        if mine:
            taken = {p.contact_id for p in people if p.contact_id}
            taken_email = {p.email.lower() for p in people}
            ctx['contacts'] = [c for c in Contact.objects.for_user(request.user).order_by('name')
                               if c.email and c.pk not in taken and c.email.lower() not in taken_email]
    return render(request, 'secret_santa.html', ctx)


def _when(e):
    """For sorting, newest first: an event's date, else the end of its year."""
    return (e.year, e.event_date or date(e.year, 12, 31), e.pk)


def _status(e):
    """RB11 - (words, pill) for the list: being set up, drawn, revealed."""
    if e.reveal_sent_at:
        return 'Big reveal sent %s' % e.reveal_sent_at.strftime('%d %b').lstrip('0'), 'good'
    if e.drawn_at:
        return 'Drawn & sent', 'info'
    return 'Being set up', 'neutral'


def _next_title(e):
    """The copy's name: this one's, a year on ("Christmas 2026 - Family"
    becomes "Christmas 2027 - Family")."""
    return re.sub(r'\b%d\b' % e.year, str(e.year + 1), e.title) if str(e.year) in e.title else e.title


def _next_date(d):
    if d is None:
        return None
    try:
        return d.replace(year=d.year + 1)
    except ValueError:           # 29 February
        return d.replace(year=d.year + 1, day=28)


def _copy_data(e):
    """What the Copy pop-up starts with."""
    nd = None if e.details_later else _next_date(e.event_date)
    return {'src': e.pk, 'title': _next_title(e), 'name': e.title,
            'date': nd.isoformat() if nd else '', 'later': '1' if e.details_later else ''}


def _list_page(request, events, others, back):
    """RB11 - every Secret Santa he can open, newest first: his own and the
    household's, in one table. Personal, so nothing is logged."""
    show = request.GET.get('show')
    show = show if show in ('mine', 'household') else 'all'
    pick = (events if show == 'mine' else others if show == 'household' else events + others)
    pick = sorted(pick, key=_when, reverse=True)
    every = events + others
    ids = [e.pk for e in every]
    counts = dict(SantaPerson.objects.filter(exchange_id__in=ids).values_list('exchange_id')
                  .annotate(n=Count('id')).values_list('exchange_id', 'n'))
    today = timezone.localdate()
    names = dict(SantaExchange.OCCASIONS)
    rows = []
    for e in pick:
        words, tone = _status(e)
        rows.append({'e': e, 'mine': e.owner_id == request.user.pk, 'people': counts.get(e.pk, 0),
                     'occasion': (e.occasion_name or 'Other') if e.occasion == SantaExchange.OTHER
                     else names.get(e.occasion, '').replace(' / company party', ' party'),
                     'budget': SS.euros(e.budget), 'status': words, 'tone': tone,
                     'organiser': 'You' if e.owner_id == request.user.pk
                     else (e.owner.first_name or e.owner.get_username()),
                     'copy': _copy_data(e)})
    emails = set(SantaPerson.objects.filter(exchange_id__in=ids).values_list('email', flat=True))
    ctx = {'rows': rows, 'show': show, 'has_others': bool(others),
           'stats': {'count': len(every),
                     'since': min((e.year for e in every), default=None),
                     'coming': sum(1 for e in every if not e.reveal_sent_at
                                   and (e.event_date is None or e.event_date >= today)),
                     'people': len({m.lower() for m in emails}),
                     'gifts': SantaPair.objects.filter(exchange_id__in=ids).count()},
           'back_url': reverse(back[0]), 'back_label': back[1]}
    return render(request, 'secret_santa_list.html', ctx)


# --------------------------------------------------------------------------
# RB11 - Who drew whom, by year
# --------------------------------------------------------------------------
def _series(e):
    """Events of one series share a name once the year is taken out:
    "Christmas 2025 - Family" and "Christmas 2026 - Family"."""
    t = re.sub(r'\b(19|20)\d{2}\b', ' ', e.title)
    t = re.sub(r'\s+', ' ', re.sub(r'^[\s\-\u2013\u2014\u00b7:]+|[\s\-\u2013\u2014\u00b7:]+$', '', t)).strip()
    return t or dict(SantaExchange.OCCASIONS).get(e.occasion, 'Secret Santa')


def _shown(e, user):
    """Whose pairs may show: his own once he pressed Reveal or sent the big
    reveal; someone else's only once their big reveal went to everyone."""
    if e.owner_id == user.pk:
        return bool(e.revealed_at or e.reveal_sent_at)
    return bool(e.reveal_sent_at)


@login_required
@permission_required(PERM, raise_exception=True)
def secret_santa_history(request):
    every = list(SantaExchange.objects.filter(owner=request.user)) + _others(request.user)
    groups = {}
    for e in sorted(every, key=_when, reverse=True):
        name = _series(e)
        key = '%s-%s' % (e.owner_id, re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or 'x')
        g = groups.setdefault(key, {'key': key, 'name': name, 'events': [],
                                    'owner': None if e.owner_id == request.user.pk
                                    else (e.owner.first_name or e.owner.get_username())})
        g['events'].append(e)
    order = list(groups.values())
    want = request.GET.get('g')
    cur = groups.get(want) or next((g for g in order if any(_shown(e, request.user) for e in g['events'])),
                                   order[0] if order else None)
    ctx = {'groups': order, 'cur': cur, 'cols': [], 'rows': [], 'hidden': []}
    if cur is not None:
        cols = [e for e in cur['events'] if _shown(e, request.user)]
        ctx['hidden'] = [e for e in cur['events'] if not _shown(e, request.user)]
        people = {}
        for e in cols:
            pairs = {p.giver_id: p.receiver for p in e.pairs.select_related('receiver')}
            for p in e.people.all():
                k = p.email.lower()
                row = people.setdefault(k, {'name': p.full_name, 'me': k == (request.user.email or '').lower(),
                                            'cells': {}})
                r = pairs.get(p.pk)
                row['cells'][e.pk] = r.full_name if r is not None else ''
        rows = sorted(people.values(), key=lambda r: r['name'].lower())
        for r in rows:
            r['cells'] = [{'to': r['cells'][e.pk], 'col': e.title} if e.pk in r['cells']
                          else {'out': True, 'col': e.title} for e in cols]
        ctx['cols'] = [{'e': e, 'how': ('Big reveal sent %s' % e.reveal_sent_at.strftime('%d %b').lstrip('0'))
                        if e.reveal_sent_at else 'You pressed Reveal'} for e in cols]
        ctx['rows'] = rows
    return render(request, 'secret_santa_history.html', ctx)


def _me(ex, user):
    """RA34, 27 Nov 2026 - who the test and the preview greet. Demetri:
    "why is my name at the top not my nickname?" His own row in the event
    (by his login email), so it reads as his real email will - Ho ho ho,
    Papa! Only when he is not in the event, his login's first name."""
    mail = (user.email or '').strip().lower()
    if mail:
        row = next((p for p in ex.people.all() if p.email.lower() == mail), None)
        if row is not None:
            return row
    return SantaPerson(first_name=(user.first_name or user.get_username()).split(' ')[0])


def _others(user):
    """RA32 - the other people's Secret Santas this user may VIEW: owners in
    the same household (workspace), newest Christmas first."""
    ws = _user_workspace(user)
    if ws is None:
        return []
    return list(SantaExchange.objects.filter(owner__profile__workspace=ws)
                .exclude(owner=user).select_related('owner')
                .order_by('-year', 'owner__first_name'))


@login_required
@permission_required(PERM, raise_exception=True)
def secret_santa_preview(request):
    """The email as everyone will see it, with a made-up recipient."""
    ex = _mine(request, request.GET.get('ex'))
    if ex is None:
        ex = get_object_or_404(SantaExchange.objects.filter(owner=request.user, year=_year(request.GET.get('year')) or 0)
                               .order_by('-id')[:1])
    me = _me(ex, request.user)
    _s, _t, body = SS.message(ex, request.GET.get('kind') if request.GET.get('kind') in
                              ('draw', 'week', 'day', 'reveal') else 'draw', me, "Your recipient's name")
    return HttpResponse(body)


@login_required
@require_POST
@permission_required(PERM, raise_exception=True)
def secret_santa_save(request):
    P = request.POST
    action = P.get('action') or ''
    year = _year(P.get('year')) or _this_christmas()
    if action == 'copy':
        return _copy(request)
    # RA32 - the event by its id, and only ever one of his own. A post that
    # names only a year (as RA31's pages did) means his latest that year.
    if P.get('ex'):
        ex = _mine(request, P.get('ex'))
        if ex is None:
            messages.error(request, 'That Secret Santa is not one of yours.')
            return redirect(reverse('secret_santa'))
    elif action == 'event':
        ex = None
    else:
        ex = SantaExchange.objects.filter(owner=request.user, year=year).order_by('-id').first()

    if action == 'event':
        # RA35, 28 Nov 2026 - Demetri: Occasion, Name, Budget and Rules are
        # required; Date, Time and Place too, unless "not decided yet" is
        # ticked (then they are cleared). Adding them later, after the draw,
        # asks to send everyone the details.
        later = P.get('details_later') == '1'
        when = None if later else _date(P.get('event_date'))
        missing = [n for n, v in (('Occasion', P.get('occasion') in dict(SantaExchange.OCCASIONS)),
                                  ('Name', (P.get('title') or '').strip()),
                                  ('Budget', _money(P.get('budget')) is not None),
                                  ('Rules', (P.get('rules') or '').strip()))if not v]
        if not later:
            missing += [n for n, v in (('Date', when), ('Time', _time(P.get('event_time'))),
                                       ('Place', (P.get('place') or '').strip())) if not v]
        if missing:
            messages.error(request, 'Please fill in: %s. (Not sure of the date, time and place yet? '
                                    'Tick "Date, time and place not decided yet".)' % ', '.join(missing))
            return redirect(_url(ex) if ex is not None else reverse('secret_santa') + '?new=1')
        occ = P.get('occasion')
        # A Christmas belongs to its December (a January party counts with
        # it); any other occasion to the year of its date.
        y = (_christmas_of(when) if occ == SantaExchange.CHRISTMAS else when.year) if when else year
        if ex is None:
            ex = SantaExchange(owner=request.user, year=y)
        elif when and not ex.drawn_at:
            ex.year = y
        ex.occasion = occ
        ex.occasion_name = (P.get('occasion_name') or '').strip()[:60] if occ == SantaExchange.OTHER else ''
        default = {SantaExchange.CHRISTMAS: 'Christmas %s' % ex.year,
                   SantaExchange.OFFICE: 'Office party %s' % ex.year}.get(
                       occ, ('%s %s' % (ex.occasion_name or 'Secret Santa', ex.year)))
        title = (P.get('title') or '').strip()[:120] or default
        ex.title = title
        was_later = bool(ex.pk and ex.details_later)
        ex.details_later = later
        ex.event_date = when
        ex.event_time = None if later else _time(P.get('event_time'))
        ex.place = '' if later else (P.get('place') or '').strip()[:200]
        ex.budget = _money(P.get('budget'))
        ex.rules = (P.get('rules') or '').strip()[:2000]
        if not later:            # greyed out while there is no date: keep them as they were
            ex.remind_week = P.get('remind_week') == '1'
            ex.remind_day = P.get('remind_day') == '1'
        ask = bool(was_later and not later and ex.drawn_at)
        if ask:
            ex.details_due = True
        elif later:
            ex.details_due = False
        ex.save()
        messages.success(request, 'Saved.')
        return redirect(_url(ex) + ('&ask=details' if ask else ''))

    if ex is None:
        messages.error(request, 'Save the event first.')
        return redirect(reverse('secret_santa'))
    back = redirect(_url(ex))
    locked = ex.drawn_at is not None
    people = ex.people

    # RA32 - after the draw the people and exclusions still change; when a
    # change leaves someone without a standing pair, say so at once (the
    # page's Redraw and send does the rest).
    if action in ('person_add', 'contacts_add', 'person_edit', 'person_remove', 'exclude', 'unexclude'):
        resp = _change(request, ex, action, people)
        if locked and action in ('person_add', 'contacts_add', 'person_remove', 'exclude'):
            ok, _b = SS.allowed(ex)
            if SS.stale(ok, SS.current(ex)):
                messages.warning(request, 'The names were already drawn, so the draw needs updating: '
                                          'press Redraw and send. Only the people affected get an email.')
        return resp


    if action == 'test':
        if not request.user.email:
            messages.error(request, 'Your login has no email address to send the test to.')
            return back
        me = _me(ex, request.user)
        subject, text, body = SS.message(ex, 'test', me, "Your recipient's name")
        try:
            SS.send_one(ex, request.user.email, subject, text, body)
        except Exception:
            messages.error(request, 'The test email could not be sent. Try again in a minute.')
            return back
        messages.success(request, 'A test email went to %s.' % request.user.email)
        return back

    if action == 'unlock':
        # Someone drops out or joins: the pairings go, the page unlocks,
        # nobody is emailed until Draw and send is pressed again.
        with transaction.atomic():
            ex.pairs.all().delete()
            ex.drawn_at = ex.revealed_at = None
            ex.week_sent_at = ex.day_sent_at = ex.reveal_sent_at = None
            ex.save()
            people.update(emailed_at=None)
        messages.success(request, 'The draw is undone. Change what you need, then Draw and send again.')
        return back

    if action == 'draw':
        everyone = list(people.all())
        if len(everyone) < 3:
            messages.error(request, 'At least three people are needed.')
            return back
        if locked:
            messages.error(request, 'The names are already drawn.')
            return back
        ok, _banned = SS.allowed(ex, everyone)
        got = SS.draw(ok)
        if got is None:
            messages.error(request, 'No draw is possible with these exclusions. Remove one and try again.')
            return back
        with transaction.atomic():
            ex.pairs.all().delete()
            SantaPair.objects.bulk_create([SantaPair(exchange=ex, giver_id=g, receiver_id=r)
                                           for g, r in got.items()])
            ex.drawn_at = timezone.now()
            ex.revealed_at = None
            ex.week_sent_at = ex.day_sent_at = ex.reveal_sent_at = None
            ex.save()
            people.update(emailed_at=None)
        sent, failed = SS.send_kind(ex, 'draw')
        if failed:
            messages.error(request, 'Drawn. %d email%s sent; not sent to %s - use Resend on their row.'
                           % (sent, '' if sent == 1 else 's', ', '.join(failed)))
        else:
            messages.success(request, 'Drawn, and %d email%s sent.' % (sent, '' if sent == 1 else 's'))
        return back

    if action == 'redraw':
        # RA32 - keep every pair that still stands; re-pair only the people
        # the change left out. A newcomer gets the normal email, anyone
        # whose person changed gets "Change of plan"; nobody else is emailed.
        if not locked:
            return back
        everyone = list(people.all())
        if len(everyone) < 3:
            messages.error(request, 'At least three people are needed.')
            return back
        ok, _banned = SS.allowed(ex, everyone)
        now = SS.current(ex)
        got = SS.repair(ok, now)
        if got is None:
            messages.error(request, 'No draw is possible with these exclusions. Remove one and try again.')
            return back
        moved = {g for g in got if now.get(g) != got[g]}
        if not moved:
            messages.success(request, 'Nothing to redraw: everyone still has their person.')
            return back
        fresh = {p.pk for p in everyone if p.pk in moved and not p.emailed_at}
        with transaction.atomic():
            ex.pairs.filter(giver_id__in=moved).delete()
            ex.pairs.filter(receiver_id__in={got[g] for g in moved}).delete()
            SantaPair.objects.bulk_create([SantaPair(exchange=ex, giver_id=g, receiver_id=got[g])
                                           for g in moved])
        s1, f1 = SS.send_kind(ex, 'draw', only=fresh) if fresh else (0, [])
        s2, f2 = SS.send_kind(ex, 'change', only=moved - fresh) if moved - fresh else (0, [])
        sent, failed = s1 + s2, f1 + f2
        msg = 'Redrawn: %d %s a new person, everyone else keeps theirs. %d email%s sent.' % (
            len(moved), 'person has' if len(moved) == 1 else 'people have', sent, '' if sent == 1 else 's')
        if failed:
            messages.error(request, msg + ' Not sent to %s - use Resend on their row.' % ', '.join(failed))
        else:
            messages.success(request, msg)
        return back

    if action == 'details_send':
        # RA35 - the date, time and place, to everyone drawn, with a reminder
        # of whom they are buying for. Nobody's pairing changes.
        if not ex.drawn_at or ex.details_later:
            return back
        sent, failed = SS.send_kind(ex, 'details')
        ex.details_due = False
        ex.save(update_fields=['details_due'])
        msg = 'The date, time and place went to %d %s.' % (sent, 'person' if sent == 1 else 'people')
        if failed:
            messages.error(request, msg + ' Not sent to %s.' % ', '.join(failed))
        else:
            messages.success(request, msg)
        return back

    if action == 'resend':
        p = get_object_or_404(SantaPerson, pk=P.get('pid'), exchange=ex)
        if not locked:
            return back
        sent, failed = SS.send_kind(ex, 'draw', only={p.pk})
        if sent:
            messages.success(request, 'Sent again to %s.' % p.called)
        else:
            messages.error(request, 'The email to %s could not be sent. Try again in a minute.' % p.called)
        return back

    if action == 'reveal':
        if locked:
            ex.revealed_at = timezone.now()
            ex.save(update_fields=['revealed_at', 'updated_at'])
        return back

    if action == 'reveal_send':
        if not locked:
            return back
        sent, failed = SS.send_kind(ex, 'reveal')
        ex.reveal_sent_at = timezone.now()
        ex.save(update_fields=['reveal_sent_at', 'updated_at'])
        messages.success(request, 'The big reveal went to %d %s.%s' % (
            sent, 'person' if sent == 1 else 'people',
            (' Not sent to %s.' % ', '.join(failed)) if failed else ''))
        return back

    messages.error(request, 'Unknown action.')
    return back


def _copy(request):
    """RB11 - a new Secret Santa from an old one: its people and exclusions,
    occasion, budget, rules, time and place; a new name and date. Never its
    draw, emails or reveal - the copy starts as Being set up. The old one
    may be his or one of the household's he can view."""
    P = request.POST
    raw = str(P.get('src') or '')
    src = None
    if raw.isdigit():
        src = (SantaExchange.objects.filter(owner=request.user, pk=int(raw)).first()
               or next((o for o in _others(request.user) if o.pk == int(raw)), None))
    if src is None:
        messages.error(request, 'That Secret Santa is not one you can copy.')
        return redirect(reverse('secret_santa'))
    title = (P.get('title') or '').strip()[:120]
    if not title:
        messages.error(request, 'Give the new Secret Santa a name.')
        return redirect(reverse('secret_santa'))
    when = None if src.details_later else _date(P.get('event_date'))
    later = when is None
    if when:
        y = _christmas_of(when) if src.occasion == SantaExchange.CHRISTMAS else when.year
    else:
        y = src.year + 1
    with transaction.atomic():
        new = SantaExchange.objects.create(
            owner=request.user, year=y, title=title, occasion=src.occasion,
            occasion_name=src.occasion_name, details_later=later, event_date=when,
            event_time=None if later else src.event_time, place='' if later else src.place,
            budget=src.budget, rules=src.rules, remind_week=src.remind_week, remind_day=src.remind_day)
        ids = {}
        for p in src.people.all():
            ids[p.pk] = SantaPerson.objects.create(
                exchange=new, contact=p.contact, first_name=p.first_name, surname=p.surname,
                nickname=p.nickname, email=p.email).pk
        SantaExclusion.objects.bulk_create([
            SantaExclusion(exchange=new, giver_id=ids[x.giver_id], receiver_id=ids[x.receiver_id])
            for x in src.exclusions.all() if x.giver_id in ids and x.receiver_id in ids])
    n = len(ids)
    messages.success(request, 'Copied: %d %s and %s exclusions. Check the details, then Draw and send.%s' % (
        n, 'person' if n == 1 else 'people', new.exclusions.count(),
        ' The date, time and place are to be confirmed.' if later else ''))
    return redirect(_url(new))


def _change(request, ex, action, people):
    """The changes to the people and exclusions, drawn or not."""
    P = request.POST
    back = redirect(_url(ex))
    if action == 'person_add':
        if people.count() >= SantaExchange.MAX_PEOPLE:
            messages.error(request, 'Up to %d people.' % SantaExchange.MAX_PEOPLE)
            return back
        first = (P.get('first_name') or '').strip()[:80]
        email = _email(P.get('email'))
        if not first or not email:
            messages.error(request, 'A name and a valid email are needed.')
            return back
        if people.filter(email__iexact=email).exists():
            messages.error(request, '%s is already in.' % email)
            return back
        surname = (P.get('surname') or '').strip()[:80]
        contact = None
        workspace = _user_workspace(request.user)
        if P.get('save_contact') == '1' and workspace is not None:
            contact = Contact.objects.create(
                name=('%s %s' % (first, surname)).strip(), email=email,
                relationship='other', workspace=workspace, created_by=request.user)
        SantaPerson.objects.create(exchange=ex, first_name=first, surname=surname,
                                   nickname=(P.get('nickname') or '').strip()[:80],
                                   email=email, contact=contact)
        messages.success(request, '%s added.' % first)
        return back

    if action == 'contacts_add':
        mine = {c.pk: c for c in Contact.objects.for_user(request.user)}
        n = 0
        for raw in P.getlist('contact'):
            c = mine.get(int(raw)) if raw.isdigit() else None
            if c is None or not c.email or people.filter(email__iexact=c.email).exists():
                continue
            if people.count() >= SantaExchange.MAX_PEOPLE:
                messages.error(request, 'Up to %d people.' % SantaExchange.MAX_PEOPLE)
                break
            first, surname = _split_name(c.name)
            SantaPerson.objects.create(exchange=ex, contact=c, first_name=first[:80],
                                       surname=surname[:80], email=c.email)
            n += 1
        if n:
            messages.success(request, '%d added from your contacts.' % n)
        return back

    if action == 'person_edit':
        p = get_object_or_404(SantaPerson, pk=P.get('pid'), exchange=ex)
        first = (P.get('first_name') or '').strip()[:80]
        email = _email(P.get('email'))
        if not first or not email:
            messages.error(request, 'A name and a valid email are needed.')
            return back
        if people.filter(email__iexact=email).exclude(pk=p.pk).exists():
            messages.error(request, '%s is already in.' % email)
            return back
        moved = p.email.lower() != email.lower()
        p.first_name, p.email = first, email
        p.surname = (P.get('surname') or '').strip()[:80]
        p.nickname = (P.get('nickname') or '').strip()[:80]
        p.save()
        if moved and ex.drawn_at and ex.pairs.filter(giver=p).exists():
            messages.success(request, '%s saved. Their email went to the old address - press Resend '
                                      'on their row to send it to the new one.' % first)
        else:
            messages.success(request, '%s saved.' % first)
        return back

    if action == 'person_remove':
        p = get_object_or_404(SantaPerson, pk=P.get('pid'), exchange=ex)
        p.delete()
        messages.success(request, '%s removed.' % p.first_name)
        return back

    if action == 'exclude':
        g = people.filter(pk=P.get('giver')).first()
        r = people.filter(pk=P.get('receiver')).first()
        if g is None or r is None or g.pk == r.pk:
            messages.error(request, 'Choose two different people.')
            return back
        SantaExclusion.objects.get_or_create(exchange=ex, giver=g, receiver=r)
        if P.get('both') == '1':
            SantaExclusion.objects.get_or_create(exchange=ex, giver=r, receiver=g)
        messages.success(request, '%s will not buy for %s%s.' % (
            g.called, r.called, ' (and the other way round)' if P.get('both') == '1' else ''))
        return back

    if action == 'unexclude':
        q = ex.exclusions.filter(giver_id=P.get('giver'), receiver_id=P.get('receiver'))
        if P.get('both') == '1':
            q = q | ex.exclusions.filter(giver_id=P.get('receiver'), receiver_id=P.get('giver'))
        q.delete()
        return back

    return back
