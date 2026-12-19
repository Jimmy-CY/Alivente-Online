"""study/views_check.py - RA85, 19 Dec 2026.

    check   Yesterday's check (R26, R38): every planned session from an
            earlier day not yet ticked - Done, Done in less time, or Not
            done (its time goes back to be planned again).
    move    Drag and drop on the week (R27): a planned session or a fixed
            item moved to a new day and time, with warnings first.

Every lookup goes through request.user (R16).
"""
import datetime as dt
import json

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import calendar as C
from . import planner as P
from . import planning as PL
from . import motivation as MOT
from .models import TASK_DONE, Activity, Session, StudyProfile, days_off
from .views import hm, study_view
from .views_tasks import _finish, _prof_tz


# ------------------------------------------------------ yesterday's check
def overdue_sessions(user, tz):
    """Accepted sessions from before today still marked planned."""
    today0 = dt.datetime.combine(dt.datetime.now(tz).date(),
                                 dt.time(0)).replace(tzinfo=tz)
    return (Session.objects.filter(task__user=user, status='planned',
                                   proposal__isnull=True, start__lt=today0)
            .exclude(task__status=TASK_DONE)
            .select_related('task', 'task__type').order_by('start'))


def check_due(request, tz):
    """True once a day while there are sessions to ask about: the first
    calendar page of the day goes to the check (R26)."""
    today = dt.datetime.now(tz).date().isoformat()
    if request.session.get('sp_check_day') == today:
        return False
    if not overdue_sessions(request.user, tz).exists():
        return False
    request.session['sp_check_day'] = today
    return True


@study_view
def check(request):
    prof, tz = _prof_tz(request)
    rows = list(overdue_sessions(request.user, tz))
    if request.method == 'POST':
        now = dt.datetime.now(tz)
        replan, done_n, short_n, missed_n = set(), 0, 0, 0
        got_all, last_t, best = 0, None, None
        for s in rows:
            how = request.POST.get('s%d' % s.pk)
            t = s.task
            # Several sessions of one task in one go: read it fresh each
            # time, or each would overwrite the others' minutes.
            t.refresh_from_db()
            if t.status == TASK_DONE:
                continue
            if how == 'done':
                s.status, s.minutes_logged = 'done', s.minutes
                got = s.minutes
                done_n += 1
            elif how == 'short':
                try:
                    got = int(request.POST.get('m%d' % s.pk))
                except (TypeError, ValueError):
                    got = 0
                if not 0 < got < s.minutes:
                    messages.error(request, '%s: give the minutes it took, '
                                   'less than %d.' % (t.title, s.minutes))
                    continue
                s.status, s.minutes_logged = 'short', got
                t.minutes_needed = max(t.minutes_done + got,
                                       t.minutes_needed - (s.minutes - got))
                short_n += 1
            elif how == 'missed':
                s.status = 'missed'
                s.save()
                replan.add(t.pk)
                missed_n += 1
                continue
            else:
                continue
            s.save()
            t.minutes_done += got
            t.save()
            got_all, last_t = got_all + got, t
            if t.minutes_done >= t.minutes_needed:
                _finish(t, now)
                # RA87 - the biggest finish is the one celebrated.
                if best is None or (t.type.builtin_code in MOT.BIG_CODES
                                    and best.type.builtin_code not in
                                    MOT.BIG_CODES):
                    best = t
        bits = []
        if done_n + short_n:
            bits.append('%d ticked' % (done_n + short_n))
        if missed_n:
            bits.append('%d to plan again' % missed_n)
        if best is not None:
            MOT.cheer(request, prof, tz, best, got_all, True)
        elif last_t is not None:
            MOT.cheer(request, prof, tz, last_t, got_all, False,
                      sub='%d session%s ticked.' % (
                          done_n + short_n,
                          '' if done_n + short_n == 1 else 's'))
        if missed_n:
            messages.success(request, 'Thanks - %s.' % ', '.join(bits))
        if replan:
            prop = PL.make_proposal(request.user, sorted(replan))
            if prop is not None:
                return MOT.reply(request, reverse('study:plan'))
        return MOT.reply(request, reverse('study:today'))
    for s in rows:
        s.local = s.start.astimezone(tz)
        s.clock_end = s.local + dt.timedelta(minutes=P.wall(s.minutes, prof))
    return render(request, 'study/check.html', {'rows': rows})


# ------------------------------------------------------------- drag & drop
def _warnings(user, prof, tz, start, end, kind, me=None, task=None,
              activity=None):
    """Plain words for what a move would do (R27)."""
    out = []
    pad = dt.timedelta(minutes=prof.break_between_min)
    d = start.date()
    for o in C.occurrences(user, d, d, tz):
        if activity is not None and o.activity.pk == activity.pk:
            continue
        if o.start - pad < end and o.end + pad > start:
            out.append('overlaps %s (%s–%s)' % (
                o.title, o.start.strftime('%H:%M'), o.end.strftime('%H:%M')))
    for x in PL.accepted_sessions(user, d, d, tz):
        if me is not None and x.pk == me.pk:
            continue
        xs = x.start.astimezone(tz)
        xe = xs + dt.timedelta(minutes=P.wall(x.minutes, prof))
        if xs - pad < end and xe + pad > start:
            out.append('pushes out %s at %s (it will be planned again)' % (
                x.task.title, xs.strftime('%H:%M')))
    if kind == 'session':
        w = {a.weekday: a for a in prof.week()}.get(d.weekday())
        if d in days_off(prof, d, d):
            out.append('%s is a day off' % d.strftime('%a %d %b'))
        elif not w or not w.is_on:
            out.append('no study is planned on %ss' % d.strftime('%A'))
        elif start.time() < w.window_start or end.time() > w.window_end \
                or end.date() > d:
            out.append('it is outside the study window (%s–%s)' % (
                w.window_start.strftime('%H:%M'),
                w.window_end.strftime('%H:%M')))
        if task is not None and d > task.complete_by:
            out.append('it is after the due date (%s)'
                       % task.complete_by.strftime('%a %d %b'))
    if start < dt.datetime.now(tz):
        out.append('it is in the past')
    return out


