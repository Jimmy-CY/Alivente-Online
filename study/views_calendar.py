"""study/views_calendar.py - RA82, 19 Dec 2026. The calendar and the
fixed items on it: Today, Day, Week, Month, and Add / Edit / Delete.

Every lookup goes through request.user (R16). Times are shown in the
person's own zone (StudyProfile.time_zone, R37).
"""
import calendar as pycal
import datetime as dt

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone as dj_tz
from django.utils.http import urlencode
from django.views.decorators.http import require_POST

from . import calendar as C
from . import motivation as MOT
from .models import (KIND_FIXED, KIND_PLAN, PLAN_STYLES, REPEATS, Activity,
                     ActivityType, Course, StudyProfile, Task, days_off)
from .planning import unplanned
from .views import hm, study_view

DURATIONS = list(range(15, 8 * 60 + 1, 15)) + [9 * 60, 10 * 60, 12 * 60]
# RA83 - time a task needs: quarter hours to 4 h, half hours to 12 h, then
# whole hours to 40 h.
NEEDS = (list(range(15, 4 * 60 + 1, 15)) + list(range(270, 12 * 60 + 1, 30))
         + list(range(13 * 60, 40 * 60 + 1, 60)))
HOUR_PX = 48                       # the week and day grids
DAY_START, DAY_END = 8, 20         # hours always shown on the grids
SHORT_DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']


# ---------------------------------------------------------------- helpers
def _ctx(request):
    prof = StudyProfile.for_user(request.user)
    tz = C.zone(prof.time_zone)
    # Templates show times in the person's zone, not the server's (R37).
    dj_tz.activate(tz)
    today = dt.datetime.now(tz).date()
    course = request.GET.get('course') or ''
    if course and not Course.objects.filter(user=request.user,
                                            pk=course).exists():
        course = ''
    return prof, tz, today, course


def _date(v, default):
    try:
        return dt.date.fromisoformat(v)
    except (TypeError, ValueError):
        return default


def _link(name, **q):
    q = {k: v for k, v in q.items() if v not in (None, '')}
    return reverse(name) + (('?' + urlencode(q)) if q else '')


def _nav(request, view, day, course, prev, nxt, title):
    return {
        'view': view, 'day': day, 'course': course, 'title': title,
        'prev_url': _link('study:' + view, d=prev.isoformat(), course=course),
        'next_url': _link('study:' + view, d=nxt.isoformat(), course=course),
        'today_url': _link('study:' + view, course=course),
        'views': [(v, label, _link('study:' + v, d=day.isoformat(),
                                   course=course))
                  for v, label in (('month', 'Month'), ('week', 'Week'),
                                   ('day', 'Day'))],
        'courses': Course.objects.filter(user=request.user),
        'add_url': _link('study:add', d=day.isoformat()),
        'unplanned_count': len(unplanned(request.user)),
        'overdue_count': _overdue_count(request),
        # RA83 - Back from a day or a week goes to the month it is in;
        # only the month goes back to Personal (Demetri, 19 Dec).
        'back_url': (reverse('personal_page') if view == 'month' else
                     _link('study:month', d=day.isoformat(), course=course)),
        'back_label': 'Back to Personal' if view == 'month'
        else 'Back to the month',
    }


def _overdue_count(request):
    from .views_check import overdue_sessions
    prof = StudyProfile.for_user(request.user)
    return overdue_sessions(request.user, C.zone(prof.time_zone)).count()


def _coming_up(request, tz, today, course, n=6):
    occs = C.items(request.user, today, today + dt.timedelta(days=90),
                         tz, course or None)
    now = dt.datetime.now(tz)
    out = []
    for o in occs:
        if o.is_deadline and o.end > now:
            days = (o.start.date() - today).days
            out.append({'occ': o, 'days': days})
        if len(out) >= n:
            break
    return out


def _windows(prof):
    return {d.weekday: d for d in prof.week()}


