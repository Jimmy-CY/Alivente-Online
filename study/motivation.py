"""Study Planner - RA87, 19 Dec 2026. Celebration and motivation (R35, R36,
Q43-Q45): the study streak, the weekly ring, badges, the morning line, and
the celebration shown after a tick.

Streak: days in a row with at least one ticked session. A day only breaks
it when study was planned that day and none was done; days off, weekdays
switched off and days with nothing planned are stepped over (Q44, Q45).
Today counts once something is ticked, and never breaks it.
"""
import datetime as dt

from django.http import JsonResponse
from django.shortcuts import redirect

from .models import Badge, Session, Task, TASK_DONE, days_off

BADGES = [
    # code, name, icon, what it is for
    ('first_task', 'First task', 'fa-flag-checkered',
     'Finished your first task'),
    ('early_bird', 'Early bird', 'fa-feather-alt',
     'Finished a task a day or more early'),
    ('streak_7', '7-day streak', 'fa-fire',
     'Studied 7 days in a row'),
    ('tasks_10', '10 tasks', 'fa-medal',
     'Finished 10 tasks'),
    ('exam_done', 'Exam done', 'fa-graduation-cap',
     'Finished an exam or assessment task'),
]
BADGE = {b[0]: b for b in BADGES}
BIG_CODES = ('exam', 'assessment')
LOOK_BACK = 400


def _day_bounds(d, tz):
    a = dt.datetime.combine(d, dt.time(0)).replace(tzinfo=tz)
    return a, a + dt.timedelta(days=1)


def _sessions(user):
    return Session.objects.filter(task__user=user, proposal__isnull=True)


def streak(user, prof, tz, today):
    """Days in a row up to today (today counted once ticked)."""
    first = today - dt.timedelta(days=LOOK_BACK)
    a, _ = _day_bounds(first, tz)
    _, b = _day_bounds(today, tz)
    done, planned = set(), set()
    for start, status in _sessions(user).filter(
            start__gte=a, start__lt=b).values_list('start', 'status'):
        d = start.astimezone(tz).date()
        planned.add(d)
        if status in ('done', 'short'):
            done.add(d)
    off = set(days_off(prof, first, today))
    off_days = {w.weekday for w in prof.days.all() if not w.is_on}
    n = 1 if today in done else 0
    d = today - dt.timedelta(days=1)
    while d >= first:
        if d in done:
            n += 1
        elif d in off or d.weekday() in off_days or d not in planned:
            pass
        else:
            break
        d -= dt.timedelta(days=1)
    return n


def missed_yesterday(user, tz, today):
    """Study was planned yesterday and none of it was ticked."""
    a, b = _day_bounds(today - dt.timedelta(days=1), tz)
    rows = list(_sessions(user).filter(start__gte=a, start__lt=b)
                .values_list('status', flat=True))
    return bool(rows) and not any(s in ('done', 'short') for s in rows)


def week_ring(user, tz, today):
    """This week, Monday to Sunday: {done, planned, pct, done_hm,
    planned_hm}. Planned counts every session placed this week."""
    mon = today - dt.timedelta(days=today.weekday())
    a, _ = _day_bounds(mon, tz)
    _, b = _day_bounds(mon + dt.timedelta(days=6), tz)
    done = planned = 0
    for minutes, logged, status in _sessions(user).filter(
            start__gte=a, start__lt=b).values_list(
                'minutes', 'minutes_logged', 'status'):
        if status == 'short':
            planned += logged or 0
            done += logged or 0
        else:
            planned += minutes
            if status == 'done':
                done += logged or minutes
    pct = min(100, round(100 * done / planned)) if planned else 0
    return {'done': done, 'planned': planned, 'pct': pct,
            'done_hm': hm(done), 'planned_hm': hm(planned),
            # The ring is an SVG circle of radius 26: its length is 163.4.
            'dash': round(163.4 * pct / 100, 1)}


def hm(m):
    m = int(m or 0)
    h, mm = divmod(m, 60)
    if h and mm:
        return '%d h %02d' % (h, mm)
    return ('%d h' % h) if h else ('%d min' % mm)


