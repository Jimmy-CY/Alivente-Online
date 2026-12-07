# -*- coding: utf-8 -*-
"""travel/views_places.py - TR-4, 15 Nov 2026. Travel, stage 4: places.

A place is somewhere to go with no booking - a museum, a garden, a
restaurant. It is added by name, by link, or from Google Maps on the
phone (Share -> Travel); Claude looks it up (travel/places.py). With a day
it sits on the itinerary among the bookings; without one, on the trip's
things to do. Everyone on the trip can add, move, tick off and remove them -
the same as bookings.

The same views serve the computer and the phone: a form posted from the
phone carries next=/travel/m/... and comes back there.
"""
import datetime as dt

from django.contrib import messages
from django.urls import reverse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import places as P
from .models import Place, trips_for
from .views import span, travel_view


def _trip(request, trip_id):
    return get_object_or_404(trips_for(request.user), pk=trip_id)


def _place(request, place_id):
    return get_object_or_404(Place.objects.filter(
        trip__in=trips_for(request.user)).select_related('trip'),
        pk=place_id)


def _next(request, default):
    nxt = request.POST.get('next') or request.GET.get('next') or ''
    if nxt.startswith('/travel/') and '//' not in nxt:
        return redirect(nxt)
    return redirect(default)


def _back(request, default):
    """RA47 - the page to come back to: next= in the request, else the
    travel page you came from, else `default`. Never a place's own page or
    the add page (those would send you round in a circle)."""
    import re as _re
    from urllib.parse import urlsplit
    cands = [request.POST.get('next'), request.GET.get('next')]
    ref = urlsplit(request.META.get('HTTP_REFERER') or '')
    if not ref.netloc or ref.netloc == request.get_host():
        cands.append(ref.path + ('?' + ref.query if ref.query else ''))
    for v in cands:
        v = (v or '').strip()
        if v.startswith('/travel/') and '//' not in v and not _re.match(
                r'^/travel/(m/)?(place/\d+/|\d+/place/new/|trip/\d+/place/'
                r'new/)', v):
            return v
    return default


def _date(v):
    try:
        return dt.date.fromisoformat((v or '').strip()[:10])
    except ValueError:
        return None


def _time(v):
    try:
        return dt.time.fromisoformat((v or '').strip()[:5])
    except ValueError:
        return None


def trip_days(t):
    """The days a place can go on: the trip's, first to last (60 at most)."""
    start, end = span(t, list(t.bookings.all()))
    out = []
    if start:
        d, end = start, min(end or start, start + dt.timedelta(days=60))
        while d <= end:
            out.append(d)
            d += dt.timedelta(days=1)
    return out


def _fields(place, post, new=False):
    """The typed fields onto a place. A typed value always wins over a
    looked-up one."""
    s = lambda k, n: (post.get(k) or '').strip()[:n]            # noqa: E731
    if not new:
        if s('name', 160):
            place.name = s('name', 160)
        kind = post.get('kind')
        if kind in dict(Place.KINDS):
            place.kind = kind
        place.address = s('address', 255)
        place.hours = s('hours', 255)
        place.price = s('price', 120)
        w = s('website', 500)
        place.website = w if w.startswith(('https://', 'http://')) else ''
        # RA46 - your visit length in minutes; empty goes back to the
        # web's estimate.
        if 'visit_minutes' in post:
            try:
                m = int((post.get('visit_minutes') or '').strip() or 0)
            except ValueError:
                m = 0
            place.visit_minutes = m if 15 <= m <= 600 else None
    place.notes = (post.get('notes') or '').strip()[:2000]
    if 'day' in post:
        place.day = _date(post.get('day'))
        place.time = _time(post.get('time')) if place.day else None
    return place