def _grid_day(occs, d, win, first_hour, last_hour):
    """Blocks for one day column: top and height in px, lane placing."""
    blocks = []
    for o, lane, nl in C.lanes(occs):
        s = o.start
        start_min = (s.hour - first_hour) * 60 + s.minute
        if s.date() < d:
            start_min = 0
        mins = max(15, o.minutes)
        top = max(0, start_min) * HOUR_PX / 60
        bottom = min((last_hour - first_hour) * 60,
                     start_min + mins) * HOUR_PX / 60
        blocks.append({'occ': o, 'top': int(top),
                       'height': max(18, int(bottom - top) - 2),
                       'left': 100.0 * lane / nl, 'width': 100.0 / nl})
    band = None
    if win and win.is_on:
        a = (win.window_start.hour - first_hour) * 60 + win.window_start.minute
        b = (win.window_end.hour - first_hour) * 60 + win.window_end.minute
        a, b = max(0, a), min((last_hour - first_hour) * 60, b)
        if b > a:
            band = {'top': int(a * HOUR_PX / 60),
                    'height': int((b - a) * HOUR_PX / 60)}
    return blocks, band


def _hour_range(occs, wins):
    first, last = DAY_START, DAY_END
    for o in occs:
        if o.all_day:
            continue
        first = min(first, o.start.hour)
        e = o.end
        last = max(last, e.hour + (1 if e.minute else 0)
                   if e.date() == o.start.date() else 24)
    for w in wins:
        if w and w.is_on:
            first = min(first, w.window_start.hour)
            last = max(last, w.window_end.hour +
                       (1 if w.window_end.minute else 0))
    return first, min(24, last)


# ------------------------------------------------------------------ views
@study_view
def home(request):
    """The computer opens on the month (the phone app, RA85, on Today)."""
    return redirect('study:month')


def _check_first(request, tz):
    from .views_check import check_due
    return check_due(request, tz)


@study_view
def today(request):
    prof, tz, today_, course = _ctx(request)
    if _check_first(request, tz):
        return redirect('study:check')
    return _day_page(request, prof, tz, today_, today_, course, is_today=True)


@study_view
def day(request):
    prof, tz, today_, course = _ctx(request)
    d = _date(request.GET.get('d'), today_)
    return _day_page(request, prof, tz, today_, d, course,
                     is_today=(d == today_))


def _day_page(request, prof, tz, today_, d, course, is_today):
    occs = C.items(request.user, d, d, tz, course or None)
    off = days_off(prof, d, d)
    win = None if d in off else _windows(prof).get(d.weekday())
    first, last = _hour_range(occs, [win])
    blocks, band = _grid_day(occs, d, win, first, last)
    ctx = _nav(request, 'day', d, course, d - dt.timedelta(days=1),
               d + dt.timedelta(days=1), d.strftime('%A ') + str(d.day) +
               d.strftime(' %B %Y'))
    ctx.update({
        'is_today': is_today, 'today': today_, 'occs': occs,
        'day_off': d in off, 'day_off_note': off.get(d, ''),
        'hours': list(range(first, last)), 'first_hour': first,
        'grid_h': (last - first) * HOUR_PX, 'hour_px': HOUR_PX,
        'col': {'date': d, 'blocks': blocks, 'band': band,
                'is_today': d == today_, 'win': win},
        'coming_up': _coming_up(request, tz, today_, course),
        'greeting_name': request.user.first_name or request.user.username,
        'win_cap': hm(win.study_minutes) if win and win.study_minutes
        else '',
    })
    if is_today:
        # RA87 - the morning line, streak, weekly ring and badges (Q44).
        n = MOT.streak(request.user, prof, tz, today_)
        ctx.update({
            'streak': n, 'best_streak': max(n, prof.best_streak),
            'morning_line': MOT.morning_line(request.user, prof, tz, today_,
                                             n),
            'ring': MOT.week_ring(request.user, tz, today_),
            'badges': MOT.badges(request.user),
        })
    return render(request, 'study/day.html', ctx)


