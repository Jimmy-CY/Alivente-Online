"""TR-9, 16 Nov 2026 - the order of a day on the itinerary.

Demetri, 16 Nov: "On my itinerary, should i have the ability to drag and
drop items (within a day). Like the order on the 9th should be Checkout,
Drop off car, Fly on Ryan Air and then check in."

Two parts:

1. Smart order. A hotel's check-in time (15:00) is the earliest you may
   arrive, not when you do: on a day you travel, a check-in - and a car
   pick-up - goes after the flight, train or ferry that gets you there, and
   says when you land. Which one: the transport arriving in the place's own
   town if the words match; otherwise the last one to arrive that day (not
   one leaving from the hotel's own town - that is the way out).

2. Your own order. Dragged on the computer, moved up and down on the
   phone, kept per trip and day (DayOrder) for everyone on the trip, undone
   by "Back to automatic". A row added later keeps its automatic place.
"""
import datetime as dt
import re

TRANSPORT = ('flight', 'train', 'ferry', 'transfer')
_PLAIN = {'airport', 'international', 'intl', 'station', 'central', 'port',
          'terminal', 'the', 'and', 'hotel', 'street', 'road', 'greece',
          'ireland', 'cyprus', 'spain', 'apartments', 'apartment', 'rooms',
          'car', 'hire', 'rental', 'rent', 'desk'}
LATE = dt.time(23, 59, 59)


def words(*texts):
    out = set()
    for t in texts:
        for w in re.findall(r'[^\W\d_]+', (t or '').lower()):
            if len(w) >= 4 and w not in _PLAIN:
                out.add(w)
    return out


def arrival(b, day):
    """When a transport leaving on `day` gets in: (datetime, next_day)."""
    if b.kind not in TRANSPORT or b.start_date != day or not b.end_time:
        return None
    end_day = b.end_date or b.start_date
    end = dt.datetime.combine(end_day, b.end_time)
    if (not b.end_date and b.start_time and b.end_time < b.start_time):
        end += dt.timedelta(days=1)                   # lands after midnight
    return end


def key(r):
    """A row's name in a saved order."""
    if getattr(r, 'is_place', False):
        return 'p%d' % r.pk
    return 'b%d-%s' % (r.pk, r.what)


def smart(rows, day):
    """rows: on_day's bookings for `day` (each with .what and .when).
    Sets .arrive (the landing time), .arrive_next (lands after midnight),
    .after (the transport) and .sort_at on check-ins and pick-ups that wait
    for a transport; .sort_at = .when on the rest."""
    gets_in = [(arrival(b, day), b) for b in rows if b.what == 'start']
    gets_in = [(a, b) for a, b in gets_in if a]
    for r in rows:
        r.sort_at = r.when or dt.time(0, 0)
        r.arrive = r.after = None
        r.arrive_next = False
        r.rank = 0 if r.kind in TRANSPORT else 1
        if r.what != 'start' or r.kind not in ('stay', 'car') or not gets_in:
            continue
        own = r.start_time or dt.time(0, 0)
        here = words(r.address, r.title, r.provider, r.from_place,
                     r.to_place)
        later = [(a, b) for a, b in gets_in
                 if a > dt.datetime.combine(day, own) and b is not r and
                 not (here & words(b.from_place))]
        if not later:
            continue
        match = [(a, b) for a, b in later if here & words(b.to_place)]
        a, b = max(match or later, key=lambda x: x[0])
        r.after, r.arrive = b, a.time()
        r.arrive_next = a.date() > day
        r.sort_at = LATE if r.arrive_next else a.time()
        r.rank = 2 if r.kind == 'stay' else 1
    return rows


def ordered(rows, saved):
    """The automatic order with the saved one laid over it: rows the saved
    list knows take its order, in the slots they hold; the others stay
    where the automatic order put them."""
    if not saved:
        return rows, False
    pos = {k: i for i, k in enumerate(saved)}
    known = [r for r in rows if key(r) in pos]
    if len(known) < 2:
        return rows, False
    known.sort(key=lambda r: pos[key(r)])
    it = iter(known)
    out = [next(it) if key(r) in pos else r for r in rows]
    return out, [key(r) for r in out] != [key(r) for r in rows]


# ---------------------------------------------------------------- RA47
# Demetri, 6 Dec 2026: "in the itinerary, after I accept the plan, I am
# able to drag and drop activities. However, even though I move them, it
# still keeps the original time, which is quite confusing." - agreed: the
# moved thing to do gets a time that fits where it was dropped, with Undo.
# Bookings never change time.
GAP = 15        # minutes between two visits, as Plan my days uses


