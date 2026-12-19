"""study/views_tasks.py - RA83, 19 Dec 2026. Plannable tasks and
Plan my week.

    task_ready   after adding a task: "Plan it now or later?" (R30)
    task         edit a task; its sessions and progress
    tasks        every open task, and the ones done
    plan         the open proposal: Accept or Discard (R31, R32)

Every lookup goes through request.user (R16).
"""
import datetime as dt

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone as dj_tz
from django.views.decorators.http import require_POST

from . import calendar as C
from . import planner as P
from . import planning as PL
from .models import (KIND_PLAN, TASK_DONE, Proposal, Session, StudyProfile,
                     Task, days_off)
from .views import hm, study_view
from .views_calendar import _form_ctx, _values_from_post, parse_task


def _prof_tz(request):
    prof = StudyProfile.for_user(request.user)
    tz = C.zone(prof.time_zone)
    dj_tz.activate(tz)
    return prof, tz


def _progress(task):
    done = task.minutes_done
    placed = PL.placed_minutes(task)
    left = PL.left_to_place(task)
    return {'done': hm(done) if done else '0 h', 'need': hm(task.minutes_needed),
            'placed': hm(placed) if placed else '',
            'left': hm(left) if left else '',
            'pct': min(100, int(100 * done / task.minutes_needed))
            if task.minutes_needed else 0,
            'left_min': left}


@study_view
def task_ready(request, pk):
    prof, tz = _prof_tz(request)
    task = get_object_or_404(Task, pk=pk, user=request.user)
    return render(request, 'study/task_ready.html', {
        'task': task, 'clock': hm(P.wall(task.minutes_needed, prof)),
        'need': hm(task.minutes_needed),
        'target': task.complete_by - dt.timedelta(
            days=prof.finish_early_days),
        'early': prof.finish_early_days,
        'unplanned': len(PL.unplanned(request.user)),
    })


@study_view
def task(request, pk):
    prof, tz = _prof_tz(request)
    t = get_object_or_404(Task, pk=pk, user=request.user)
    back = request.GET.get('back') or request.POST.get('back') or 'tasks'
    if request.method == 'POST':
        f, errors = parse_task(request, base_type=t.type)
        if f.get('type') is not None and f['type'].kind != KIND_PLAN:
            errors.append('%s is fixed; a task stays plannable.'
                          % f['type'].name)
        if not errors:
            before = t.minutes_needed
            for k, v in f.items():
                setattr(t, k, v)
            t.save()
            msg = '%s saved.' % t.title
            if t.minutes_needed > before and PL.left_to_place(t):
                msg += ' It needs more time now: use Plan my week to fit it in.'
            messages.success(request, msg)
            return redirect(reverse('study:task', args=[t.pk]) +
                            '?back=' + back)
        for e in errors:
            messages.error(request, e)
        vals = _values_from_post(request)
    else:
        vals = {'type': str(t.type_id), 'title': t.title,
                'course': str(t.course_id or ''),
                'need': str(t.minutes_needed),
                'due': t.complete_by.isoformat(),
                'important': t.important, 'description': t.description,
                'plan_style': t.plan_style,
                'date': '', 'time': '', 'duration': '60',
                'repeat': 'none', 'repeat_days': [], 'every': '2',
                'ends': 'never', 'until': '', 'count': '', 'location': '',
                'link': '', 'notes': ''}
    sessions = list(t.sessions.filter(proposal__isnull=True)
                    .order_by('start'))
    for s in sessions:
        s.local = s.start.astimezone(tz)
        s.clock_end = s.local + dt.timedelta(minutes=P.wall(s.minutes, prof))
        s.clock = hm(P.wall(s.minutes, prof))
        s.has_breaks = P.wall(s.minutes, prof) != s.minutes
    ctx = _form_ctx(request, prof, tz, vals=vals, is_new=False, item=t,
                    edit_kind=KIND_PLAN, back=back,
                    action=reverse('study:task', args=[t.pk]),
                    delete_action=reverse('study:task_delete', args=[t.pk]))
    ctx.update({'task_sessions': sessions, 'progress': _progress(t),
                'task_obj': t,
                'session_lengths': [(m, hm(m)) for m in SESSION_LENGTHS],
                'has_planned': any(x.status == 'planned' for x in sessions)})
    return render(request, 'study/item_form.html', ctx)


@require_POST
@study_view
def task_delete(request, pk):
    t = get_object_or_404(Task, pk=pk, user=request.user)
    title = t.title
    t.delete()
    messages.success(request, '%s and its planned sessions deleted.' % title)
    return redirect('study:tasks')


@study_view
def tasks(request):
    prof, tz = _prof_tz(request)
    rows = []
    for t in Task.objects.filter(user=request.user).select_related(
            'type', 'course').order_by('complete_by', '-important', 'pk'):
        if t.status == TASK_DONE:
            continue
        p = _progress(t)
        rows.append({'t': t, 'p': p})
    done = Task.objects.filter(user=request.user, status=TASK_DONE
                               ).order_by('-done_at')[:20]
    today = dt.datetime.now(tz).date()
    return render(request, 'study/tasks.html', {
        'rows': rows, 'done': done, 'today': today,
        'unplanned': sum(1 for r in rows if r['p']['left_min'] > 0),
    })