@travel_view
def place_new(request, trip_id):
    """Add a place: a name, a pasted link, or what Google Maps shared."""
    t = _trip(request, trip_id)
    if request.method == 'POST':
        q = (request.POST.get('q') or '').strip()[:500]
        name, address, link = P.parse_query(q)
        if not name and not link:
            messages.error(request, 'Type a name, or paste a link.')
            return redirect('travel:place_new', trip_id=t.pk)
        p = Place(trip=t, name=name or link[:160], address=address,
                  query=q, added_by=request.user)
        if link:
            if P.is_maps(link):
                p.maps_link = link
            elif link.startswith('https://'):
                p.website = link
        _fields(p, request.POST, new=True)
        # Looked up unless they asked not to (a name of their own).
        if request.POST.get('lookup', '1') == '1':
            p.lookup = 'waiting'
        p.save()
        if p.lookup == 'waiting':
            P.start(p)
        else:
            P.link_place(p)
        messages.success(request, '%s added to %s.' % (
            p.name, 'Things to do' if not p.day else
            p.day.strftime('%a %d %b').replace(' 0', ' ')))
        # RA47 - the place's page carries where you came from, so its
        # Save (and Back, and Remove) takes you there.
        from urllib.parse import quote
        back = _back(request, _home(request, t))
        if request.path.startswith('/travel/m/'):
            url = reverse('travel:m_place', kwargs={'place_id': p.pk})
        else:
            url = reverse('travel:place', kwargs={'place_id': p.pk})
        return redirect('%s?next=%s' % (url, quote(back, safe='/?=&')))
    return render(request, _tpl(request), {
        'trip': t, 'p': None, 'tab': 'trips', 'days': trip_days(t),
        'q': request.GET.get('q', ''), 'kinds': Place.KINDS,
        'day_pick': request.GET.get('day', ''),
        'back': _back(request, _home(request, t))})


@travel_view
def place(request, place_id):
    """One place: what is known about it, and changing it."""
    p = _place(request, place_id)
    if p.lookup == 'waiting' and (p.started is None or p.started <
                                  _stale()):
        P.start(p)
    if request.method == 'POST':
        from .planner import kind_minutes
        before = (p.day, p.time, kind_minutes(p))
        _fields(p, request.POST)
        p.save()
        messages.success(request, 'Saved.')
        # RA47 - back to the page you came from.
        back = (request.POST.get('back') or '').strip()
        if back.startswith('/travel/') and '//' not in back:
            # RA50 - and room made after it when it got longer or moved.
            return _room(request, p, before, redirect(back))
        if request.path.startswith('/travel/m/'):
            return _room(request, p, before, _next(
                request, '/travel/m/trip/%d/?tab=itinerary' % p.trip_id))
        return _room(request, p, before,
                     _next(request, '/travel/%d/itinerary/' % p.trip_id))
    looking = 0
    if p.lookup == 'waiting':
        from django.utils import timezone
        looking = max(0, int((timezone.now() - (p.started or p.created_at))
                             .total_seconds()))
    return render(request, _tpl(request), {
        'trip': p.trip, 'p': p, 'tab': 'trips', 'days': trip_days(p.trip),
        'kinds': Place.KINDS,
        # RA47 - where Save, Back and Remove go; how long the look-up
        # has been running (the timer on the grey cover counts on from it)
        'back': _back(request, _home(request, p.trip, p)),
        'looking': looking})


def _retime(request, t, day):
    """RA47 - give the moved thing to do a time that fits where it now is.
    [{key, name, time, was, tight, said}] - empty when it already fitted,
    or what moved was a booking."""
    from .dayorder import retime, saved_for
    from .phone import day_rows
    k = request.POST.get('moved') or request.POST.get('move') or ''
    if not (k.startswith('p') and k[1:].isdigit()) or \
            request.POST.get('reset') or request.POST.get('times'):
        return []
    rows = day_rows(list(t.bookings.prefetch_related('travellers')),
                    list(t.places.all()), day, saved_for(t))
    got = retime(list(rows), k, day)
    if not got:
        return []
    when, tight = got
    p = t.places.filter(pk=int(k[1:]), day=day).first()
    if p is None:
        return []
    was = p.time.strftime('%H:%M') if p.time else ''
    p.time = when
    p.save(update_fields=['time', 'updated_at'])
    now = when.strftime('%H:%M')
    said = '%s now %s' % (p.name, now)
    if tight:
        said += ' - no room before the next one, check the time'
    return [{'key': k, 'name': p.name, 'time': now, 'was': was,
             'tight': tight, 'said': said}]


