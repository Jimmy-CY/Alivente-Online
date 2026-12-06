# -*- coding: utf-8 -*-
"""test_ra46_plan_days.py - round RA46, 6 Dec 2026.

RELEASE RA46 - TRAVEL, PLAN MY DAYS: YOUR DAY, VISIT LENGTHS, MOVE TO A
TIME, PUBLIC HOLIDAYS.

Demetri, 6 Dec 2026: "I need to be able to enter a preferable start time
and a preferable finish/end time ... End time must be when the last
activity ends" - "Can we ask if the user wants start and end times for the
entire trip, or to set them per day" - "I would like to have the ability
to move it to a specific time on that day" - "if I want a quick visit, I
might reduce the time from 120 minutes to 60 minutes. It needs to plan
accordingly" - "Do we take public holidays into account ... let's do the
public holidays as well."

    - Your day: Start from / Finish by, the same every day or per day
      (planner.hours_for, free_of(hours)).
    - Place.visit_minutes (migration travel 0016): yours wins over the
      AI's estimate; set on the place or on Your plan (re-timed at once).
    - Move on Your plan takes an optional time (planner.move, reflow).
    - Public holidays: travel/hols.py (the holidays package, pinned in
      mysite/cron-requirements.txt) and each place's holiday rule from the
      facts (closed / open / short + holiday_hours / unknown).
"""

# --- CONSOLE ENCODING ----------------------------------- 16 Sep 2026 --
# This file prints text it read out of the templates, and some of that
# text is not ASCII - projects/project_task_list.html carries a Greek
# heading behind the language switch, and it will not be the last. On
# Windows, Python writes stdout as cp1252 whenever it is not a UTF-8
# console, and cp1252 cannot encode Greek: the print itself raises
# UnicodeEncodeError and the run dies part-way through. A crash blocks a
# push exactly as hard as a failure and says far less about why.
#
# So keep the encoding the console really has - forcing UTF-8 only moves
# the problem to whoever decodes us - and change the ERROR HANDLER, so a
# character the console cannot draw arrives as a question mark instead of
# ending the run. stderr too, because a traceback is a print as well.
# Guarded, because stdout is not always a stream that can be told.
# See test_console_encoding.py.
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    try:
        _stream.reconfigure(errors='replace')
    except Exception:
        pass
# ------------------------------------------------------------------------

import io
import os
import re
import sys
import datetime as dt
from types import SimpleNamespace as NS

ROOT = os.getcwd()
sys.path.insert(0, ROOT)

SUFFIX = '.bak_ra46'
ME = 'test_ra46_plan_days.py'
PATCHER = 'apply_ra46_plan_days.py'
PS1 = 'Push-PendingChanges.ps1'
J = os.path.join

passed = failed = skipped = 0


def ok(cond, msg, detail=''):
    global passed, failed
    if cond:
        passed += 1
        print('  ok   %s' % msg)
    else:
        failed += 1
        print('  FAIL %s' % msg)
        if detail:
            for line in str(detail).split('\n')[:8]:
                print('         %s' % line)
    return bool(cond)


def skip(msg, why):
    global skipped
    skipped += 1
    print('  --   %s  (%s)' % (msg, why))


def read(p):
    if not os.path.isfile(p):
        return ''
    with open(p, encoding='utf-8-sig', errors='replace') as f:
        return f.read().replace('\r\n', '\n')


def head(t):
    print('')
    print('=' * 74)
    print(t)
    print('=' * 74)



head('1. ON DISK')
REQ = read(J(ROOT, 'mysite/cron-requirements.txt'))
ok(re.search(r'^holidays==0\.80$', REQ, re.M), 'the holidays package is pinned where Railway installs from')
MIG = read(J(ROOT, 'travel/migrations/0016_place_visit_minutes.py'))
ok("name='visit_minutes'" in MIG and "'0015_city_info'" in MIG, 'migration travel 0016 adds Place.visit_minutes')
CH = read(J(ROOT, 'travel/templates/travel/_plan_choices.html'))
ok('name="times" value="same"' in CH and 'name="times" value="day"' in CH and 'name="start"' in CH
   and 'name="end"' in CH and 'dt_start_{{ r.iso }}' in CH and 'dt_end_{{ r.iso }}' in CH,
   'Your day: same every day or per day, Start from and Finish by')
