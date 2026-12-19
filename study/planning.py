"""study/planning.py - RA83, 19 Dec 2026. Between the planner and the
database: what is busy, what is left, and the Proposal (R31).

Nothing reaches the calendar until Accept. A Proposal's sessions carry
proposal=<it>; the calendar shows only sessions with proposal empty.
"""
import datetime as dt

from django.db import transaction
from django.db.models import Sum

from . import calendar as C
from . import planner as P
from .models import (TASK_DONE, TASK_PLANNED, TASK_UNPLANNED, Proposal,
                     Session, StudyProfile, Task, days_off)

ACCEPTED = {'proposal__isnull': True}


def placed_minutes(task):
    """Work already on the calendar for a task, done or still to do."""
    return (task.sessions.filter(status__in=('planned',), **ACCEPTED)
            .aggregate(n=Sum('minutes'))['n'] or 0)


def left_to_place(task):
    if task.status == TASK_DONE:
        return 0
    return max(0, task.minutes_needed - task.minutes_done -
               placed_minutes(task))


def open_tasks(user):
    return Task.objects.filter(user=user).exclude(status=TASK_DONE)


def unplanned(user):
    """Open tasks with time still to place - the Plan my week count."""
    return [t for t in open_tasks(user).select_related('type')
            if left_to_place(t) > 0]


def accepted_sessions(user, first, last, tz):
    a = dt.datetime.combine(first, dt.time(0)).replace(tzinfo=tz)
    b = dt.datetime.combine(last + dt.timedelta(days=1),
                            dt.time(0)).replace(tzinfo=tz)
    return (Session.objects.filter(task__user=user, start__gte=a,
                                   start__lt=b, **ACCEPTED)
            .exclude(status='missed')
            .select_related('task', 'task__type', 'task__course'))


def clashing_sessions(user, now=None):
    """RA84 - planned sessions from now on that a fixed item now overlaps,
    the break between activities included (Demetri, 19 Dec: "what would
    happen if I add a fixed task ... and it overlaps with a break or
    actual planned task. I should get a warning and a new plan")."""
    prof = StudyProfile.for_user(user)
    tz = C.zone(prof.time_zone)
    now = (now or dt.datetime.now(tz)).astimezone(tz)
    pad = dt.timedelta(minutes=prof.break_between_min)
    sess = list(Session.objects.filter(
        task__user=user, status='planned', start__gte=now,
        **ACCEPTED).select_related('task'))
    if not sess:
        return []
    last = max(x.start for x in sess).astimezone(tz).date()
    fixed = C.occurrences(user, now.date(), last, tz)
    out = []
    for x in sess:
        st = x.start.astimezone(tz)
        end = st + dt.timedelta(minutes=P.wall(x.minutes, prof))
        hit = next((o for o in fixed
                    if o.start - pad < end and o.end + pad > st), None)
        if hit is not None:
            x.clash = hit
            out.append(x)
    return out


@transaction.atomic
def make_proposal(user, task_ids=None, now=None, drop=None):
    """Discard any open proposal and make a new one for the open tasks
    (or the ones named). Returns the Proposal, or None if nothing to do.

    drop (RA84): sessions to be replaced - planned as if they were gone;
    Accept deletes them, Discard leaves them where they are."""
    prof = StudyProfile.for_user(user)
    tz = C.zone(prof.time_zone)
    now = (now or dt.datetime.now(tz)).astimezone(tz)
    Proposal.objects.filter(user=user, status='open').delete()
    drop = list(drop or [])
    dropped = {}
    for x in Session.objects.filter(pk__in=[d.pk for d in drop],
                                    task__user=user):
        dropped[x.task_id] = dropped.get(x.task_id, 0) + x.minutes
    tasks = open_tasks(user).select_related('type')
    if task_ids:
        tasks = tasks.filter(pk__in=task_ids)
    todo = [(t, left_to_place(t) + dropped.get(t.pk, 0)) for t in tasks]
    todo = [(t, n) for t, n in todo if n > 0]
    if not todo:
        return None
    today = now.date()
    horizon = max(max(t.complete_by for t, _ in todo), today)
    windows = {d.weekday: d for d in prof.week()}
    off = set(days_off(prof, today, horizon))
    busy, used, task_days = [], {}, {}
    for o in C.occurrences(user, today, horizon, tz):
        busy.append((o.start, o.end))
    drop_ids = {d.pk for d in drop}
    for s in accepted_sessions(user, today, horizon, tz):
        if s.pk in drop_ids:
            continue
        st = s.start.astimezone(tz)
        clock = P.wall(s.minutes, prof)
        busy.append((st, st + dt.timedelta(minutes=clock)))
        used[st.date()] = used.get(st.date(), 0) + clock
        task_days.setdefault(s.task_id, set()).add(st.date())
    res = P.plan(prof, windows, off, busy, used, todo, now, tz, task_days)
    notes = [{'task': t.pk, 'kind': k, 'text': txt}
             for t, k, txt in res.warnings]
    if drop:
        notes.insert(0, {'kind': 'replace',
                         'sessions': sorted(drop_ids),
                         'text': ' '.join(
                             '%s on %s clashes with %s.' % (
                                 d.task.title,
                                 d.start.astimezone(tz).strftime(
                                     '%a %d %b at %H:%M'),
                                 getattr(getattr(d, 'clash', None),
                                         'title', 'a fixed item'))
                             for d in drop)})
    prop = Proposal.objects.create(user=user, warnings=notes)
    flags = {}
    for d in res.drafts:
        s = Session.objects.create(task=d.task, proposal=prop,
                                   start=d.start, minutes=d.work)
        f = [k for k in ('late', 'over_cap', 'outside') if getattr(d, k)]
        if f:
            flags[str(s.pk)] = f
    if flags:
        prop.warnings = prop.warnings + [{'kind': 'flags', 'flags': flags}]
        prop.save(update_fields=['warnings'])
    return prop


@transaction.atomic
def accept(prop):
    for w in prop.warnings:
        if w.get('kind') == 'replace':
            Session.objects.filter(pk__in=w.get('sessions', []),
                                   task__user=prop.user,
                                   proposal__isnull=True).delete()
    tasks = {s.task for s in prop.sessions.all()}
    prop.sessions.update(proposal=None)
    for t in tasks:
        if t.status == TASK_UNPLANNED:
            t.status = TASK_PLANNED
            t.save(update_fields=['status'])
    prop.status = 'accepted'
    prop.save(update_fields=['status'])
    return len(tasks)


def discard(prop):
    prop.delete()


def number(session):
    """(n, m): this session's place among its task's sessions."""
    mine = list(session.task.sessions.filter(**ACCEPTED)
                .exclude(status='missed').order_by('start')
                .values_list('pk', flat=True))
    try:
        return mine.index(session.pk) + 1, len(mine)
    except ValueError:
        return None, len(mine)
