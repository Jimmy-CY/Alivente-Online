# -*- coding: utf-8 -*-
"""wellness/views_calm.py - WL-7, 31 Oct 2026. The Calm tab.

Breathe, Sit and Guided run entirely on the phone (wellness.js); these
views only draw the pages and keep how long a session lasted when it ends.
See calm.py for what is said and why.
"""
import datetime as dt

from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import calm as C
from . import voice as VO
from .models import Habit
from .views import _profile, wellness_view

# A session finished without a connection is sent when Calm next opens;
# one older than this is let go.
LATE_DAYS = 7


def _ticks(user):
    """The habit Calm ticks, if any (the first one)."""
    return Habit.objects.filter(user=user, auto_from='calm',
                                archived_at__isnull=True).first()


def _tick_words(h):
    if not h:
        return ''
    if h.kind == h.KIND_DURATION and h.target:
        return 'Ticks your habit %s after %d minute%s in a day.' % (
            h.name, h.target, '' if h.target == 1 else 's')
    return 'Ticks your habit %s.' % h.name


@wellness_view
def home(request):
    day = timezone.localdate()
    s = C.summary(C.sessions_for(request.user), day)
    h = _ticks(request.user)
    return render(request, 'wellness/calm.html', {
        'tab': 'calm', 'date': day, 'week': s, 'tick_habit': h,
        'tick_words': _tick_words(h),
    })


def _patterns():
    return [{'key': k, 'name': n, 'for': w, 'words': C.pattern_words(st),
             'steps': [[ph, sec] for ph, sec in st]}
            for k, n, w, st in C.PATTERNS]


@wellness_view
def breathe(request):
    pats = _patterns()
    return render(request, 'wellness/calm_breathe.html', {
        'tab': 'calm', 'patterns': pats, 'minutes': C.BREATHE_MINUTES,
        'calm_data': {'kind': 'breathe', 'patterns': pats},
    })


@wellness_view
def sit(request):
    return render(request, 'wellness/calm_sit.html', {
        'tab': 'calm', 'minutes': C.SIT_MINUTES, 'bells': C.SIT_BELLS,
        'calm_data': {'kind': 'sit'},
    })


@wellness_view
def guided(request):
    # RA37 - the recorded voices on offer, and this person's choice.
    mine = VO.chosen(_profile(request.user).prefs)
    offer = [dict(v, sample=VO.sample(v['slug']), on=(v['slug'] == mine)) for v in VO.voices()]
    return render(request, 'wellness/calm_guided.html', {
        'tab': 'calm', 'practices': C.GUIDED,
        'recorded': mine != VO.PHONE,
        'offer': offer, 'phone_on': mine == VO.PHONE,
        'mine_name': next((v['name'] for v in offer if v['on']), ''),
        'more': VO.MORE,
    })


@wellness_view
@require_POST
def voice_set(request):
    """RA37 - keep this person's voice for Guided: a recorded voice's
    short name, or 'phone'. Kept in their Wellness profile, so it follows
    them from phone to computer."""
    want = (request.POST.get('voice') or '').strip()
    slugs = [v['slug'] for v in VO.voices()]
    if want != VO.PHONE and want not in slugs:
        return HttpResponseBadRequest('no such voice')
    prof = _profile(request.user)
    prefs = dict(prof.prefs or {})
    prefs['calm_voice'] = want
    prof.prefs = prefs
    prof.save(update_fields=['prefs', 'updated_at'])
    return JsonResponse({'ok': True, 'voice': want})


@wellness_view
def practice(request, key):
    g = C.GUIDED_BY_KEY.get(key)
    if not g:
        raise Http404('no such practice')
    mine = VO.chosen(_profile(request.user).prefs)          # RA37
    # RA37 - Demetri: "The user must have the ability to choose a voice, but
    # also to set that voice as default." Every voice's clips go with the
    # page, so another can be tried for this session; the default is theirs.
    offer = VO.voices()
    return render(request, 'wellness/calm_practice.html', {
        'tab': 'calm', 'g': g, 'recorded': mine != VO.PHONE and VO.recorded(g, mine),
        'offer': offer, 'mine': mine, 'phone': VO.PHONE,
        'calm_data': {'kind': 'guided', 'key': g['key'], 'name': g['name'],
                      'seconds': g['minutes'] * 60,
                      'lines': [[at, words] for at, words in g['lines']],
                      # RA36 - the recorded voice, line by line (None: the
                      # phone reads that line).
                      'clips': VO.clips_for(g, mine),
                      'voices': {v['slug']: VO.clips_for(g, v['slug']) for v in offer}},
    })


@wellness_view
@require_POST
def done(request):
    """Keep one finished session. Answers JSON: the week's minutes, and the
    habit ticked, if one was."""
    day = timezone.localdate()
    on = day
    if request.POST.get('date'):
        try:
            on = dt.date.fromisoformat(request.POST['date'])
        except ValueError:
            return HttpResponseBadRequest('bad date')
        if on > day or (day - on).days > LATE_DAYS:
            return JsonResponse({'ok': False, 'kept': False})
    s = C.record(request.user, on, request.POST.get('kind'),
                 request.POST.get('practice'), request.POST.get('seconds'))
    week = C.summary(C.sessions_for(request.user), day)
    names = [h.name for h in Habit.objects.filter(
        user=request.user, auto_from='calm', archived_at__isnull=True,
        logs__date=on, logs__done=True)] if s else []
    return JsonResponse({'ok': True, 'kept': bool(s),
                         'minutes_week': week['minutes'],
                         'ticked': ' and '.join(names)})