ok('data-plan-holiday' in CH, 'the grid names a public holiday')
for f in ('travel/templates/travel/plan_review.html', 'travel/templates/travel/m/plan_review.html'):
    T = read(J(ROOT, f))
    ok('data-plan-holiday' in T and 'data-plan-holcheck' in T and 'data-plan-length' in T
       and 'name="time"' in T and 'plan_minutes' in T,
       '%s: holiday tag, "check it\'s open", visit length, Move with a time' % f.split('templates/')[1])
ok('name="visit_minutes"' in read(J(ROOT, 'travel/templates/travel/place_form.html')), 'the computer\'s place form has Visit length')
ok("m_place_length" in read(J(ROOT, 'travel/templates/travel/m/place.html')), 'the phone\'s place page has Visit length')
H = read(J(ROOT, 'pages/help_content/administration.html'))
ok('Your day, visit lengths and public holidays' in H and 'Finish by' in H and 'check it&rsquo;s open' in H,
   'HELP (computer): your day, visit lengths, Move with a time, public holidays')
ok('<b>Your day</b>' in read(J(ROOT, 'travel/templates/travel/m/help.html')), 'HELP (phone): the same')

head('2. PUBLIC HOLIDAYS')
from travel import hols                                       # noqa: E402
D8 = dt.date(2026, 12, 8)
ok(hols.code_of('Spain') == 'ES' and hols.code_of('United Kingdom') == 'GB' and hols.code_of('Czech Republic') == 'CZ'
   and hols.code_of('Atlantis') == '', 'country names to codes (and none for one the calendar does not know)')
ok(hols.holiday('Spain', D8) == 'Immaculate Conception' and hols.holiday('Spain', dt.date(2026, 12, 9)) == ''
   and hols.holiday('Greece', dt.date(2026, 3, 25)) == 'Independence Day',
   'Tue 8 Dec 2026 in Spain is the Immaculate Conception; 25 Mar in Greece Independence Day')

os.environ.setdefault('SECRET_KEY', 'test-only-not-a-secret')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django                                                 # noqa: E402
django.setup()
from travel import planner as PL, places as PP                # noqa: E402
PL.geocode = lambda text: None


def _no_ai(*_a, **_k):
    raise PP.LookupError_('no AI in tests')
PP.call_facts = _no_ai
PP.call_reasons = _no_ai
PP.call = _no_ai
PP.call_details = _no_ai

WEEK = {d: '09:00-18:00' for d in PP.DAYS7}


def place(pk, name, minutes=60, holidays='open', mine=None, lat=41.40, **extra):
    f = dict(country='Spain', city='Barcelona', minutes=minutes, best='any', open=dict(WEEK), holidays=holidays)
    f.update(extra)
    return NS(pk=pk, name=name, kind='sight', day=None, time=None, done=False, booking_id=None, address='',
              facts=f, lat=lat, lng=2.17, visit_minutes=mine, save=lambda **k: None)


p_closed = place(1, 'Picasso Museum', holidays='closed')
p_short = place(2, 'Sagrada Familia', holidays='short', holiday_hours='09:00-14:00')
p_open = place(3, 'Park Guell', holidays='open')
p_unk = place(4, 'La Boqueria', holidays='unknown')
ok(PL.open_on(p_closed, D8) == [] and PL.open_on(p_closed, dt.date(2026, 12, 9)) == [(540, 1080)],
   'closed on holidays: closed on 8 Dec, its hours on 9 Dec')
ok(PL.open_on(p_short, D8) == [(540, 840)] and PL.open_on(p_open, D8) == [(540, 1080)],
   'shorter holiday hours are used; open as usual keeps its hours')