# ---------------------------------------------------------- Plan my week
@require_POST
@study_view
def plan_make(request):
    ids = [int(x) for x in request.POST.getlist('task') if x.isdigit()]
    prop = PL.make_proposal(request.user, ids or None)
    if prop is None:
        messages.success(request, 'Everything is already planned.')
        return redirect('study:tasks')
    return redirect('study:plan')


@study_view
def plan(request):
    prof, tz = _prof_tz(request)
    prop = Proposal.objects.filter(user=request.user, status='open'
                                   ).order_by('-created').first()
    if prop is None:
        return render(request, 'study/plan.html', {
            'prop': None, 'unplanned': PL.unplanned(request.user)})
    flags = {}
    warnings = []
    replacing = []
    for w in prop.warnings:
        if w.get('kind') == 'flags':
            flags = w.get('flags', {})
        elif w.get('kind') == 'replace':
            replacing = list(Session.objects.filter(
                pk__in=w.get('sessions', []), task__user=request.user,
                proposal__isnull=True).select_related('task'))
            for x in replacing:
                x.local = x.start.astimezone(tz)
            warnings.append(w)
        else:
            warnings.append(w)
    days = {}
    counts = {}
    sess = list(prop.sessions.select_related('task', 'task__type')
                .order_by('start'))
    for s in sess:
        counts.setdefault(s.task_id, []).append(s.pk)
    for s in sess:
        s.local = s.start.astimezone(tz)
        s.clock_end = s.local + dt.timedelta(minutes=P.wall(s.minutes, prof))
        mine = counts[s.task_id]
        s.n, s.m = mine.index(s.pk) + 1, len(mine)
        s.flags = flags.get(str(s.pk), [])
        days.setdefault(s.local.date(), []).append(s)
    tasks_in = {s.task for s in sess}
    return render(request, 'study/plan.html', {
        'prop': prop, 'days': sorted(days.items()),
        'warnings': warnings, 'replacing': replacing,
        'short': [w for w in warnings
                                        if w.get('kind') == 'short'],
        'task_count': len(tasks_in), 'session_count': len(sess),
        'hours': hm(sum(s.minutes for s in sess)),
    })


@require_POST
@study_view
def plan_accept(request):
    prop = get_object_or_404(Proposal, pk=request.POST.get('proposal'),
                             user=request.user, status='open')
    n = PL.accept(prop)
    messages.success(request, 'Planned: %d task%s are on your calendar.'
                     % (n, '' if n == 1 else 's'))
    return redirect('study:week')


@require_POST
@study_view
def plan_discard(request):
    prop = get_object_or_404(Proposal, pk=request.POST.get('proposal'),
                             user=request.user, status='open')
    PL.discard(prop)
    messages.success(request, 'Plan discarded; nothing was changed.')
    return redirect('study:tasks')


# ---------------------------------------------- a task's own plan (RA84)
# Demetri, 19 Dec: "If I click on the task, it should show me the planned
# days and times ... Then I should be able to change this task's plan.
# Either completely or a few of the planned sessions."
SESSION_LENGTHS = list(range(15, 8 * 60 + 1, 15))


def _own_session(request, pk):
    return get_object_or_404(Session, pk=pk, task__user=request.user,
                             proposal__isnull=True)


def _clashes(user, prof, tz, s):
    """Plain-words warnings for a session placed by hand."""
    out = []
    st = s.start.astimezone(tz)
    end = st + dt.timedelta(minutes=P.wall(s.minutes, prof))
    d = st.date()
    for o in C.occurrences(user, d, d, tz):
        if o.start < end and o.end > st:
            out.append('it overlaps %s (%s–%s)' % (
                o.title, o.start.strftime('%H:%M'), o.end.strftime('%H:%M')))
    for x in PL.accepted_sessions(user, d, d, tz).exclude(pk=s.pk):
        xs = x.start.astimezone(tz)
        xe = xs + dt.timedelta(minutes=P.wall(x.minutes, prof))
        if xs < end and xe > st:
            out.append('it overlaps %s at %s' % (x.task.title,
                                                  xs.strftime('%H:%M')))
    w = {a.weekday: a for a in prof.week()}.get(d.weekday())
    if d in days_off(prof, d, d):
        out.append('%s is a day off' % d.strftime('%a %d %b'))
    elif not w or not w.is_on:
        out.append('no study is planned on %ss' % d.strftime('%A'))
    elif st.time() < w.window_start or end.time() > w.window_end or \
            end.date() > d:
        out.append('it is outside the study window (%s–%s)' % (
            w.window_start.strftime('%H:%M'), w.window_end.strftime('%H:%M')))
    if d > s.task.complete_by:
        out.append('it is after the due date')
    return out