def _room(request, p, before, resp):
    """RA50 - when a thing to do's day, time or visit length changed: make
    room after it (dayorder.make_room), say what moved, keep it for Undo
    (the session), and add retimed=1 to where we go next, so that page
    shows the line with its Undo button."""
    from .dayorder import make_room
    from .planner import kind_minutes
    if (p.day, p.time, kind_minutes(p)) == before or \
            getattr(resp, 'status_code', 0) != 302:
        return resp
    moved = make_room(p)
    if not moved:
        return resp
    said = ', '.join('%s now %s' % (m['name'], m['time']) for m in moved)
    if any(m['tight'] for m in moved):
        said += ' - it runs into a booking, check the time'
    request.session['tv_untime'] = {
        'trip': p.trip_id, 'said': said,
        'times': {str(m['pk']): m['was'] for m in moved}}
    loc = resp['Location']
    base, _h, frag = loc.partition('#')
    resp['Location'] = base + ('&' if '?' in base else '?') + 'retimed=1' + (
        '#' + frag if frag else '')
    return resp


@travel_view
@require_POST
def place_untime(request, trip_id):
    """RA50 - Undo: the things to do a longer visit moved go back to their
    times."""
    t = _trip(request, trip_id)
    u = request.session.pop('tv_untime', None) or {}
    if u.get('trip') == t.pk:
        for pk, was in (u.get('times') or {}).items():
            q = t.places.filter(pk=int(pk)).first()
            if q is not None:
                q.time = _time(was) if was else None
                q.save(update_fields=['time', 'updated_at'])
        messages.success(request, 'Back as it was.')
    nxt = (request.POST.get('next') or '').replace('retimed=1', '')
    if nxt.startswith('/travel/') and '//' not in nxt:
        return redirect(nxt.rstrip('?&'))
    if request.path.startswith('/travel/m/'):
        return redirect('/travel/m/trip/%d/?tab=itinerary' % t.pk)
    return redirect('/travel/%d/itinerary/' % t.pk)


def _home(request, t, p=None):
    """RA47 - where a place's pages go back to when nothing says where:
    Things to do, or the itinerary for a place on a day."""
    m = (request.resolver_match.url_name or '').startswith('m_') or \
        request.path.startswith('/travel/m/')
    if p is not None and p.day:
        return ('/travel/m/trip/%d/?tab=itinerary' % t.pk if m else
                '/travel/%d/itinerary/' % t.pk)
    return ('/travel/m/trip/%d/?tab=wish' % t.pk if m else
            '/travel/%d/wish-list/' % t.pk)


def _tpl(request):
    """The phone's page under /travel/m/, the computer's otherwise."""
    m = (request.resolver_match.url_name or '').startswith('m_')
    return 'travel/m/place.html' if m else 'travel/place_form.html'


def _stale():
    from django.utils import timezone
    return timezone.now() - P.STALE


@travel_view
@require_POST
def place_move(request, place_id):
    """To a day (and a time), or back to the wish list.

    TR-5 (Demetri, 16 Nov: "To Move, you should at least need as a minimum
    to have a date"): Things to do's Move sends need_day, and is refused
    without one - the day list starts on "Choose a day..." and is
    required. Back to Things to do is its own button (to_wish)."""
    p = _place(request, place_id)
    if request.POST.get('need_day') and not _date(request.POST.get('day')):
        messages.error(request, 'Choose a day first.')
        return _next(request, '/travel/%d/wish-list/' % p.trip_id)
    if request.POST.get('to_wish'):
        p.day, p.time = None, None
        p.save(update_fields=['day', 'time', 'updated_at'])
        messages.success(request, '%s: in Things to do.' % p.name)
        return _next(request, '/travel/%d/wish-list/' % p.trip_id)
    from .planner import kind_minutes
    before = (p.day, p.time, kind_minutes(p))
    p.day = _date(request.POST.get('day'))
    p.time = _time(request.POST.get('time')) if p.day else None
    p.save(update_fields=['day', 'time', 'updated_at'])
    messages.success(request, '%s: %s.' % (p.name, 'in Things to do'
                                           if not p.day else
                                           p.day.strftime('%a %d %b')
                                           .replace(' 0', ' ')))
    return _room(request, p, before,
                 _next(request, '/travel/%d/itinerary/' % p.trip_id))