ok(PL.holiday_check(p_unk, D8) and not PL.holiday_check(p_unk, dt.date(2026, 12, 9))
   and not PL.holiday_check(p_closed, D8), '"check it\'s open" only when the holiday hours are not known, on the holiday')

head('3. YOUR DAY AND VISIT LENGTH')
ok(PL.hours_for({}, D8) == (540, 1320), 'nothing chosen: 09:00 - 22:00 as before')
A_same = {'times': 'same', 'start': '09:30', 'end': '21:00'}
ok(PL.hours_for(A_same, D8) == (570, 1260), 'the same every day: 09:30 - 21:00')
A_day = dict(A_same, times='day', day_times={'2026-12-09': ['14:00', '19:00']})
ok(PL.hours_for(A_day, dt.date(2026, 12, 9)) == (840, 1140) and PL.hours_for(A_day, D8) == (570, 1260),
   'set per day: Wed 9 from 14:00 to 19:00, the rest keep 09:30 - 21:00')
ok(PL.hours_for({'start': '20:00', 'end': '10:00'}, D8) == (540, 1320), 'a Finish by before the Start is ignored')
fr = PL.free_of(D8, [], (), (570, 1260))
ok(fr['m'] == [(570, 780)] and fr['e'] == [(1080, 1260)], 'the morning starts at 09:30, the evening ends at 21:00')
fr = PL.free_of(D8, [], (), (840, 1140))
ok(fr['m'] == [] and fr['a'] == [(840, 1080)] and fr['e'] == [(1080, 1140)], 'a day from 14:00: no morning')
ok(PL.kind_minutes(place(9, 'x', minutes=120)) == 120 and PL.kind_minutes(place(9, 'x', minutes=120, mine=45)) == 45,
   'the visit length: the AI\'s 120, yours (45) when set')

head('4. A PLAN')
days = [dt.date(2026, 12, 7) + dt.timedelta(days=i) for i in range(4)]
trip = NS(where='Barcelona, Spain', countries='Spain')
places = [p_closed, p_short, p_open, p_unk, place(5, 'Casa Batllo', minutes=120, mine=60, lat=41.39)]
out = PL.plan(trip, places, [], days, dict(A_day, pace='packed', mode='walk'))
byday = {d['day']: d for d in out['days']}
where = {r['place']: (d['day'], r) for d in out['days'] for r in d['items']}
ok(len(where) == 5 and not out['unfit'], 'all five placed', out['unfit'])
ok(where[1][0] != '2026-12-08', 'closed on holidays: Picasso is not on Tue 8 Dec', where[1][0])
ok(byday['2026-12-08']['holiday'] == 'Immaculate Conception' and byday['2026-12-09']['holiday'] == '',
   'Tue 8 Dec is named as the holiday')
ok(where[5][1]['minutes'] == 60, 'Casa Batllo is planned at your 60 minutes, not the AI\'s 120')
bad = []
for d in out['days']:
    s, e = PL.hours_for(A_day, dt.date.fromisoformat(d['day']))
    for r in d['items']:
        t = PL._hm(r['time'])
        if t < s or t + r['minutes'] > e:
            bad.append((d['day'], r['name'], r['time']))
ok(not bad, 'nothing starts before Start from, everything is over by Finish by (per day too)', bad)
firsts = [PL._hm(d['items'][0]['time']) for d in out['days'] if d['items'] and d['day'] != '2026-12-09']
ok(firsts and all(f == 570 for f in firsts), 'each day\'s first visit starts at 09:30, as close to the Start as it can', firsts)
if where[4][0] == '2026-12-08':
    ok(where[4][1]['holiday_check'], 'La Boqueria on the holiday: "check it\'s open"')
else:
    ok(not where[4][1]['holiday_check'], 'La Boqueria not on the holiday: no check')