@require_POST
@study_view
def session_change(request, pk):
    prof, tz = _prof_tz(request)
    s = _own_session(request, pk)
    try:
        d = dt.date.fromisoformat(request.POST.get('date', ''))
        hh, mm = request.POST.get('time', '').split(':')[:2]
        start = C.aware(d, dt.time(int(hh), int(mm)), tz)
        minutes = int(request.POST.get('minutes'))
        if minutes not in SESSION_LENGTHS:
            raise ValueError
    except (ValueError, TypeError):
        messages.error(request, 'Give the date, the start time and the '
                       'length of the session.')
        return redirect(reverse('study:task', args=[s.task_id]) +
                        '#sp-sessions')
    s.start = start.astimezone(dt.timezone.utc)
    s.minutes = minutes
    s.pinned = True                 # the planner now works around it
    s.save()
    probs = _clashes(request.user, prof, tz, s)
    if probs:
        messages.warning(request, 'Session moved, but %s.' % '; '.join(probs))
    else:
        messages.success(request, 'Session moved to %s.' %
                         start.strftime('%a %d %b, %H:%M'))
    if PL.left_to_place(s.task):
        messages.info(request, 'The task now has %s not planned: use Plan '
                      'what is left.' % hm(PL.left_to_place(s.task)))
    return redirect(reverse('study:task', args=[s.task_id]) + '#sp-sessions')


@require_POST
@study_view
def session_remove(request, pk):
    s = _own_session(request, pk)
    t = s.task
    s.delete()
    if not t.sessions.filter(proposal__isnull=True,
                             status='planned').exists() and \
            t.status != TASK_DONE:
        t.status = 'unplanned'
        t.save(update_fields=['status'])
    messages.success(request, 'Session removed; its time is not planned '
                     'now (%s to plan).' % hm(PL.left_to_place(t)))
    return redirect(reverse('study:task', args=[t.pk]) + '#sp-sessions')


@require_POST
@study_view
def task_replan(request, pk):
    """Re-plan this task completely: its sessions still to do are taken
    off (done ones stay), and a new plan is shown to Accept or Discard."""
    t = get_object_or_404(Task, pk=pk, user=request.user)
    gone = t.sessions.filter(proposal__isnull=True, status='planned')
    n = gone.count()
    gone.delete()
    t.status = 'unplanned'
    t.save(update_fields=['status'])
    prop = PL.make_proposal(request.user, [t.pk])
    if prop is None:
        messages.success(request, 'Nothing left to plan for %s.' % t.title)
        return redirect('study:task', t.pk)
    messages.info(request, '%d planned session%s of %s taken off; here is '
                  'a new plan. Discard leaves the task not planned.'
                  % (n, '' if n == 1 else 's', t.title))
    return redirect('study:plan')


# ------------------------------------------------- ticking (RA84 basics)
# Spec, "Ticking, re-planning and drag-and-drop" (19 Dec): each session is
# ticked on its own; Done in less time frees the spare time; Finished whole
# task takes the remaining sessions off; Untick undoes a tick. The next-
# morning check and celebrations come later.
def _finish(task, now):
    task.status = TASK_DONE
    task.done_at = now
    task.save()
    task.sessions.filter(proposal__isnull=True, status='planned').delete()


@require_POST
@study_view
def session_tick(request, pk):
    prof, tz = _prof_tz(request)
    s = _own_session(request, pk)
    t = s.task
    how = request.POST.get('how') or 'done'
    now = dt.datetime.now(tz)
    back = request.POST.get('next') or (
        reverse('study:task', args=[t.pk]) + '#sp-sessions')
    if not back.startswith('/study/'):
        back = reverse('study:task', args=[t.pk])
    if how == 'untick':
        if s.status in ('done', 'short'):
            got = s.minutes_logged or 0
            t.minutes_done = max(0, t.minutes_done - got)
            if s.status == 'short':
                t.minutes_needed += max(0, s.minutes - got)
            s.status, s.minutes_logged = 'planned', None
            s.save()
            if t.status == TASK_DONE:
                t.status, t.done_at = 'planned', None
            t.save()
            messages.success(request, 'Unticked.')
        return redirect(back)
    if s.status != 'planned':
        return redirect(back)
    if how == 'short':
        try:
            got = int(request.POST.get('minutes'))
        except (TypeError, ValueError):
            got = 0
        if not 0 < got < s.minutes:
            messages.error(request, 'Give the minutes it took, less than '
                           'the %d planned.' % s.minutes)
            return redirect(back)
        s.status, s.minutes_logged = 'short', got
        t.minutes_needed = max(t.minutes_done + got,
                               t.minutes_needed - (s.minutes - got))
    else:
        s.status, s.minutes_logged = 'done', s.minutes
        got = s.minutes
    s.save()
    t.minutes_done += got
    t.save()
    if how == 'finish' or t.minutes_done >= t.minutes_needed:
        if how == 'finish':
            t.minutes_needed = t.minutes_done
        _finish(t, now)
        messages.success(request, 'Task complete! %s is done - %s of work. '
                         'Well done.' % (t.title, hm(t.minutes_done)))
    else:
        messages.success(request, 'Nice - %s done. %s of %s now done.' % (
            hm(got), hm(t.minutes_done), hm(t.minutes_needed)))
    return redirect(back)