def tasks_done(user):
    return Task.objects.filter(user=user, status=TASK_DONE)


def award(user, prof, tz, today, task=None):
    """Give every badge now earned and not held. Returns the new codes."""
    have = set(Badge.objects.filter(user=user).values_list('code', flat=True))
    due = []
    done = tasks_done(user)
    n_done = done.count()
    if n_done >= 1:
        due.append('first_task')
    if n_done >= 10:
        due.append('tasks_10')
    for t in done.select_related('type'):
        if t.done_at and (t.complete_by - t.done_at.astimezone(tz).date()
                          ).days >= 1:
            due.append('early_bird')
        if t.type.builtin_code in BIG_CODES:
            due.append('exam_done')
    if streak(user, prof, tz, today) >= 7:
        due.append('streak_7')
    new = []
    for code in dict.fromkeys(due):
        if code not in have:
            Badge.objects.get_or_create(user=user, code=code)
            new.append(code)
    return new


def badges(user):
    """Every badge with earned (date or None), in the fixed order."""
    got = dict(Badge.objects.filter(user=user).values_list('code', 'earned'))
    return [{'code': c, 'name': n, 'icon': i, 'about': a,
             'earned': got.get(c)} for c, n, i, a in BADGES]


def morning_line(user, prof, tz, today, n_streak):
    """One short line for Today. A missed day is met gently (Q45)."""
    if missed_yesterday(user, tz, today) and n_streak == 0:
        return 'Fresh start today.'
    if n_streak >= 2:
        return '%d days in a row - keep it going.' % n_streak
    a, b = _day_bounds(today, tz)
    left = _sessions(user).filter(start__gte=a, start__lt=b,
                                  status='planned').count()
    if left:
        return '%d session%s planned today - one at a time.' % (
            left, '' if left == 1 else 's')
    if n_streak == 1:
        return 'Studied today - nicely done.'
    return 'A clear day - a good one to get ahead.'


def cheer(request, prof, tz, task, got, finished, sub=None):
    """Store the celebration for the next page (shown once)."""
    today = dt.datetime.now(tz).date()
    new = award(request.user, prof, tz, today, task)
    if finished:
        big = task.type.builtin_code in BIG_CODES
        early = 0
        if task.done_at:
            early = (task.complete_by - task.done_at.astimezone(tz).date()
                     ).days
        if early >= 2:
            when = '%d days early!' % early
        elif early == 1:
            when = 'a day early!'
        elif early == 0:
            when = 'right on time.'
        else:
            when = 'done.'
        c = {'level': 'exam' if big else 'task', 'title': task.title,
             'line': '%s - done, %s' % (task.title, when),
             'sub': '%s of work.' % hm(task.minutes_done)}
    else:
        c = {'level': 'session', 'title': task.title,
             'line': 'Nice - %s done.' % hm(got),
             'sub': '%s of %s on %s.' % (hm(task.minutes_done),
                                        hm(task.minutes_needed), task.title)}
        if sub:
            c['sub'] = sub
    c['badges'] = [{'name': BADGE[b][1], 'icon': BADGE[b][2],
                    'about': BADGE[b][3]} for b in new]
    c['sound'] = bool(prof.sound_on)
    n = streak(request.user, prof, tz, today)
    c['streak'] = n
    if n > prof.best_streak:
        prof.best_streak = n
    prof.streak_days, prof.last_active_date = n, today
    prof.save(update_fields=['streak_days', 'best_streak',
                             'last_active_date'])
    request.session['sp_cheer'] = c
    return c


def reply(request, go):
    """The page's script asked (X-SP-Cheer): answer with where to go and the
    celebration, so it plays here, while the tap still counts for sound.
    Otherwise an ordinary redirect, and the next page shows it."""
    if request.headers.get('X-SP-Cheer') == '1':
        return JsonResponse({'go': go,
                             'cheer': request.session.pop('sp_cheer', None)})
    return redirect(go)