@study_view
def week(request):
    prof, tz, today_, course = _ctx(request)
    d = _date(request.GET.get('d'), today_)
    monday = d - dt.timedelta(days=d.weekday())
    sunday = monday + dt.timedelta(days=6)
    occs = C.items(request.user, monday, sunday, tz, course or None)
    days = C.by_day(occs, monday, sunday)
    wins = _windows(prof)
    off = days_off(prof, monday, sunday)
    first, last = _hour_range(occs, [wins.get(i) for i in range(7)])
    cols = []
    for i in range(7):
        dd = monday + dt.timedelta(days=i)
        blocks, band = _grid_day(days[dd], dd,
                                 None if dd in off else wins.get(i),
                                 first, last)
        cols.append({'date': dd, 'short': SHORT_DAYS[i], 'blocks': blocks,
                     'off': dd in off, 'off_note': off.get(dd, ''),
                     'band': band, 'is_today': dd == today_,
                     'deadlines': [o for o in days[dd] if o.is_deadline]})
    if monday.month == sunday.month:
        title = '%d – %d %s' % (monday.day, sunday.day,
                                sunday.strftime('%B %Y'))
    else:
        title = '%d %s – %d %s' % (monday.day, monday.strftime('%b'),
                                   sunday.day, sunday.strftime('%b %Y'))
    ctx = _nav(request, 'week', d, course, d - dt.timedelta(days=7),
               d + dt.timedelta(days=7), title)
    ctx.update({
        'cols': cols, 'hours': list(range(first, last)), 'first_hour': first,
        'grid_h': (last - first) * HOUR_PX, 'hour_px': HOUR_PX,
        'today': today_, 'count': len(occs),
        'busy': hm(sum(o.minutes for o in occs if not o.all_day)),
    })
    return render(request, 'study/week.html', ctx)


@study_view
def month(request):
    prof, tz, today_, course = _ctx(request)
    if _check_first(request, tz):
        return redirect('study:check')
    d = _date(request.GET.get('d'), today_)
    first = d.replace(day=1)
    last = d.replace(day=pycal.monthrange(d.year, d.month)[1])
    g0 = first - dt.timedelta(days=first.weekday())
    g1 = last + dt.timedelta(days=6 - last.weekday())
    occs = C.items(request.user, g0, g1, tz, course or None)
    days = C.by_day(occs, g0, g1)
    off = days_off(prof, g0, g1)
    weeks, cur = [], []
    x = g0
    while x <= g1:
        items = days[x]
        cur.append({'date': x, 'in_month': x.month == d.month,
                    'is_today': x == today_, 'is_sel': x == d,
                    'count': len(items),
                    'off': x in off, 'off_note': off.get(x, ''),
                    'deadlines': [o for o in items if o.is_deadline],
                    'items': [o for o in items if not o.is_deadline][:3],
                    'more': max(0, len([o for o in items
                                        if not o.is_deadline]) - 3),
                    # RA83 - Demetri: a day clicked opens that day's view.
                    'url': _link('study:day', d=x.isoformat(),
                                 course=course)})
        if len(cur) == 7:
            weeks.append(cur)
            cur = []
        x += dt.timedelta(days=1)
    pm = (first - dt.timedelta(days=1)).replace(day=1)
    nm = last + dt.timedelta(days=1)
    ctx = _nav(request, 'month', d, course, pm, nm, d.strftime('%B %Y'))
    sel = days.get(d, [])
    # Below 768px the grid gives way to the next two weeks as a list.
    upcoming = C.by_day(C.items(request.user, today_,
                                      today_ + dt.timedelta(days=13), tz,
                                      course or None),
                        today_, today_ + dt.timedelta(days=13))
    ctx.update({
        'weeks': weeks, 'short_days': SHORT_DAYS, 'sel': d, 'sel_items': sel,
        'sel_busy': hm(sum(o.minutes for o in sel if not o.is_deadline)),
        'today': today_,
        'upcoming': [(k, v) for k, v in upcoming.items() if v],
        'coming_up': _coming_up(request, tz, today_, course, n=3),
        'add_url': _link('study:add', d=d.isoformat()),
    })
    return render(request, 'study/month.html', ctx)


# ------------------------------------------------------- add / edit / delete
def _form_types(user):
    StudyProfile.for_user(user)
    return list(ActivityType.objects.filter(user=user, hidden=False))


