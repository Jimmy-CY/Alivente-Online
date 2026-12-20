# -*- coding: utf-8 -*-
"""test_ra49_finish_by.py - round RA49, 6 Dec 2026.

RELEASE RA49 - TRAVEL: YOUR PLAN KEEPS TO FINISH BY.

Demetri, 6 Dec 2026: "How can it set Diporto and Tavern Klimataria so late.
I had set daily time limits (start and end)???" - Your plan for Tue 3 Nov,
Finish by 20:00, had Diporto Agoras at 20:00 and Tavern Klimataria at
20:45 for 120 minutes.

The cause: each visit was fitted inside your day, then planner.sequence put
each part of the day in nearest-next order from where you are and added the
walk between - pushing later visits back with no look at Finish by or
closing time.

    - planner._lay / _until: nearest next only while every visit still ends
      by Finish by and before the place closes; else the times they were
      fitted at (always inside both). sequence takes hours.
    - planner.reflow: a visit pushed past Finish by (by Move or Visit
      length) is marked late; Your plan says "Ends after your Finish by".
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

SUFFIX = '.bak_ra49'
ME = 'test_ra49_finish_by.py'
PATCHER = 'apply_ra49_finish_by.py'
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
for f in ('travel/templates/travel/plan_review.html', 'travel/templates/travel/m/plan_review.html'):
    ok('data-plan-late' in read(J(ROOT, f)), '%s: "Ends after your Finish by" on a late visit' % f.split('templates/')[1])
ok('never pushes one past it' in read(J(ROOT, 'pages/help_content/administration.html')), 'HELP (computer): Finish by is kept to')
ok('never pushes one later' in read(J(ROOT, 'travel/templates/travel/m/help.html')), 'HELP (phone): the same')
PLN = read(J(ROOT, 'travel/planner.py'))
ok('hours=hours)' in PLN and 'def _lay(' in PLN and 'def _until(' in PLN, 'the planner passes your day to the ordering')

os.environ.setdefault('SECRET_KEY', 'test-only-not-a-secret')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django                                                 # noqa: E402
django.setup()
from types import SimpleNamespace as NS                       # noqa: E402
from travel import planner as PL                              # noqa: E402

head('2. FINISH BY IS KEPT TO')
D3 = dt.date(2026, 11, 3)


def it(pk, name, lat, minutes, hours='09:00-23:00'):
    p = NS(pk=pk, name=name, day=None, lat=lat, lng=23.72,
           facts={'country': 'Greece', 'open': {k: hours for k in PL.DAYS7}})
    return NS(pk=pk, p=p, pos=(lat, 23.72), minutes=minutes, must=False, food=False)


HOTEL = (37.969, 23.72)
far, mid, near = it(1, 'Far', 37.99, 60), it(2, 'Mid', 37.975, 60), it(3, 'Near', 37.970, 90)
grp = [(13 * 60, 'a', far), (15 * 60, 'a', mid), (18 * 60 + 30, 'a', near)]
got = PL._lay(grp, HOTEL, None, True, D3, 20 * 60, 'walk')[0]
ok([PL.hhmm(t) for t, *_r in got] == ['18:30', '20:15', '21:45'] and got[1][3] and got[2][3],
   'THE BUG: nearest next from the hotel pushes two visits past a 20:00 Finish by - now seen as late',
   [(PL.hhmm(t), i.p.name) for t, i, *_r in got])
got = PL._lay(grp, HOTEL, None, False, D3, 20 * 60, 'walk')[0]
ok([(PL.hhmm(t), i.p.name, late) for t, i, _w, late in got] ==
   [('13:00', 'Far', False), ('15:00', 'Mid', False), ('18:30', 'Near', False)],
   'the times they were fitted at: 13:00, 15:00, 18:30 - all over by 20:00')
PLACED = {1: (D3, 'a', 13 * 60), 2: (D3, 'a', 15 * 60), 3: (D3, 'a', 18 * 60 + 30)}
rows = PL.sequence(NS(), [far, mid, near], PLACED, [D3], {D3: HOTEL}, 'walk', [], [],
                   hours={D3: (9 * 60, 20 * 60)})['days'][0]['items']
ok(all(not r['late'] for r in rows) and max(PL._hm(r['time']) + r['minutes'] for r in rows) <= 20 * 60,
   'YOUR PLAN for the day ends by 20:00', [(r['time'], r['name']) for r in rows])
rows = PL.sequence(NS(), [far, mid, near], PLACED, [D3], {D3: HOTEL}, 'walk', [], [],
                   hours={D3: (9 * 60, 23 * 60)})['days'][0]['items']
ok([r['name'] for r in rows] == ['Near', 'Mid', 'Far'] and not any(r['late'] for r in rows),
   'with room to 23:00 the day still goes nearest first, as before', [(r['time'], r['name']) for r in rows])
shut = it(4, 'Shuts 19:00', 37.990, 60, '09:00-19:00')
grp2 = [(13 * 60, 'a', shut), (17 * 60, 'a', mid), (17 * 60 + 30, 'a', near)]
got = PL._lay(grp2, HOTEL, None, True, D3, 22 * 60, 'walk')[0]
ok(any(i.p.name == 'Shuts 19:00' and late for _t, i, _w, late in got),
   'nearest next that would reach a place after it closes counts as late too')
day = {'hours': ['09:00', '20:00'], 'fixed': [], 'items': [
    {'place': 1, 'name': 'A', 'time': '18:00', 'minutes': 60, 'hop': ''},
    {'place': 2, 'name': 'B', 'time': '18:30', 'minutes': 60, 'hop': ''}]}
PL.reflow(day, pinned=day['items'][0])
ok([r['late'] for r in day['items']] == [False, True],
   'MOVE / VISIT LENGTH: a visit pushed past Finish by is marked late', day['items'])

head('3. REGISTERED')
import alv_rounds as RR                                       # noqa: E402
ok(SUFFIX in RR.ROUNDS, '%s is in alv_rounds.ROUNDS' % SUFFIX)
ok("'%s'" % ME in read(J(ROOT, PS1)), 'on the push gate suite list')
ok(os.path.isfile(J(ROOT, PATCHER)), 'the patcher is on disk')

print('')
print('=' * 74)
print('%d passed, %d failed, %d skipped' % (passed, failed, skipped))
print('=' * 74)
sys.exit(1 if failed else 0)