head('5. MOVE TO A DAY AND A TIME')
import copy                                                   # noqa: E402
tp = NS(answers=A_day, result=copy.deepcopy(out), save=lambda **k: None, trip=trip)
other = [r for r in tp.result['days'] if r['day'] == '2026-12-10'][0]
okk, said = PL.move(tp, 5, '2026-12-10', '16:30')
row = [r for r in other['items'] if r['place'] == 5]
ok(okk and row and row[0]['time'] == '16:30' and 'at 16:30' in said, 'moved to Thu 10 at 16:30', said)
spans = sorted((PL._hm(r['time']), PL._hm(r['time']) + r['minutes']) for r in other['items'])
ok(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), 'the rest of that day moved round it: nothing overlaps', spans)
okk, said = PL.move(tp, 5, '2026-12-10', '20:30')
ok(not okk and 'between' in said, 'a time that would finish after 21:00 is refused, saying when it can start', said)
okk, said = PL.move(tp, 5, '2026-12-09', '10:00')
ok(not okk, 'before a day\'s own Start (Wed 9 from 14:00) is refused too', said)
okk, said = PL.move(tp, 3, '2026-12-07')
ok(okk, 'without a time it goes onto the day as before')

head('6. DRIVEN')
have_db = False
try:
    from django.db import transaction
    from django.test import Client
    from django.contrib.auth.models import User, Permission
    from pages.models import UserProfile
    from pages.workspace import ensure_workspace
    from travel.models import Place, Trip, TripPlan
    TripPlan.objects.exists()
    have_db = True
except Exception as e:                                        # noqa: BLE001
    skip('section 6', 'the database would not start: %s' % str(e).split('\n')[0][:80])


class Rollback(Exception):
    """Nothing this suite writes survives it."""


