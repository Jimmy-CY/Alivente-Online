# -*- coding: utf-8 -*-
"""test_ra47_retime_and_back.py - round RA47, 6 Dec 2026.

RELEASE RA47 - TRAVEL: A DRAGGED THING TO DO GETS A TIME THAT FITS; ADDING
ONE GREYS THE PAGE WITH A TIMER AND GOES BACK WHERE YOU CAME FROM.

Demetri, 6 Dec 2026: "in the itinerary, after I accept the plan, I am able
to drag and drop activities. However, even though I move them, it still
keeps the original time, which is quite confusing." - "When I manually add
a thing to do and it is searching, I want the screen greyed out and a
timer showing that the system is working. Then, after I save it, it must
take me back to the page I came from."

    - dayorder.retime: 15 minutes after everything above ends (to the
      quarter hour), or first in the day ending 15 before the next; a time
      that already fits stays; bookings never change; "tight" when no room.
    - day_order takes moved= and answers retimed; times= (Undo) puts the
      old times back. _reorder.html shows the new time and toasts it.
    - travel/_looking.html: the grey cover, spinner and timer (from how
      long the look-up has been running), on both place pages.
    - _back: next=, else the travel page you came from, else Things to do
      or the itinerary; Save, Done, Back and Remove go there.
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

SUFFIX = '.bak_ra47'
ME = 'test_ra47_retime_and_back.py'
PATCHER = 'apply_ra47_retime_and_back.py'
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
R = read(J(ROOT, 'travel/templates/travel/_reorder.html'))
ok('f.moved = moved' in R and 'r.time' in R and 'f.times = times' in R and "showTime(box, r.key, r.was)" in R,
   'the drag script sends moved=, shows the new time, and Undo sends the old times back')
ok('data-place-time' in read(J(ROOT, 'travel/templates/travel/_place_row.html')), 'the computer row marks its time')
ok('data-place-time' in read(J(ROOT, 'travel/templates/travel/m/_row.html')), 'the phone row marks its time')
L = read(J(ROOT, 'travel/templates/travel/_looking.html'))
ok('position: fixed' in L and 'data-looking-timer' in L and 'data-since="{{ looking' in L and 'setInterval' in L,
   'the grey cover: fixed over the page, with a timer counting up from how long it has been looking')
for f in ('travel/templates/travel/place_form.html', 'travel/templates/travel/m/place.html'):
    T = read(J(ROOT, f))
    ok("{% include 'travel/_looking.html' %}" in T and 'href="{{ back }}"' in T and 'name="next" value="{{ back }}"' in T,
       '%s: the cover while looking; Back and Remove go back where you came from' % f.split('templates/')[1])
ok('data-place-done-back' in read(J(ROOT, 'travel/templates/travel/m/place.html')), 'the phone place page has Done')
H = read(J(ROOT, 'pages/help_content/administration.html'))
ok('A thing to do you drag gets a new time' in H and 'greyed out with a spinner and a timer' in H
   and 'take you back to the page you added it from' in H, 'HELP (computer): re-time on drag, the cover, the way back')
MH = read(J(ROOT, 'travel/templates/travel/m/help.html'))
ok('gets a time that fits where you dropped it' in MH and 'greys out with a timer' in MH, 'HELP (phone): the same')

os.environ.setdefault('SECRET_KEY', 'test-only-not-a-secret')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django                                                 # noqa: E402
django.setup()
from travel import places as PP, dayorder as DO                # noqa: E402
PP.start = lambda p: None


def _no_ai(*_a, **_k):
    raise PP.LookupError_('no AI in tests')
PP.call_facts = _no_ai
PP.call = _no_ai
PP.call_details = _no_ai

head('2. RETIME')
DAY = dt.date(2026, 12, 8)


def pl(pk, hhmm, minutes=60):
    return NS(pk=pk, is_place=True, time=dt.time(*map(int, hhmm.split(':'))) if hhmm else None,
              visit_minutes=minutes, facts={}, kind='sight')


def bk(pk, hhmm, what='start', kind='activity'):
    return NS(pk=pk, what=what, kind=kind, when=dt.time(*map(int, hhmm.split(':'))) if hhmm else '',
              start_date=DAY, end_date=None, start_time=None, end_time=None)


a, b, c = pl(1, '09:00', 90), pl(2, '14:00', 60), pl(3, '12:00', 60)
ok(DO.retime([a, b, c], 'p2', DAY) == (dt.time(10, 45), False),
   'dropped between 09:00-10:30 and 12:00: 14:00 becomes 10:45 (15 minutes after, to the quarter hour)')
ok(DO.retime([a, c, b], 'p2', DAY) is None, 'dropped last, where 14:00 already fits: left at 14:00')
a2 = pl(1, '09:00', 100)
got = DO.retime([a2, pl(2, '08:00', 60)], 'p2', DAY)
ok(got == (dt.time(11, 0), False), 'after 09:00-10:40: 10:40 + 15 = 10:55, rounded up to 11:00', got)
got = DO.retime([pl(2, '16:00', 60), pl(1, '11:00', 60)], 'p2', DAY)
ok(got == (dt.time(9, 45), False), 'dropped first, before 11:00: ends 15 minutes before - 09:45', got)
ok(DO.retime([pl(1, '09:00', 60), pl(2, '12:00', 60), pl(3, '15:00', 60)], 'p2', DAY) is None,
   'a time that already fits where it was dropped is left as it is')
got = DO.retime([pl(1, '09:00', 60), pl(2, '18:00', 120), pl(3, '11:00', 60)], 'p2', DAY)
ok(got == (dt.time(10, 15), True), 'no room before 11:00: it still moves (10:15) and says tight', got)
ok(DO.retime([pl(1, '09:00', 60), bk(5, '08:00')], 'b5-start', DAY) is None, 'a booking never changes time')
fl = NS(pk=7, what='start', kind='flight', when=dt.time(18, 0), start_date=DAY, end_date=None,
        start_time=dt.time(18, 0), end_time=dt.time(21, 30))
hotel = bk(8, '15:00', kind='stay')
got = DO.retime([fl, hotel, pl(2, '10:00', 60)], 'p2', DAY)
ok(got == (dt.time(21, 45), False),
   'after a flight landing 21:30 (and the check-in put after it): 21:45, not 15:15', got)
ok(DO.retime([pl(2, '', 60)], 'p2', DAY) is None, 'alone in the day, nothing to fit between: left alone')

head('3. DRIVEN')
have_db = False
try:
    from django.db import transaction
    from django.test import Client
    from django.contrib.auth.models import User, Permission
    from pages.models import UserProfile
    from pages.workspace import ensure_workspace
    from travel.models import Place, Trip, Booking, DayOrder
    DayOrder.objects.exists()
    have_db = True
except Exception as e:                                        # noqa: BLE001
    skip('section 3', 'the database would not start: %s' % str(e).split('\n')[0][:80])


class Rollback(Exception):
    """Nothing this suite writes survives it."""


if have_db:
    import json
    from django.conf import settings as _dj
    if 'testserver' not in _dj.ALLOWED_HOSTS and '*' not in _dj.ALLOWED_HOSTS:
        _dj.ALLOWED_HOSTS = list(_dj.ALLOWED_HOSTS) + ['testserver']
    PHONE = 'Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36'
    FETCH = {'HTTP_X_REQUESTED_WITH': 'fetch'}
    try:
        with transaction.atomic():
            perm, _ = Permission.objects.get_or_create(codename='can_access_travel', content_type__app_label='auth',
                                                       defaults={'name': 'can_access_travel'})
            u = User.objects.create_user('ra47tv', 'ra47tv@example.com', 'x')
            u.user_permissions.add(perm)
            UserProfile.objects.update_or_create(user=u, defaults={'workspace': ensure_workspace(u)})
            A = Client(SERVER_NAME='localhost')
            A.force_login(u)
            M = Client(SERVER_NAME='localhost', HTTP_USER_AGENT=PHONE)
            M.force_login(u)
            t = Trip.objects.create(owner=u, name='RA47 Barcelona', countries='Spain',
                                    start_date=DAY, end_date=DAY + dt.timedelta(days=2))
            p1 = Place.objects.create(trip=t, name='Sagrada Familia', kind='sight', added_by=u, day=DAY,
                                      time=dt.time(9, 0), visit_minutes=90)
            p2 = Place.objects.create(trip=t, name='Casa Batllo', kind='sight', added_by=u, day=DAY,
                                      time=dt.time(14, 0), visit_minutes=60)
            p3 = Place.objects.create(trip=t, name='Park Guell', kind='sight', added_by=u, day=DAY,
                                      time=dt.time(12, 0), visit_minutes=60)
            bt = Booking.objects.create(trip=t, added_by=u, kind='restaurant', title='Lunch', city='Barcelona',
                                        start_date=DAY, start_time=dt.time(13, 0))
            url = '/travel/%d/day-order/' % t.pk
            keys = 'p%d,p%d,p%d,b%d-start' % (p1.pk, p2.pk, p3.pk, bt.pk)
            r = A.post(url, {'day': DAY.isoformat(), 'keys': keys, 'moved': 'p%d' % p2.pk}, **FETCH)
            j = json.loads(r.content.decode('utf-8'))
            p2.refresh_from_db()
            ok(j.get('ok') and j.get('retimed') and j['retimed'][0]['time'] == '10:45'
               and j['retimed'][0]['was'] == '14:00' and p2.time == dt.time(10, 45),
               'dragged between Sagrada Familia (09:00-10:30) and Park Guell (12:00): Casa Batllo now 10:45, '
               'and the answer says it was 14:00', j)
            ok(j['retimed'][0]['said'] == 'Casa Batllo now 10:45' and not j['retimed'][0]['tight'],
               'the message: "Casa Batllo now 10:45"', j)
            ok(not j.get('custom'), 'with its new time the day is in time order again (no "Your order")', j)
            r = A.post(url, {'day': DAY.isoformat(), 'keys': 'p%d,p%d,b%d-start,p%d' % (p1.pk, p3.pk, bt.pk, p2.pk),
                             'times': 'p%d=14:00' % p2.pk}, **FETCH)
            p2.refresh_from_db()
            ok(p2.time == dt.time(14, 0) and not json.loads(r.content.decode('utf-8')).get('retimed'),
               'Undo: the old order and 14:00 back, nothing re-timed')
            r = A.post(url, {'day': DAY.isoformat(), 'keys': 'b%d-start,p%d,p%d,p%d' % (bt.pk, p1.pk, p3.pk, p2.pk),
                             'moved': 'b%d-start' % bt.pk}, **FETCH)
            bt.refresh_from_db()
            ok(bt.start_time == dt.time(13, 0) and not json.loads(r.content.decode('utf-8')).get('retimed'),
               'a booking dragged keeps its time')
            h = A.get('/travel/%d/itinerary/' % t.pk).content.decode('utf-8')
            ok('data-place-time' in h and 'data-key="p%d"' % p2.pk in h, 'the itinerary rows carry their time span')
            r = M.post('/travel/m/trip/%d/day-order/' % t.pk, {'day': DAY.isoformat(), 'move': 'p%d' % p1.pk,
                                                               'dir': 'down'})
            p1.refresh_from_db()
            ok(r.status_code == 302 and p1.time != dt.time(9, 0),
               'the phone\'s move down re-times too (now %s)' % p1.time)

            head('4. ADD BY HAND - THE COVER AND THE WAY BACK')
            wish = '/travel/%d/wish-list/' % t.pk
            r = A.post('/travel/%d/place/new/' % t.pk, {'q': 'museu picasso', 'lookup': '1'},
                       HTTP_REFERER='http://localhost' + wish)
            np = Place.objects.filter(trip=t, query='museu picasso').first()
            loc = r.get('Location', '')
            ok(np and loc.startswith('/travel/place/%d/?next=' % np.pk) and wish in loc,
               'added from Things to do: its page carries next=Things to do', loc)
            h = A.get(loc).content.decode('utf-8')
            ok('data-looking-cover' in h and 'data-looking-timer' in h and 'href="%s"' % wish in h,
               'while looking: the grey cover and timer; Back goes to Things to do')
            Place.objects.filter(pk=np.pk).update(started=None, created_at=dt.datetime.now(dt.timezone.utc)
                                                  - dt.timedelta(seconds=42))
            h = A.get(loc).content.decode('utf-8')
            m = re.search(r'data-since="(\d+)"', h)
            ok(m and 40 <= int(m.group(1)) <= 60, 'the timer counts on from how long it has been looking (%s s)'
               % (m.group(1) if m else '?'))
            np.lookup = ''
            np.save()
            h = A.get(loc).content.decode('utf-8')
            ok('data-looking-cover' not in h and 'name="back" value="%s"' % wish in h,
               'looked up: no cover, and Save knows where to go back to')
            r = A.post(loc, {'name': 'Museu Picasso', 'kind': 'sight', 'back': wish})
            ok(r.status_code == 302 and r['Location'] == wish, 'Save goes back to Things to do', r.get('Location'))
            itin = '/travel/m/trip/%d/?tab=itinerary' % t.pk
            r = M.post('/travel/m/trip/%d/place/new/' % t.pk, {'q': 'el born', 'lookup': '1', 'next': itin})
            mp = Place.objects.filter(trip=t, query='el born').first()
            loc = r.get('Location', '')
            ok(mp and loc.startswith('/travel/m/place/%d/?next=' % mp.pk), 'the phone: its page carries next', loc)
            mp.lookup = ''
            mp.save()
            h = M.get(loc).content.decode('utf-8')
            ok('data-place-done-back' in h and 'href="%s"' % itin.replace('&', '&amp;') in h or
               'href="%s"' % itin in h, 'the phone: Done goes back to the itinerary')
            r = M.post('/travel/m/place/%d/delete/' % mp.pk, {'next': itin})
            ok(r.status_code == 302 and r['Location'] == itin, 'Remove goes back there too')
            r = A.get('/travel/%d/place/new/' % t.pk, HTTP_REFERER='https://evil.example.com/travel/1/')
            ok('name="next" value="%s"' % wish in r.content.decode('utf-8'),
               'a page on another site is never where Back goes (Things to do instead)')
            r = A.get('/travel/%d/place/new/' % t.pk, HTTP_REFERER='http://localhost/travel/place/%d/' % p1.pk)
            ok('name="next" value="%s"' % wish in r.content.decode('utf-8'),
               'nor a place\'s own page (that would go round in a circle)')
            raise Rollback
    except Rollback:
        pass

head('5. REGISTERED')
import alv_rounds as RR                                       # noqa: E402
ok(SUFFIX in RR.ROUNDS, '%s is in alv_rounds.ROUNDS' % SUFFIX)
ok("'%s'" % ME in read(J(ROOT, PS1)), 'on the push gate suite list')
ok(os.path.isfile(J(ROOT, PATCHER)), 'the patcher is on disk')

print('')
print('=' * 74)
print('%d passed, %d failed, %d skipped' % (passed, failed, skipped))
print('=' * 74)
sys.exit(1 if failed else 0)