def _parse(request, tz, base_type=None):
    """The posted form, checked. Returns (fields, errors)."""
    P = request.POST
    errors = []
    f = {}
    try:
        t = ActivityType.objects.get(pk=P.get('type'), user=request.user)
    except (ActivityType.DoesNotExist, ValueError):
        t = base_type
    if t is None:
        errors.append('Choose what it is.')
    elif t.kind != KIND_FIXED and base_type is not None and \
            base_type.kind == KIND_FIXED and base_type.pk != t.pk:
        errors.append('%s is plannable; a fixed item stays fixed.' % t.name)
    f['type'] = t
    f['title'] = (P.get('title') or '').strip()[:120] or (t.name if t else '')
    d = _date(P.get('date'), None)
    try:
        hh, mm = (P.get('time') or '').split(':')[:2]
        tm = dt.time(int(hh), int(mm))
    except (ValueError, TypeError):
        tm = None
    if d is None or tm is None:
        errors.append('Give the date and the time.')
    else:
        f['start'] = C.aware(d, tm, tz).astimezone(dt.timezone.utc)
    try:
        f['duration_min'] = int(P.get('duration'))
        if f['duration_min'] not in DURATIONS:
            raise ValueError
    except (TypeError, ValueError):
        f['duration_min'] = 60
    cid = P.get('course') or ''
    f['course'] = Course.objects.filter(user=request.user,
                                        pk=cid).first() if cid else None
    f['location'] = (P.get('location') or '').strip()[:120]
    link = (P.get('link') or '').strip()[:400]
    if link and not link.lower().startswith(('http://', 'https://')):
        link = 'https://' + link
    f['link'] = link
    f['notes'] = (P.get('notes') or '').strip()[:4000]
    rep = P.get('repeat') or 'none'
    if rep not in dict(REPEATS):
        rep = 'none'
    f['repeat'] = rep
    days = sorted({int(x) for x in P.getlist('repeat_days')
                   if x.isdigit() and int(x) <= 6})
    if rep in ('weekly', 'weeks') and not days and d:
        days = [d.weekday()]
    f['repeat_days'] = ','.join(str(x) for x in days) \
        if rep in ('weekly', 'weeks') else ''
    try:
        f['repeat_interval'] = max(1, min(12, int(P.get('every') or 1)))
    except ValueError:
        f['repeat_interval'] = 1
    if rep in ('weekly', 'daily'):
        f['repeat_interval'] = 1 if rep == 'weekly' else \
            f['repeat_interval']
    if rep == 'weeks' and f['repeat_interval'] < 2:
        f['repeat_interval'] = 2
    ends = P.get('ends') or 'never'
    f['repeat_until'] = None
    f['repeat_count'] = None
    if rep != 'none' and ends == 'on':
        f['repeat_until'] = _date(P.get('until'), None)
        if f['repeat_until'] is None:
            errors.append('Give the date the repeats end on.')
        elif d and f['repeat_until'] < d:
            errors.append('The repeats must end after they start.')
    elif rep != 'none' and ends == 'after':
        try:
            f['repeat_count'] = max(1, min(500, int(P.get('count'))))
        except (TypeError, ValueError):
            errors.append('Give how many times it happens.')
    return f, errors


def parse_task(request, base_type=None):
    """RA83 - the posted form for a plannable task: (fields, errors)."""
    P = request.POST
    errors, f = [], {}
    try:
        t = ActivityType.objects.get(pk=P.get('type'), user=request.user)
    except (ActivityType.DoesNotExist, ValueError):
        t = base_type
    if t is None:
        errors.append('Choose what it is.')
    f['type'] = t
    f['title'] = (P.get('title') or '').strip()[:120] or (t.name if t else '')
    try:
        f['minutes_needed'] = int(P.get('need'))
        if f['minutes_needed'] not in NEEDS:
            raise ValueError
    except (TypeError, ValueError):
        errors.append('Say how much time it needs.')
    f['complete_by'] = _date(P.get('due'), None)
    if f['complete_by'] is None:
        errors.append('Give the date it must be done by.')
    cid = P.get('course') or ''
    f['course'] = Course.objects.filter(user=request.user,
                                        pk=cid).first() if cid else None
    f['important'] = P.get('important') == '1'
    f['plan_style'] = P.get('plan_style') if P.get('plan_style') in (
        'spread', 'asap') else ''
    f['description'] = (P.get('description') or '').strip()[:4000]
    return f, errors


def need_note(prof, minutes=240):
    from .planner import wall
    return ('With your breaks, %s of work takes %s on the clock.'
            % (hm(minutes), hm(wall(minutes, prof))))


def _form_ctx(request, prof, tz, **kw):
    types = _form_types(request.user)
    ctx = {
        'needs': [(m, hm(m)) for m in NEEDS],
        'plan_styles': [('', 'My usual way (%s)' % dict(PLAN_STYLES)[
            prof.plan_style].lower())] + list(PLAN_STYLES),
        'need_note': need_note(prof),
        'edit_kind': '',
        'types': types,
        'courses': Course.objects.filter(user=request.user),
        'durations': [(m, hm(m)) for m in DURATIONS],
        'repeats': REPEATS,
        'short_days': list(enumerate(SHORT_DAYS)),
        'every_choices': list(range(2, 9)),
        'tz_name': prof.time_zone,
    }
    ctx.update(kw)
    return ctx