@travel_view
@require_POST
def place_length(request, place_id):
    """RA46 - your visit length in minutes; empty or Back to the web's
    estimate clears it. Plan my days uses it from then on."""
    p = _place(request, place_id)
    from .planner import kind_minutes
    before = (p.day, p.time, kind_minutes(p))      # RA50
    raw = '' if request.POST.get('reset') else \
        (request.POST.get('visit_minutes') or '').strip()
    try:
        m = int(raw or 0)
    except ValueError:
        m = -1
    if raw and not 15 <= m <= 600:
        messages.error(request, 'A visit length is 15 to 600 minutes.')
    else:
        p.visit_minutes = m or None
        p.save(update_fields=['visit_minutes', 'updated_at'])
        messages.success(request, '%s: %s.' % (
            p.name, 'visit length %d min' % m if m else
            'back to the web\'s estimate'))
    return _room(request, p, before,
                 _next(request, '/travel/place/%d/' % p.pk))


@travel_view
@require_POST
def place_done(request, place_id):
    p = _place(request, place_id)
    p.done = not p.done
    p.save(update_fields=['done', 'updated_at'])
    return _next(request, '/travel/%d/itinerary/' % p.trip_id)


@travel_view
@require_POST
def place_again(request, place_id):
    """Look it up again - TR-5: by what is in the Name box now, so a name
    with the town added is the one searched for."""
    p = _place(request, place_id)
    if 'address' in request.POST:
        # Pressed on the place's own form: what is in its boxes now.
        _fields(p, request.POST)
    elif (request.POST.get('name') or '').strip():
        p.name = request.POST['name'].strip()[:160]
    if P.edited(p) or not p.query:
        p.query = ', '.join(x for x in (p.name, p.address) if x)[:500] \
            if not p.maps_link else p.query
    p.options = []
    p.lookup, p.started, p.lookup_note = 'waiting', None, ''
    p.save()
    P.start(p)
    # RA47 - and still knows where to go back to.
    from urllib.parse import quote
    back = (request.POST.get('back') or '').strip()
    tail = ('?next=' + quote(back, safe='/?=&')
            if back.startswith('/travel/') and '//' not in back else '')
    return _next(request, '/travel/place/%d/%s' % (p.pk, tail))


@travel_view
@require_POST
def place_pick(request, place_id):
    """TR-5 - which of the two or three places was meant (Demetri: "if
    it finds two or three options, then maybe the user must be given
    these options to choose from"). Picking one looks THAT place up;
    None of these keeps the place as it was typed."""
    p = _place(request, place_id)
    opts = p.options or []
    pick = request.POST.get('pick', '')
    if pick.isdigit() and int(pick) < len(opts):
        o = opts[int(pick)]
        p.name = o['name'][:160]
        p.address = o.get('address', '')[:255]
        p.query = ', '.join(x for x in (o['name'], o.get('address'),
                                         o.get('city'), o.get('country'))
                            if x)[:500]
        p.options = []
        p.lookup, p.started, p.lookup_note = 'waiting', None, ''
        p.save()
        P.start(p)
    else:
        p.options = []
        p.lookup = ''
        p.lookup_note = ''
        p.save(update_fields=['options', 'lookup', 'lookup_note',
                              'updated_at'])
        messages.success(request, 'Kept as you typed it - add the town to '
                         'the name and look it up again if you like.')
    return _next(request, '/travel/place/%d/' % p.pk)


@travel_view
@require_POST
def place_delete(request, place_id):
    p = _place(request, place_id)
    tid = p.trip_id
    name = p.name
    p.delete()
    messages.success(request, '%s removed.' % name)
    nxt = request.POST.get('next') or ''
    if nxt.startswith('/travel/') and '/place/' not in nxt:
        return redirect(nxt)
    return redirect('/travel/%d/itinerary/' % tid)


