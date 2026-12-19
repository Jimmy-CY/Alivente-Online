"""study/calendar.py - RA82, 19 Dec 2026. Fixed items on the calendar.

A repeating item is ONE Activity row (R11); its occurrences are worked out
here, in the person's own wall-clock time, so a 09:00 lecture stays at
09:00 across the clock change. Each occurrence is named by its ORIGINAL
start (UTC): that is the key an ActivityException uses to cancel or move
one occurrence ("just this one").

    occurrences(user, first_day, last_day, tz, course=None) -> [Occ]

The editing rules live here too, so the views stay thin:

    edit_one(activity, original_start, **changes)   just this one
    edit_following(activity, original_start, **changes)
    delete_one / delete_following
"""
import datetime as dt
import zoneinfo
from dataclasses import dataclass

from django.db import transaction

from .models import Activity, ActivityException

MAX_STEPS = 3000          # a safety stop for a series with no end


def zone(name):
    try:
        return zoneinfo.ZoneInfo(name or 'Europe/London')
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return zoneinfo.ZoneInfo('Europe/London')


def aware(d, t, tz):
    """A wall-clock date and time in tz, as an aware datetime."""
    return dt.datetime.combine(d, t).replace(tzinfo=tz)


@dataclass
class Occ:
    activity: Activity
    start: dt.datetime            # local, aware
    end: dt.datetime              # local, aware
    original: dt.datetime         # UTC key of this occurrence
    moved: bool = False

    @property
    def type(self):
        return self.activity.type

    @property
    def title(self):
        return self.activity.title

    @property
    def is_deadline(self):
        return self.activity.type.has_deadline

    @property
    def repeats(self):
        return self.activity.repeat != 'none'

    @property
    def minutes(self):
        return int((self.end - self.start).total_seconds() // 60)

    @property
    def key(self):
        return self.original.strftime('%Y%m%dT%H%M%SZ')


def _days(a):
    try:
        return sorted({int(x) for x in a.repeat_days.split(',') if x != ''
                       and 0 <= int(x) <= 6})
    except ValueError:
        return []


def series_dates(a, tz, until_day):
    """Every date the series falls on, from its first to until_day (and
    its own end), in order. Wall-clock dates in tz."""
    first = a.start.astimezone(tz).date()
    end = until_day
    if a.repeat_until and a.repeat_until < end:
        end = a.repeat_until
    left = a.repeat_count if a.repeat_count else None
    rep = a.repeat
    if rep == 'none':
        if first <= end:
            yield first
        return
    n = 0
    if rep == 'daily':
        step = dt.timedelta(days=max(1, a.repeat_interval))
        d = first
        while d <= end and n < MAX_STEPS:
            if left is not None and n >= left:
                return
            yield d
            n += 1
            d += step
        return
    if rep in ('weekly', 'weeks'):
        every = 1 if rep == 'weekly' else max(1, a.repeat_interval)
        days = _days(a) or [first.weekday()]
        monday = first - dt.timedelta(days=first.weekday())
        wk = 0
        while n < MAX_STEPS:
            base = monday + dt.timedelta(weeks=wk)
            if base > end:
                return
            for wd in days:
                d = base + dt.timedelta(days=wd)
                if d < first:
                    continue
                if d > end:
                    return
                if left is not None and n >= left:
                    return
                yield d
                n += 1
            wk += every
        return
    if rep == 'monthly':
        y, m, day = first.year, first.month, first.day
        k = 0
        while n < MAX_STEPS:
            mm = m - 1 + k * max(1, a.repeat_interval)
            yy, mo = y + mm // 12, mm % 12 + 1
            k += 1
            try:
                d = dt.date(yy, mo, day)
            except ValueError:
                continue          # no 31st this month: skipped
            if d > end:
                return
            if left is not None and n >= left:
                return
            yield d
            n += 1
        return


def occurrences_of(a, first_day, last_day, tz, exceptions=None):
    """The occurrences of one Activity that touch first_day..last_day."""
    t0 = a.start.astimezone(tz)
    dur = dt.timedelta(minutes=a.duration_min)
    exc = exceptions if exceptions is not None else {
        e.original_start: e for e in a.exceptions.all()}
    out = []
    # A moved occurrence can land in the range from outside it: look a
    # little either side, then keep what touches the range.
    for d in series_dates(a, tz, last_day + dt.timedelta(days=31)):
        if d < first_day - dt.timedelta(days=31):
            continue
        local = aware(d, t0.time(), tz)
        key = local.astimezone(dt.timezone.utc)
        e = exc.get(key)
        moved = False
        if e is not None:
            if e.cancelled:
                continue
            if e.new_start:
                local = e.new_start.astimezone(tz)
                moved = True
        if local.date() > last_day or (local + dur).date() < first_day:
            continue
        out.append(Occ(a, local, local + dur, key, moved))
    return out


def occurrences(user, first_day, last_day, tz, course=None):
    qs = (Activity.objects.filter(user=user)
          .select_related('type', 'course')
          .prefetch_related('exceptions'))
    if course:
        qs = qs.filter(course_id=course)
    # A series that starts after the range cannot touch it.
    qs = qs.filter(start__lt=aware(last_day + dt.timedelta(days=32),
                                   dt.time(0), tz))
    out = []
    for a in qs:
        if a.repeat == 'none' and not a.exceptions.all():
            local = a.start.astimezone(tz)
            end = local + dt.timedelta(minutes=a.duration_min)
            if local.date() <= last_day and end.date() >= first_day:
                out.append(Occ(a, local, end,
                               a.start.astimezone(dt.timezone.utc)))
            continue
        out.extend(occurrences_of(
            a, first_day, last_day, tz,
            {e.original_start: e for e in a.exceptions.all()}))
    out.sort(key=lambda o: (o.start, o.activity.title))
    return out


def by_day(occs, first_day, last_day):
    """{date: [Occ, ...]} for every day in the range, items in time order.
    An item over midnight shows on the day it starts."""
    days = {}
    d = first_day
    while d <= last_day:
        days[d] = []
        d += dt.timedelta(days=1)
    for o in occs:
        if o.start.date() in days:
            days[o.start.date()].append(o)
    return days


def lanes(occs):
    """Side-by-side columns for items that overlap in a day view: each Occ
    gets (lane, lanes_in_its_cluster)."""
    out = []
    cluster, cl_end, active = [], None, []
    for o in sorted(occs, key=lambda o: (o.start, -o.minutes)):
        if cl_end is not None and o.start >= cl_end:
            n = max(lane for _, lane in cluster) + 1
            out.extend((x, lane, n) for x, lane in cluster)
            cluster, active = [], []
            cl_end = None
        active = [(x, l) for x, l in active if x.end > o.start]
        used = {l for _, l in active}
        lane = 0
        while lane in used:
            lane += 1
        cluster.append((o, lane))
        active.append((o, lane))
        cl_end = o.end if cl_end is None else max(cl_end, o.end)
    if cluster:
        n = max(lane for _, lane in cluster) + 1
        out.extend((x, lane, n) for x, lane in cluster)
    return out


# ---------------------------------------------------------------- editing
FIELDS = ('type', 'title', 'course', 'location', 'link', 'notes', 'start',
          'duration_min', 'repeat', 'repeat_days', 'repeat_interval',
          'repeat_until', 'repeat_count')


def _count_before(a, tz, day):
    """How many occurrences the series has before `day`."""
    return sum(1 for d in series_dates(a, tz, day - dt.timedelta(days=1)))


@transaction.atomic
def edit_one(a, original, tz, changes):
    """Just this one: the occurrence is cancelled in the series and a
    one-off item takes its place with the changes."""
    ActivityException.objects.update_or_create(
        activity=a, original_start=original,
        defaults={'cancelled': True, 'new_start': None})
    one = Activity(user=a.user)
    for f in FIELDS:
        setattr(one, f, getattr(a, f))
    one.start = original
    for k, v in changes.items():
        setattr(one, k, v)
    one.repeat, one.repeat_days = 'none', ''
    one.repeat_until = one.repeat_count = None
    one.save()
    return one


@transaction.atomic
def edit_following(a, original, tz, changes):
    """This and all following: the series stops the day before this
    occurrence, and a new series starts here with the changes. From the
    first occurrence it is simply the whole series."""
    occ_day = original.astimezone(tz).date()
    first_day = a.start.astimezone(tz).date()
    if occ_day <= first_day:
        for k, v in changes.items():
            setattr(a, k, v)
        a.save()
        return a
    done = _count_before(a, tz, occ_day)
    new = Activity(user=a.user)
    for f in FIELDS:
        setattr(new, f, getattr(a, f))
    new.start = original
    if a.repeat_count:
        new.repeat_count = max(1, a.repeat_count - done)
    for k, v in changes.items():
        setattr(new, k, v)
    new.save()
    # Exceptions from here on belong to the new series.
    a.exceptions.filter(original_start__gte=original).update(activity=new)
    a.repeat_until = occ_day - dt.timedelta(days=1)
    if a.repeat_count:
        a.repeat_count = done
    a.save()
    return new


@transaction.atomic
def delete_one(a, original):
    ActivityException.objects.update_or_create(
        activity=a, original_start=original,
        defaults={'cancelled': True, 'new_start': None})


@transaction.atomic
def delete_following(a, original, tz):
    occ_day = original.astimezone(tz).date()
    if occ_day <= a.start.astimezone(tz).date():
        a.delete()
        return
    done = _count_before(a, tz, occ_day)
    a.exceptions.filter(original_start__gte=original).delete()
    a.repeat_until = occ_day - dt.timedelta(days=1)
    if a.repeat_count:
        a.repeat_count = done
    a.save()
