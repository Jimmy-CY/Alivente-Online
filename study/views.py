"""study/views.py - RA81, 19 Dec 2026. Study Planner: the settings.

EVERY LOOKUP GOES THROUGH request.user. A type, course or day off is
fetched with get_object_or_404(..., user=request.user) (or through the
person's own profile), so another person's row is a 404 - for a superuser
too (R16).

RA81 shipped the foundation: the tile, the permission and Settings. The
calendar (RA82) is in views_calendar.py.
"""
import datetime as dt
import functools
import zoneinfo

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .models import (COLOURS, ICONS, KIND_FIXED, KIND_PLAN, KINDS,
                     PLAN_STYLES,
                     ActivityType, Course, DayOff, StudyProfile)

PERM = 'auth.can_access_study_planner'

# The choices on the Settings page, in minutes.
STUDY_TIME_CHOICES = [(m, '%d h' % (m // 60) if m % 60 == 0 else
                       ('%d h %02d' % (m // 60, m % 60) if m >= 60
                        else '%d min' % m))
                      for m in range(30, 12 * 60 + 1, 30)]
BREAK_CHOICES = [0, 5, 10, 15, 20, 30, 45, 60]
EVERY_CHOICES = [30, 45, 60, 90, 120, 180]
SHORTEST_CHOICES = [15, 20, 30, 45, 60, 90]
EARLY_CHOICES = [0, 1, 2, 3, 5, 7]
REMIND_CHOICES = [0, 5, 10, 15, 30, 60]


def study_view(fn):
    """Signed in, with Study Planner access."""
    @functools.wraps(fn)
    @login_required
    def guarded(request, *args, **kwargs):
        if not request.user.has_perm(PERM):
            raise PermissionDenied
        return fn(request, *args, **kwargs)
    return guarded


def _minutes(v, choices, default):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return default
    return n if n in choices else default


def _time(v):
    try:
        h, m = (v or '').split(':')[:2]
        return dt.time(int(h), int(m))
    except (ValueError, TypeError):
        return None


def _colour(v, default=1):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return default
    return n if 1 <= n <= 8 else default


def hm(m):
    """90 -> '1 h 30', 45 -> '45 min', 120 -> '2 h'."""
    h, r = divmod(int(m), 60)
    if not h:
        return '%d min' % r
    return '%d h' % h + (' %02d' % r if r else '')


def with_breaks(work, prof):
    """R33 - the clock time a piece of work takes with its long-task
    breaks: 4 h with 30 min after every hour takes 5 h 30."""
    if not prof.long_break_min or not prof.long_break_every_min:
        return work
    n = max(0, -(-work // prof.long_break_every_min) - 1)
    return work + n * prof.long_break_min


def _settings_url(anchor=''):
    # RA86 - days off have their own page now.
    if anchor == 'sp-days-off':
        return reverse('study:days_off')
    return reverse('study:settings') + (('#' + anchor) if anchor else '')


@study_view
def days_off_page(request):
    prof = StudyProfile.for_user(request.user)
    return render(request, 'study/days_off.html', {
        'days_off': [o for o in prof.days_off.all()
                     if o.last >= dt.date.today()]})


def _take_time_zone(request, prof):
    """R37 - the zone of the device in use, sent by the page's script.
    Kept only when it is a real zone name."""
    tz = (request.POST.get('time_zone') or '').strip()
    if tz and tz != prof.time_zone:
        try:
            zoneinfo.ZoneInfo(tz)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            return
        prof.time_zone = tz
        prof.save(update_fields=['time_zone', 'updated'])


@study_view
def settings_page(request):
    prof = StudyProfile.for_user(request.user)
    types = ActivityType.objects.filter(user=request.user)
    week = prof.week()
    total = sum(d.usable_minutes for d in week)
    return render(request, 'study/settings.html', {
        'prof': prof,
        'week': week,
        'week_total': total,
        'week_total_hm': hm(total),
        'example_4h': hm(with_breaks(240, prof)),
        'types': types,
        'courses': Course.objects.filter(user=request.user),
        'days_off': [o for o in prof.days_off.all()
                     if o.last >= dt.date.today()],
        'study_time_choices': STUDY_TIME_CHOICES,
        'break_choices': BREAK_CHOICES,
        'every_choices': EVERY_CHOICES,
        'shortest_choices': SHORTEST_CHOICES,
        'early_choices': EARLY_CHOICES,
        'remind_choices': REMIND_CHOICES,
        'colours': COLOURS,
        'icons': ICONS,
        'kinds': KINDS,
        'plan_styles': PLAN_STYLES,
    })


@require_POST
@study_view
def save_settings(request):
    """The week (R22, R39), how the planner works (R23, R24, R34) and the
    reminders - one Save for the three panels."""
    prof = StudyProfile.for_user(request.user)
    _take_time_zone(request, prof)
    problems = []
    days = {d.weekday: d for d in prof.week()}
    for wd, day in days.items():
        on = request.POST.get('on_%d' % wd) == '1'
        a = _time(request.POST.get('start_%d' % wd))
        b = _time(request.POST.get('end_%d' % wd))
        cap = request.POST.get('cap_%d' % wd, '')
        if on and (a is None or b is None or b <= a):
            problems.append('%s: the window must end after it starts.'
                            % day.name)
            continue
        day.is_on = on
        if a is not None and b is not None and b > a:
            day.window_start, day.window_end = a, b
        day.study_minutes = (None if cap in ('', 'whole') else
                             _minutes(cap, [m for m, _ in STUDY_TIME_CHOICES],
                                      None))
        day.save()
    prof.break_between_min = _minutes(request.POST.get('break_between'),
                                      BREAK_CHOICES, prof.break_between_min)
    prof.long_break_min = _minutes(request.POST.get('long_break'),
                                   BREAK_CHOICES, prof.long_break_min)
    prof.long_break_every_min = _minutes(request.POST.get('long_every'),
                                         EVERY_CHOICES,
                                         prof.long_break_every_min)
    prof.shortest_session_min = _minutes(request.POST.get('shortest'),
                                         SHORTEST_CHOICES,
                                         prof.shortest_session_min)
    prof.finish_early_days = _minutes(request.POST.get('early'),
                                      EARLY_CHOICES, prof.finish_early_days)
    prof.remind_before_min = _minutes(request.POST.get('remind'),
                                      REMIND_CHOICES, prof.remind_before_min)
    if request.POST.get('plan_style') in ('spread', 'asap'):
        prof.plan_style = request.POST['plan_style']
    prof.sound_on = request.POST.get('sound') == '1'
    prof.sunday_email_on = request.POST.get('sunday_email') == '1'
    prof.save()
    # RA82, 19 Dec 2026 - the Types and Courses tables are saved by the
    # same Save settings (Demetri: "I change Assessment to Fixed, it saves
    # and it still shows Plannable" - the top button had not covered them).
    notes = []
    for t in ActivityType.objects.filter(user=request.user):
        pre = 't%d_' % t.pk
        if request.POST.get(pre + 'present') != '1':
            continue
        old = (t.name, t.kind, t.colour, t.icon, t.has_deadline, t.hidden)
        _type_fields(request, t, pre)
        if (t.name, t.kind, t.colour, t.icon, t.has_deadline,
                t.hidden) != old:
            t.save()
            if t.kind != old[1] and t.in_use():
                notes.append('New %s items will be %s; the ones already '
                             'entered stay as they are.' % (
                                 t.name, 'plannable' if t.is_plannable
                                 else 'fixed'))
    for c in Course.objects.filter(user=request.user):
        pre = 'c%d_' % c.pk
        if request.POST.get(pre + 'present') != '1':
            continue
        name = (request.POST.get(pre + 'name') or '').strip()[:80]
        if name and not Course.objects.filter(
                user=request.user, name__iexact=name).exclude(
                    pk=c.pk).exists():
            c.name = name
        c.colour = _colour(request.POST.get(pre + 'colour'), c.colour)
        c.save()
    for p in problems:
        messages.error(request, p)
    if not problems:
        messages.success(request, ' '.join(['Settings saved.'] + notes))
    return redirect(_settings_url('sp-week'))


# ---------- days off ----------

@require_POST
@study_view
def day_off_add(request):
    """One day, or a range (From and To) such as Christmas."""
    prof = StudyProfile.for_user(request.user)
    try:
        d = dt.date.fromisoformat(request.POST.get('date', ''))
    except ValueError:
        messages.error(request, 'Choose the date the time off starts.')
        return redirect(_settings_url('sp-days-off'))
    try:
        e = dt.date.fromisoformat(request.POST.get('end_date', ''))
    except ValueError:
        e = None
    if e is not None and e < d:
        messages.error(request, 'The last day off must be on or after the '
                       'first.')
        return redirect(_settings_url('sp-days-off'))
    if e == d:
        e = None
    note = (request.POST.get('note') or '').strip()[:80]
    DayOff.objects.update_or_create(profile=prof, date=d,
                                    defaults={'note': note, 'end_date': e})
    messages.success(request, 'Time off added.' if e else 'Day off added.')
    return redirect(_settings_url('sp-days-off'))


@require_POST
@study_view
def day_off_delete(request, pk):
    off = get_object_or_404(DayOff, pk=pk, profile__user=request.user)
    off.delete()
    messages.success(request, 'Day off removed.')
    return redirect(_settings_url('sp-days-off'))


# ---------- types (R6, R7, R19, R40) ----------

def _type_fields(request, t, prefix=''):
    P = request.POST
    name = (P.get(prefix + 'name') or '').strip()[:40]
    if name:
        t.name = name
    kind = P.get(prefix + 'kind')
    if kind in (KIND_FIXED, KIND_PLAN):
        t.kind = kind
    t.colour = _colour(P.get(prefix + 'colour'), t.colour)
    icon = P.get(prefix + 'icon')
    if icon in dict(ICONS):
        t.icon = icon
    t.has_deadline = P.get(prefix + 'has_deadline') == '1'
    t.hidden = P.get(prefix + 'shown') != '1'
    return bool(name) or bool(t.name)


@require_POST
@study_view
def type_add(request):
    StudyProfile.for_user(request.user)
    t = ActivityType(user=request.user, order=100)
    if not (request.POST.get('name') or '').strip():
        messages.error(request, 'Give the new type a name.')
        return redirect(_settings_url('sp-types'))
    _type_fields(request, t)
    t.hidden = False
    t.save()
    messages.success(request, '%s added (%s).' % (
        t.name, 'plannable' if t.is_plannable else 'fixed'))
    return redirect(_settings_url('sp-types'))


@require_POST
@study_view
def type_delete(request, pk):
    t = get_object_or_404(ActivityType, pk=pk, user=request.user)
    # RA82, 19 Dec 2026 - Demetri: "the user should be able to delete or
    # modify the Starting Types as well". Any type can go while nothing
    # uses it; one in use is hidden instead, and the last type stays.
    if t.in_use():
        messages.error(request, '%s is in use, so it cannot be deleted. '
                       'Hide it instead (untick Shown).' % t.name)
    elif ActivityType.objects.filter(user=request.user).count() <= 1:
        messages.error(request, 'Keep at least one type.')
    else:
        t.delete()
        messages.success(request, '%s deleted.' % t.name)
    return redirect(_settings_url('sp-types'))


# ---------- courses ----------

@require_POST
@study_view
def course_add(request):
    name = (request.POST.get('name') or '').strip()[:80]
    if not name:
        messages.error(request, 'Give the course a name.')
    elif Course.objects.filter(user=request.user, name__iexact=name).exists():
        messages.error(request, 'You already have a course called %s.' % name)
    else:
        Course.objects.create(user=request.user, name=name,
                              colour=_colour(request.POST.get('colour')))
        messages.success(request, 'Course added.')
    return redirect(_settings_url('sp-courses'))


@require_POST
@study_view
def course_delete(request, pk):
    c = get_object_or_404(Course, pk=pk, user=request.user)
    c.delete()
    messages.success(request, 'Course deleted. Its items keep their place '
                     'on the calendar, without a course.')
    return redirect(_settings_url('sp-courses'))