@travel_view
@require_POST
def places_delete(request, trip_id):
    """RA03, 19 Nov 2026 - several Things to do at once (Demetri: "if I
    wanted to do a multi-select and delete of the things to do, how would
    I do this?"): Select, tick, Delete. Only this trip's own; one that came
    from a suggestion may be suggested again."""
    from .models import Idea
    t = _trip(request, trip_id)
    ids = [int(x) for x in request.POST.getlist('p') if x.isdigit()]
    gone = list(t.places.filter(pk__in=ids))
    if gone:
        Idea.objects.filter(trip=t, place__in=gone).delete()
        for p in gone:
            p.delete()
        messages.success(request, '%d thing%s to do deleted.' % (
            len(gone), '' if len(gone) == 1 else 's'))
    else:
        messages.error(request, 'Tick the ones to delete first.')
    phone = request.resolver_match.url_name.startswith('m_')
    return redirect('/travel/m/trip/%d/?tab=wish' % t.pk if phone else
                    '/travel/%d/wish-list/' % t.pk)


@travel_view
@require_POST
def day_order(request, trip_id):
    """TR-9, 16 Nov 2026 - the order of one day of the itinerary (Demetri:
    "should i have the ability to drag and drop items (within a day)").

    keys=b12-start,p7,...  the whole day, as dragged on the computer;
    move=<key>&dir=up|down  one row, on the phone;
    reset=1                 back to the automatic order.
    Only the day's own rows count - anything else sent is dropped.

    RA47 - moved=<key> (the row dragged; on the phone the one moved up or
    down): a thing to do moved there gets a time that fits between its new
    neighbours (dayorder.retime); the answer lists it as retimed, with the
    time it had. times=p7=15:00,p9=  (Undo) puts those times back first."""
    from django.http import JsonResponse
    from .dayorder import key, saved_for
    from .models import DayOrder
    from .phone import day_rows
    t = _trip(request, trip_id)
    day = _date(request.POST.get('day'))
    if not day:
        return JsonResponse({'ok': False, 'error': 'day'}, status=400)
    # RA47 - Undo puts back the times a move gave.
    for part in (request.POST.get('times') or '').split(','):
        k, _s, v = part.partition('=')
        if k.startswith('p') and k[1:].isdigit():
            p = t.places.filter(pk=int(k[1:]), day=day).first()
            if p is not None:
                p.time = _time(v) if v else None
                p.save(update_fields=['time', 'updated_at'])
    if request.POST.get('reset'):
        DayOrder.objects.filter(trip=t, day=day).delete()
        keys = None
    else:
        rows = day_rows(list(t.bookings.prefetch_related('travellers')),
                        list(t.places.all()), day, saved_for(t))
        have = [key(r) for r in rows]
        if request.POST.get('move'):
            k, i = request.POST.get('move'), None
            if k in have:
                i = have.index(k)
            j = None if i is None else (
                i - 1 if request.POST.get('dir') == 'up' else i + 1)
            if i is not None and 0 <= j < len(have):
                have[i], have[j] = have[j], have[i]
            keys = have
        else:
            sent = [k for k in (request.POST.get('keys') or '').split(',')
                    if k in have]
            keys = sent + [k for k in have if k not in sent]
        DayOrder.objects.update_or_create(
            trip=t, day=day, defaults={'keys': ','.join(keys),
                                       'updated_by': request.user})
    retimed = _retime(request, t, day)
    if request.headers.get('x-requested-with') == 'fetch':
        # TR-10 - whether the day now differs from the automatic order, so
        # the page shows or hides "Your order" without reloading.
        rows = day_rows(list(t.bookings.prefetch_related('travellers')),
                        list(t.places.all()), day, saved_for(t))
        return JsonResponse({'ok': True, 'keys': keys or [],
                             'custom': bool(rows.custom),
                             'retimed': retimed})
    for r in retimed:
        messages.success(request, r['said'])
    if request.resolver_match.url_name.startswith('m_'):
        return _next(request, '/travel/m/trip/%d/?tab=itinerary' % t.pk)
    return _next(request, '/travel/%d/itinerary/' % t.pk)
