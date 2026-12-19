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
from .models import (KIND_PLAN, TASK_DONE, Proposal, StudyProfile, Task)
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
                'date': '', 'time': '', 'duration': '60',
                'repeat': 'none', 'repeat_days': [], 'every': '2',
                'ends': 'never', 'until': '', 'count': '', 'location': '',
                'link': '', 'notes': ''}
    sessions = list(t.sessions.filter(proposal__isnull=True)
                    .order_by('start'))
    for s in sessions:
        s.local = s.start.astimezone(tz)
        s.clock_end = s.local + dt.timedelta(minutes=P.wall(s.minutes, prof))
    ctx = _form_ctx(request, prof, tz, vals=vals, is_new=False, item=t,
                    edit_kind=KIND_PLAN, back=back,
                    action=reverse('study:task', args=[t.pk]),
                    delete_action=reverse('study:task_delete', args=[t.pk]))
    ctx.update({'task_sessions': sessions, 'progress': _progress(t),
                'task_obj': t})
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
    for w in prop.warnings:
        if w.get('kind') == 'flags':
            flags = w.get('flags', {})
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
        'warnings': warnings, 'short': [w for w in warnings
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