def _values_from_post(request):
    P = request.POST
    return {'type': P.get('type'), 'title': P.get('title', ''),
            'need': P.get('need', '120'), 'due': P.get('due', ''),
            'important': P.get('important') == '1',
            'plan_style': P.get('plan_style', ''),
            'description': P.get('description', ''),
            'date': P.get('date', ''), 'time': P.get('time', ''),
            'duration': P.get('duration', '60'),
            'course': P.get('course', ''), 'location': P.get('location', ''),
            'link': P.get('link', ''), 'notes': P.get('notes', ''),
            'repeat': P.get('repeat', 'none'),
            'repeat_days': P.getlist('repeat_days'),
            'every': P.get('every', '2'), 'ends': P.get('ends', 'never'),
            'until': P.get('until', ''), 'count': P.get('count', '')}


@study_view
def add(request):
    prof, tz, today_, course = _ctx(request)
    if request.method == 'POST':
        t = ActivityType.objects.filter(user=request.user,
                                        pk=request.POST.get('type') or 0
                                        ).first()
        if t is not None and t.kind == KIND_PLAN:
            f, errors = parse_task(request)
            if not errors:
                task = Task.objects.create(user=request.user, **f)
                messages.success(request, '%s added.' % task.title)
                return redirect('study:task_ready', task.pk)
            for e in errors:
                messages.error(request, e)
            vals = _values_from_post(request)
            return render(request, 'study/item_form.html', _form_ctx(
                request, prof, tz, vals=vals, is_new=True,
                back=request.POST.get('back') or 'month',
                action=reverse('study:add')))
        f, errors = _parse(request, tz)
        if not errors:
            a = Activity(user=request.user, **f)
            a.save()
            messages.success(request, '%s added.' % a.title)
            local = a.start.astimezone(tz).date()
            return _after_fixed_change(request, _link(
                'study:' + (request.POST.get('back') or 'month'),
                d=local.isoformat()))
        for e in errors:
            messages.error(request, e)
        vals = _values_from_post(request)
    else:
        d = _date(request.GET.get('d'), today_)
        t = request.GET.get('t') or '09:00'
        types = _form_types(request.user)
        first_fixed = next((x for x in types if x.kind == KIND_FIXED), None)
        want = request.GET.get('type')
        vals = {'type': str(want or (first_fixed.pk if first_fixed else '')),
                'title': '', 'date': d.isoformat(), 'time': t,
                'duration': '60', 'course': course, 'location': '',
                'link': '', 'notes': '', 'repeat': 'none',
                'repeat_days': [str(d.weekday())], 'every': '2',
                'ends': 'never', 'until': '', 'count': '',
                'need': '120', 'due': (d + dt.timedelta(days=7)).isoformat(),
                'important': False, 'description': '', 'plan_style': ''}
    return render(request, 'study/item_form.html', _form_ctx(
        request, prof, tz, vals=vals, is_new=True,
        back=request.GET.get('back') or request.POST.get('back') or 'month',
        action=reverse('study:add')))


def _after_fixed_change(request, default):
    """RA84 - after a fixed item is added, moved or changed: if it now
    overlaps planned study (or the break around it), say so and show a
    new plan for those sessions."""
    from . import planning as PL
    hits = PL.clashing_sessions(request.user)
    if not hits:
        return redirect(default)
    prop = PL.make_proposal(request.user,
                            sorted({x.task_id for x in hits}), drop=hits)
    messages.warning(request, '%d planned session%s now clash%s with your '
                     'calendar. Here is a new plan for %s: Accept moves '
                     'them, Discard leaves them as they are.' % (
                         len(hits), '' if len(hits) == 1 else 's',
                         'es' if len(hits) == 1 else '',
                         'it' if len(hits) == 1 else 'them'))
    if prop is None:
        return redirect(default)
    return redirect('study:plan')


def _occ_key(a, request, tz):
    """The occurrence the person opened (?o=...), as its UTC original."""
    k = request.GET.get('o') or request.POST.get('o') or ''
    if not k:
        return None
    try:
        when = dt.datetime.strptime(k, '%Y%m%dT%H%M%SZ').replace(
            tzinfo=dt.timezone.utc)
    except ValueError:
        return None
    # Only a real occurrence of this series (it may have been moved).
    day = when.astimezone(tz).date()
    for o in C.occurrences_of(a, day - dt.timedelta(days=31),
                              day + dt.timedelta(days=31), tz):
        if o.original == when:
            return when
    return None