@require_POST
@study_view
def move(request):
    """JSON. Step 1 (commit absent): what would happen. Step 2 (commit=1,
    and scope for a repeating item): do it."""
    prof, tz = _prof_tz(request)
    try:
        body = json.loads(request.body.decode() or '{}')
        when = dt.datetime.strptime(body['start'], '%Y-%m-%dT%H:%M'
                                    ).replace(tzinfo=tz)
    except (ValueError, KeyError, TypeError):
        return JsonResponse({'error': 'bad request'}, status=400)
    kind = body.get('kind')
    commit = bool(body.get('commit'))
    if kind == 'session':
        s = get_object_or_404(Session, pk=body.get('id'),
                              task__user=request.user,
                              proposal__isnull=True, status='planned')
        end = when + dt.timedelta(minutes=P.wall(s.minutes, prof))
        warn = _warnings(request.user, prof, tz, when, end, 'session',
                         me=s, task=s.task)
        if not commit:
            return JsonResponse({'warnings': warn, 'repeats': False,
                                 'title': s.task.title,
                                 'when': when.strftime('%a %d %b, %H:%M')})
        s.start = when.astimezone(dt.timezone.utc)
        s.pinned = True
        s.save()
        return _after_move(request, '%s moved to %s.' % (
            s.task.title, when.strftime('%a %d %b, %H:%M')), keep=s.pk)
    if kind == 'fixed':
        a = get_object_or_404(Activity, pk=body.get('id'), user=request.user)
        orig = None
        if body.get('o'):
            try:
                orig = dt.datetime.strptime(body['o'], '%Y%m%dT%H%M%SZ'
                                            ).replace(tzinfo=dt.timezone.utc)
            except ValueError:
                orig = None
        length = a.duration_min
        if orig is not None:
            day0 = orig.astimezone(tz).date()
            for o in C.occurrences_of(a, day0 - dt.timedelta(days=31),
                                      day0 + dt.timedelta(days=31), tz):
                if o.original == orig:
                    length = o.minutes
        end = when + dt.timedelta(minutes=length)
        warn = _warnings(request.user, prof, tz, when, end, 'fixed',
                         activity=a)
        repeats = a.repeat != 'none' and orig is not None
        if not commit:
            return JsonResponse({'warnings': warn, 'repeats': repeats,
                                 'title': a.title,
                                 'when': when.strftime('%a %d %b, %H:%M')})
        scope = body.get('scope') or 'one'
        new_start = when.astimezone(dt.timezone.utc)
        if repeats and scope == 'following':
            C.edit_following(a, orig, tz, {'start': new_start})
        elif repeats:
            e = a.exceptions.filter(original_start=orig).first()
            changes = {'start': new_start}
            if e is not None and e.changed:
                changes.update({f: getattr(e, f) for f in C.OWN})
            C.edit_one(a, orig, tz, changes)
        else:
            a.start = new_start
            a.save()
        return _after_move(request, '%s moved to %s.' % (
            a.title, when.strftime('%a %d %b, %H:%M')))
    return JsonResponse({'error': 'bad request'}, status=400)


def _after_move(request, text, keep=None):
    """After a move: anything now on top of planned study is planned
    again, with Accept or Discard (R27 'pushed-out sessions'). The session
    just moved (keep) stays where it was put, warned or not."""
    hits = [x for x in PL.clashing_sessions(request.user) if x.pk != keep]
    hits += [x for x in pushed_sessions(request.user)
             if x not in hits and x.pk != keep]
    if hits:
        prop = PL.make_proposal(request.user,
                                sorted({x.task_id for x in hits}), drop=hits)
        if prop is not None:
            messages.warning(request, text + ' %d planned session%s pushed '
                             'out: here is a new plan for %s.' % (
                                 len(hits), '' if len(hits) == 1 else 's',
                                 'it' if len(hits) == 1 else 'them'))
            return JsonResponse({'ok': True, 'go': reverse('study:plan')})
    messages.success(request, text)
    return JsonResponse({'ok': True})


def pushed_sessions(user):
    """Planned sessions (not placed by hand) overlapping a session that was
    placed by hand - the hand-placed one wins."""
    prof = StudyProfile.for_user(user)
    tz = C.zone(prof.time_zone)
    now = dt.datetime.now(tz)
    sess = list(Session.objects.filter(task__user=user, status='planned',
                                       proposal__isnull=True,
                                       start__gte=now)
                .select_related('task'))
    pinned = [x for x in sess if x.pinned]
    out = []
    pad = dt.timedelta(minutes=prof.break_between_min)
    for x in sess:
        if x.pinned:
            continue
        xs = x.start
        xe = xs + dt.timedelta(minutes=P.wall(x.minutes, prof))
        for p in pinned:
            ps = p.start
            pe = ps + dt.timedelta(minutes=P.wall(p.minutes, prof))
            if ps - pad < xe and pe + pad > xs:
                out.append(x)
                break
    return out