if have_db:
    from django.conf import settings as _dj
    if 'testserver' not in _dj.ALLOWED_HOSTS and '*' not in _dj.ALLOWED_HOSTS:
        _dj.ALLOWED_HOSTS = list(_dj.ALLOWED_HOSTS) + ['testserver']
    PHONE = 'Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36'
    started = []
    PL.start = lambda tp: started.append(tp.pk)
    try:
        with transaction.atomic():
            perm, _ = Permission.objects.get_or_create(codename='can_access_travel', content_type__app_label='auth',
                                                       defaults={'name': 'can_access_travel'})
            u = User.objects.create_user('ra46tv', 'ra46tv@example.com', 'x')
            u.user_permissions.add(perm)
            UserProfile.objects.update_or_create(user=u, defaults={'workspace': ensure_workspace(u)})
            A = Client(SERVER_NAME='localhost')
            A.force_login(u)
            M = Client(SERVER_NAME='localhost', HTTP_USER_AGENT=PHONE)
            M.force_login(u)
            t = Trip.objects.create(owner=u, name='RA46 Barcelona', countries='Spain',
                                    start_date=dt.date(2026, 12, 7), end_date=dt.date(2026, 12, 10))
            pl = Place.objects.create(trip=t, name='Casa Batllo', kind='sight', added_by=u,
                                      facts=dict(minutes=120, country='Spain', holidays='unknown'))
            h = A.get('/travel/%d/plan/' % t.pk).content.decode('utf-8')
            ok('Your day' in h and 'name="dt_start_2026-12-08"' in h and 'Public holiday' in h,
               'Plan my days: Your day with a row per day; Tue 8 marked as a public holiday')
            r = A.post('/travel/%d/plan/' % t.pk, {'times': 'day', 'start': '09:30', 'end': '21:00',
                                                    'dt_start_2026-12-09': '14:00', 'dt_end_2026-12-09': '19:00',
                                                    'pace': 'normal', 'mode': 'walk'})
            tp = TripPlan.objects.filter(trip=t).order_by('-pk').first()
            a = tp.answers if tp else {}
            ok(tp and a.get('times') == 'day' and a.get('start') == '09:30' and a.get('end') == '21:00'
               and a.get('day_times', {}).get('2026-12-09') == ['14:00', '19:00']
               and a.get('day_times', {}).get('2026-12-08') == ['09:30', '21:00'],
               'the answers keep your day, per day', a)
            r = A.post('/travel/%d/plan/' % t.pk, {'times': 'same', 'start': '21:00', 'end': '09:00'})
            ok(r.status_code == 302 and TripPlan.objects.filter(trip=t).count() == 1,
               'a Finish by before Start from is refused, no plan started')
            tp.status = 'ready'
            tp.result = {'days': [
                {'day': '2026-12-08', 'holiday': 'Immaculate Conception', 'hours': ['09:30', '21:00'], 'fixed': [],
                 'minutes': 180, 'why': '', 'items': [
                     {'place': pl.pk, 'name': 'Casa Batllo', 'time': '10:00', 'minutes': 120, 'hop': '',
                      'moved_from': '', 'holiday_check': True},
                     {'place': 999999, 'name': 'Other', 'time': '12:15', 'minutes': 60, 'hop': '',
                      'moved_from': ''}]},
                {'day': '2026-12-09', 'holiday': '', 'hours': ['14:00', '19:00'], 'fixed': [], 'minutes': 0,
                 'why': '', 'items': []}], 'unfit': [], 'notes': []}
            tp.save()
            for C, base, label in ((A, '/travel', 'computer'), (M, '/travel/m/trip', 'phone')):
                h = C.get('%s/%d/plan/%d/' % (base, t.pk, tp.pk)).content.decode('utf-8')
                ok('Public holiday &middot; Immaculate Conception' in h and 'check it&rsquo;s open' in h
                   and 'name="minutes"' in h and 'name="time"' in h,
                   '%s: Your plan shows the holiday, "check it\'s open", visit length and Move with a time' % label)
            A.post('/travel/%d/plan/%d/minutes/' % (t.pk, tp.pk), {'place': pl.pk, 'minutes': '150'})
            tp.refresh_from_db()
            pl.refresh_from_db()
            items = tp.result['days'][0]['items']
            ok(pl.visit_minutes == 150 and items[0]['minutes'] == 150 and items[1]['time'] == '12:45',
               'visit length 150 on Your plan: kept on the place, and the next visit moves to 12:45',
               [(i['time'], i['minutes']) for i in items])
            r = A.post('/travel/%d/plan/%d/minutes/' % (t.pk, tp.pk), {'place': pl.pk, 'minutes': '5'})
            pl.refresh_from_db()
            ok(pl.visit_minutes == 150, 'a visit length under 15 minutes is refused')
            A.post('/travel/%d/plan/%d/move/' % (t.pk, tp.pk), {'place': pl.pk, 'day': '2026-12-09', 'time': '15:00'})
            tp.refresh_from_db()
            moved = [r for r in tp.result['days'][1]['items'] if r['place'] == pl.pk]
            ok(moved and moved[0]['time'] == '15:00', 'Move with a time: Wed 9 at 15:00', moved)
            r = M.post('/travel/m/place/%d/length/' % pl.pk, {'visit_minutes': '45', 'next': '/travel/m/place/%d/' % pl.pk})
            pl.refresh_from_db()
            ok(pl.visit_minutes == 45 and pl.length_minutes == 45, 'the phone\'s place page sets 45 minutes')
            M.post('/travel/m/place/%d/length/' % pl.pk, {'reset': '1'})
            pl.refresh_from_db()
            ok(pl.visit_minutes is None and pl.length_minutes == 120, 'Back to the web\'s estimate: 120 again')
            h = M.get('/travel/m/place/%d/' % pl.pk).content.decode('utf-8')
            ok('Visit length' in h and 'web estimate 120 min' in h, 'the phone\'s place page shows the estimate')
            raise Rollback
    except Rollback:
        pass

head('7. REGISTERED')
import alv_rounds as RR                                       # noqa: E402
ok(SUFFIX in RR.ROUNDS, '%s is in alv_rounds.ROUNDS' % SUFFIX)
ok("'%s'" % ME in read(J(ROOT, PS1)), 'on the push gate suite list')
ok(os.path.isfile(J(ROOT, PATCHER)), 'the patcher is on disk')

print('')
print('=' * 74)
print('%d passed, %d failed, %d skipped' % (passed, failed, skipped))
print('=' * 74)
sys.exit(1 if failed else 0)