@study_view
def edit(request, pk):
    prof, tz, today_, course = _ctx(request)
    a = get_object_or_404(Activity, pk=pk, user=request.user)
    original = _occ_key(a, request, tz)
    repeats = a.repeat != 'none'
    if request.method == 'POST':
        f, errors = _parse(request, tz, base_type=a.type)
        scope = request.POST.get('scope') or 'all'
        if not errors:
            if repeats and original and scope == 'one':
                C.edit_one(a, original, tz, f)
            elif repeats and original and scope == 'following':
                C.edit_following(a, original, tz, f)
            else:
                if repeats and original and scope == 'all':
                    # The whole series keeps its own first date; only the
                    # time of day and the rest change.
                    first = a.start.astimezone(tz).date()
                    f['start'] = C.aware(
                        first, f['start'].astimezone(tz).time(),
                        tz).astimezone(dt.timezone.utc)
                for k, v in f.items():
                    setattr(a, k, v)
                a.save()
            messages.success(request, '%s saved.' % f['title'])
            local = f['start'].astimezone(tz).date()
            return _after_fixed_change(request, _link(
                'study:' + (request.POST.get('back') or 'month'),
                d=local.isoformat()))
        for e in errors:
            messages.error(request, e)
        vals = _values_from_post(request)
    else:
        when = (original or a.start).astimezone(tz)
        src = a
        dur = a.duration_min
        if original:
            day0 = original.astimezone(tz).date()
            for o in C.occurrences_of(a, day0 - dt.timedelta(days=31),
                                      day0 + dt.timedelta(days=31), tz):
                if o.original == original:
                    when = o.start
                    dur = o.minutes
                    if o.changed:
                        src = o.exc      # this week's own details (RA83)
        days = [x for x in a.repeat_days.split(',') if x != '']
        vals = {'type': str(src.type_id or a.type_id), 'title': src.title,
                'date': when.date().isoformat(),
                'time': when.strftime('%H:%M'),
                'duration': str(dur),
                'course': str(src.course_id or ''), 'location': src.location,
                'link': src.link, 'notes': src.notes, 'repeat': a.repeat,
                'repeat_days': days or [str(when.weekday())],
                'every': str(a.repeat_interval if a.repeat == 'weeks'
                             else 2),
                'ends': ('on' if a.repeat_until else
                         'after' if a.repeat_count else 'never'),
                'until': a.repeat_until.isoformat() if a.repeat_until
                else '', 'count': str(a.repeat_count or '')}
    return render(request, 'study/item_form.html', _form_ctx(
        request, prof, tz, vals=vals, is_new=False, item=a,
        edit_kind=KIND_FIXED,
        delete_action=reverse('study:delete', args=[a.pk]),
        is_repeating=repeats,
        occ_label=(original.astimezone(tz).strftime('%a ') +
                   str(original.astimezone(tz).day) +
                   original.astimezone(tz).strftime(' %b %Y')
                   if original else ''),
        occ=(original.strftime('%Y%m%dT%H%M%SZ')
                              if original else ''),
        back=request.GET.get('back') or request.POST.get('back') or 'month',
        action=reverse('study:edit', args=[a.pk])))


@require_POST
@study_view
def delete(request, pk):
    prof, tz, today_, course = _ctx(request)
    a = get_object_or_404(Activity, pk=pk, user=request.user)
    original = _occ_key(a, request, tz)
    scope = request.POST.get('scope') or 'all'
    title = a.title
    day = (original or a.start).astimezone(tz).date()
    if a.repeat != 'none' and original and scope == 'one':
        C.delete_one(a, original)
        messages.success(request, 'That %s was removed; the others stay.'
                         % title)
    elif a.repeat != 'none' and original and scope == 'following':
        C.delete_following(a, original, tz)
        messages.success(request, '%s removed from %s on.'
                         % (title, day.strftime('%d %b').lstrip('0')))
    else:
        a.delete()
        messages.success(request, '%s deleted.' % title)
    return redirect(_link('study:' + (request.POST.get('back') or 'month'),
                          d=day.isoformat()))
