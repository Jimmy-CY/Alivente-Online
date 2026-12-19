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
    exc: object = None            # RA83: this occurrence's own changes

    def _own(self, f):
        if self.exc is not None and self.exc.changed:
            return getattr(self.exc, f)
        return getattr(self.activity, f)

    @property
    def type(self):
        return self._own('type')

    @property
    def title(self):
        return self._own('title')

    @property
    def changed(self):
        return self.exc is not None and self.exc.changed

    @property
    def is_deadline(self):
        return self.type.has_deadline

    @property
    def repeats(self):
        return self.activity.repeat != 'none'

    @property
    def minutes(self):
        return int((self.end - self.start).total_seconds() // 60)

    @property
    def key(self):
        return self.original.strftime('%Y%m%dT%H%M%SZ')

    # RA83 - what the templates read, the same for every kind of item.
    kind = 'fixed'
    all_day = False
    label = ''

    @property
    def location(self):
        return self._own('location')

    @property
    def course(self):
        return self._own('course')

    @property
    def link(self):
        return self._own('link')

    @property
    def notes(self):
        return self._own('notes')

    @property
    def pk(self):
        return self.activity.pk


@dataclass
class SessionOcc:
    """RA83 - an accepted planned session of a task, on the calendar."""
    session: object
    start: dt.datetime
    end: dt.datetime
    label: str = ''
    kind = 'session'
    all_day = False
    is_deadline = False
    repeats = False
    location = ''
    link = ''
    key = ''

    @property
    def task(self):
        return self.session.task

    @property
    def type(self):
        return self.session.task.type

    @property
    def title(self):
        return self.session.task.title

    @property
    def course(self):
        return self.session.task.course

    @property
    def minutes(self):
        return int((self.end - self.start).total_seconds() // 60)

    @property
    def pk(self):
        return self.session.task.pk

    @property
    def done(self):
        return self.session.status in ('done', 'short')


@dataclass
class DueOcc:
    """RA83 - a task's complete-by date, as a deadline on that day."""
    task: object
    start: dt.datetime
    end: dt.datetime
    kind = 'due'
    all_day = True
    is_deadline = True
    repeats = False
    location = ''
    link = ''
    key = ''
    label = 'Due'

    @property
    def type(self):
        return self.task.type

    @property
    def title(self):
        return '%s due' % self.task.title

    @property
    def course(self):
        return self.task.course

    @property
    def minutes(self):
        return 0

    @property
    def pk(self):
        return self.task.pk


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
        length = dur
        if e is not None:
            if e.cancelled:
                continue
            if e.new_start:
                local = e.new_start.astimezone(tz)
                moved = True
            if e.changed and e.duration_min:
                length = dt.timedelta(minutes=e.duration_min)
        if local.date() > last_day or (local + length).date() < first_day:
            continue
        out.append(Occ(a, local, local + length, key, moved, e))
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


def items(user, first_day, last_day, tz, course=None, prof=None):
    """RA83 - everything on the calendar in a range: fixed items, the
    accepted sessions of tasks, and the tasks' due dates."""
    from . import planner as P
    from .models import StudyProfile, Task
    from .planning import accepted_sessions
    prof = prof or StudyProfile.for_user(user)
    out = occurrences(user, first_day, last_day, tz, course)
    sess = accepted_sessions(user, first_day, last_day, tz)
    if course:
        sess = sess.filter(task__course_id=course)
    counts = {}
    for s in sess:
        counts.setdefault(s.task_id, None)
    totals = {}
    for tid in counts:
        totals[tid] = list(Task.objects.get(pk=tid).sessions
                           .filter(proposal__isnull=True)
                           .exclude(status='missed').order_by('start')
                           .values_list('pk', flat=True))
    for s in sess:
        st = s.start.astimezone(tz)
        order = totals.get(s.task_id, [])
        n = order.index(s.pk) + 1 if s.pk in order else 0
        out.append(SessionOcc(
            s, st, st + dt.timedelta(minutes=P.wall(s.minutes, prof)),
            'Session %d of %d' % (n, len(order)) if n else 'Session'))
    tasks = Task.objects.filter(user=user, complete_by__gte=first_day,
                                complete_by__lte=last_day
                                ).exclude(status='done').select_related(
                                    'type', 'course')
    if course:
        tasks = tasks.filter(course_id=course)
    for t in tasks:
        at = aware(t.complete_by, dt.time(23, 59), tz)
        out.append(DueOcc(t, at, at))
    out.sort(key=lambda o: (o.start.date(), 0 if o.all_day else 1,
                            o.start, o.title))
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
    gets (lane, lanes_in_its_cluster). All-day items are not placed."""
    occs = [o for o in occs if not o.all_day]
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


OWN = ('type', 'title', 'course', 'location', 'link', 'notes',
       'duration_min')


@transaction.atomic
def edit_one(a, original, tz, changes):
    """Just this one: the occurrence keeps its own copy of the fields and
    its own time, and stays in the series (RA83)."""
    e, _ = ActivityException.objects.get_or_create(
        activity=a, original_start=original)
    for f in OWN:
        setattr(e, f, changes.get(f, getattr(a, f)))
    new = changes.get('start')
    e.new_start = new if new and new != original else None
    e.cancelled = False
    e.changed = True
    e.save()
    return e


def _shift_days(act, original, tz):
    """RA86 - a weekly series moved to another weekday moves its repeat
    days with it (Demetri, 19 Dec: a Saturday lecture dragged to Monday,
    "This and all following" - it kept repeating on Saturdays, so nothing
    seemed to happen). Only when the new day is not already one of them."""
    if act.repeat not in ('weekly', 'weeks'):
        return
    was = original.astimezone(tz).weekday()
    now = act.start.astimezone(tz).weekday()
    days = _days(act)
    if was == now or now in days:
        return
    shift = now - was
    act.repeat_days = ','.join(str(x) for x in
                               sorted({(d + shift) % 7 for d in days}))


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
        _shift_days(a, original, tz)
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
    _shift_days(new, original, tz)
    new.save()
    # Exceptions from here on belong to the new series.
    a.exceptions.filter(original_start__gte=original).update(activity=new)
    # This occurrence now IS the new series' first: its own changes go.
    new.exceptions.filter(original_start=original).delete()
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