def _m(t):
    return t.hour * 60 + t.minute if t else None


def _t(m):
    return dt.time(min(m, 23 * 60 + 45) // 60, min(m, 23 * 60 + 45) % 60)


def span(r, day):
    """(start, end) in minutes of a row of the day, or None when it has no
    time. A place lasts its visit length; a flight, train or ferry leaving
    that day until it gets in (same day); any other booking is a moment."""
    if getattr(r, 'is_place', False):
        s = _m(r.time)
        if s is None:
            return None
        from .planner import kind_minutes
        return (s, s + kind_minutes(r))
    s = _m(getattr(r, 'when', None))
    if s is None:
        return None
    if getattr(r, 'what', '') == 'start':
        a = arrival(r, day)
        if a and a.date() == day and _m(a.time()) > s:
            return (s, _m(a.time()))
    return (s, s)


def retime(rows, k, day):
    """RA47 - after `k` (a place's key) is moved within `rows` (the day in
    its new order): the time that fits where it now stands, or None when
    its own time already fits. Returns (time, tight): it starts GAP after
    the row above it ends (rounded up to 15 minutes); first in the day,
    it ends GAP before the row below starts. tight = it still runs into
    the row below."""
    keys = [key(r) for r in rows]
    if k not in keys:
        return None
    i = keys.index(k)
    r = rows[i]
    if not getattr(r, 'is_place', False):
        return None
    from .planner import kind_minutes
    length = kind_minutes(r)
    # Everything above must be over (a check-in placed after a late flight
    # counts as late as the flight); everything below not yet begun.
    ups = [span(x, day) for x in rows[:i]]
    downs = [span(x, day) for x in rows[i + 1:]]
    ups = [s for s in ups if s]
    downs = [s for s in downs if s]
    above = (0, max(s[1] for s in ups)) if ups else None
    below = (min(s[0] for s in downs), 0) if downs else None
    now = _m(r.time)
    if now is not None and (above is None or now >= above[1]) and \
            (below is None or now + length <= below[0]):
        return None
    if above is not None:
        m = int(-(-(above[1] + GAP) // 15) * 15)
    elif below is not None:
        m = max(6 * 60, (below[0] - GAP - length) // 15 * 15)
    else:
        return None
    return _t(m), bool(below is not None and m + length > below[0])


# ---------------------------------------------------------------- RA50
# Demetri, 7 Dec 2026: "Why when I increase the Monastiraki visit length,
# it doesn't adjust the O Thanasis start time later?" - agreed: a longer
# visit (or a new time) makes room after it on that day.
def make_room(p):
    """RA50 - after `p` (a thing to do on a day, with a time) got longer or
    moved: the things to do later that day that it now runs into move
    later - 15 minutes after the one before ends, to the quarter hour - one
    after another until one no longer runs into the one before. Bookings
    never move; one that a moved visit now runs into makes it tight.
    [{'pk', 'name', 'time', 'was', 'tight'}] of what moved."""
    if not (p.day and p.time):
        return []
    from .phone import on_day
    from .planner import kind_minutes
    day = p.day
    books = [span(b, day) for b in on_day(list(p.trip.bookings.all()),
                                          day)]
    books = [s for s in books if s]
    start = _m(p.time)
    end = start + kind_minutes(p)
    later = sorted([q for q in p.trip.places.filter(day=day)
                    if q.pk != p.pk and q.time and not q.booking_id and
                    _m(q.time) >= start], key=lambda q: (_m(q.time), q.pk))
    out = []
    for q in later:
        qs, ql = _m(q.time), kind_minutes(q)
        if qs >= end:
            break
        new = min(int(-(-(end + GAP) // 15) * 15), 23 * 60 + 45)
        tight = any((a < new + ql and b > new) if b > a else
                    (new <= a < new + ql) for a, b in books)
        was = q.time.strftime('%H:%M')
        q.time = _t(new)
        q.save(update_fields=['time', 'updated_at'])
        out.append({'pk': q.pk, 'name': q.name, 'time': _t(new).strftime(
            '%H:%M'), 'was': was, 'tight': tight})
        end = new + ql
    return out


def saved_for(trip):
    """{day: [key, ...]} for a trip."""
    from .models import DayOrder
    if trip is None or not getattr(trip, 'pk', None):
        return {}
    return {o.day: [k for k in o.keys.split(',') if k]
            for o in DayOrder.objects.filter(trip=trip)}
