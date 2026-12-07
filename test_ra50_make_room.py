# -*- coding: utf-8 -*-
"""test_ra50_make_room.py - round RA50, 7 Dec 2026.

RELEASE RA50 - TRAVEL: A LONGER VISIT MAKES ROOM AFTER IT; YOUR DAY'S
PER-DAY TIMES ONLY WITH SET PER DAY ON THE PHONE.

Demetri, 7 Dec 2026: "Why when I increase the Monastiraki visit length, it
doesn't adjust the O Thanasis start time later?" - "on Mobile, When you are
free shows both the Same Times every day and the Set per day irrespective
which button has been selected on top. The actual days should only show
once the Set per day is selected."

    - dayorder.make_room: what a longer (or later) visit now runs into
      moves later, 15 minutes after the one before, to the quarter hour;
      bookings never move (tight when one is run into).
    - views_places._room / place_untime: on Save, Visit length and Move;
      "Made room - O Thanasis now 13:45" with Undo (travel/_untime.html).
    - _plan_choices.html / _plan_js.html: the per-day block is display:none
      unless Set per day - its inline display:flex outranked [hidden]
      where Bootstrap is not loaded (the phone app).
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

SUFFIX = '.bak_ra50'
ME = 'test_ra50_make_room.py'
PATCHER = 'apply_ra50_make_room.py'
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
C = read(J(ROOT, 'travel/templates/travel/_plan_choices.html'))
ok("display: {% if times == 'day' %}flex{% else %}none{% endif %}" in C,
   'YOUR DAY: the per-day rows are hidden unless Set per day, without needing Bootstrap')
ok("per.style.display = per.hidden ? 'none' : 'flex'" in read(J(ROOT, 'travel/templates/travel/_plan_js.html')),
   '  and the switch shows and hides them on the phone too')
U = read(J(ROOT, 'travel/templates/travel/_untime.html'))
ok('data-place-retimed' in U and 'place_untime' in U and 'request.GET.retimed' in U, 'the Made room line with Undo')
ok("{% include 'travel/_untime.html' %}" in read(J(ROOT, 'travel/templates/travel/_plan_banner.html')),
   '  on the itinerary and Things to do (computer and phone)')
for f in ('travel/templates/travel/place_form.html', 'travel/templates/travel/m/place.html'):
    ok('_untime.html' in read(J(ROOT, f)), '  and on %s' % f.split('templates/')[1])
ok('Made room &middot; O Thanasis now 13:45' in read(J(ROOT, 'pages/help_content/administration.html'))
   and 'moves later to make room' in read(J(ROOT, 'travel/templates/travel/m/help.html')), 'HELP: computer and phone')

os.environ.setdefault('SECRET_KEY', 'test-only-not-a-secret')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django                                                 # noqa: E402
django.setup()

head('2. DRIVEN')
have_db = False
try:
    from django.db import transaction
    from django.test import Client
    from django.contrib.auth.models import User, Permission
    from pages.models import UserProfile
    from pages.workspace import ensure_workspace
    from travel.models import Trip, Booking, Place
    Place.objects.exists()
    have_db = True
except Exception as e:                                        # noqa: BLE001
    skip('section 2', 'the database would not start: %s' % str(e).split('\n')[0][:80])


class Rollback(Exception):
    """Nothing this suite writes survives it."""


if have_db:
    from django.conf import settings as _dj
    if 'testserver' not in _dj.ALLOWED_HOSTS and '*' not in _dj.ALLOWED_HOSTS:
        _dj.ALLOWED_HOSTS = list(_dj.ALLOWED_HOSTS) + ['testserver']
    from travel import places as PP
    PP.start = lambda p: None
    PHONE = 'Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36'
    D = dt.date(2026, 11, 11)
    try:
        with transaction.atomic():
            perm, _ = Permission.objects.get_or_create(codename='can_access_travel', content_type__app_label='auth',
                                                       defaults={'name': 'can_access_travel'})
            u = User.objects.create_user('ra50tv', 'ra50tv@example.com', 'x')
            u.user_permissions.add(perm)
            UserProfile.objects.update_or_create(user=u, defaults={'workspace': ensure_workspace(u)})
            A = Client(SERVER_NAME='localhost')
            A.force_login(u)
            M = Client(SERVER_NAME='localhost', HTTP_USER_AGENT=PHONE)
            M.force_login(u)
            t = Trip.objects.create(owner=u, name='RA50 Athens', start_date=D - dt.timedelta(days=2), end_date=D)
            mon = Place.objects.create(trip=t, name='Monastiraki', kind='sight', added_by=u, day=D,
                                       time=dt.time(11, 0), visit_minutes=60)
            tha = Place.objects.create(trip=t, name='O Thanasis', kind='food', added_by=u, day=D,
                                       time=dt.time(13, 0), visit_minutes=60)
            ice = Place.objects.create(trip=t, name='Ice cream', kind='food', added_by=u, day=D,
                                       time=dt.time(14, 0), visit_minutes=30)
            far = Place.objects.create(trip=t, name='Evening walk', kind='sight', added_by=u, day=D,
                                       time=dt.time(17, 0), visit_minutes=60)
            early = Place.objects.create(trip=t, name='Breakfast', kind='food', added_by=u, day=D,
                                         time=dt.time(9, 0), visit_minutes=60)
            Booking.objects.create(trip=t, added_by=u, kind='flight', title='CY313', start_date=D,
                                   start_time=dt.time(21, 0), end_time=dt.time(22, 45))
            itin = '/travel/%d/itinerary/' % t.pk
            r = A.post('/travel/place/%d/' % mon.pk, {'name': 'Monastiraki', 'kind': 'sight', 'day': D.isoformat(),
                                                    'time': '11:00', 'visit_minutes': '150', 'back': itin})
            for q in (tha, ice, far, early):
                q.refresh_from_db()
            ok(r.status_code == 302 and r['Location'] == itin + '?retimed=1', 'Save goes back with retimed=1', r.get('Location'))
            ok(tha.time == dt.time(13, 45), 'Monastiraki 11:00 for 150 min: O Thanasis 13:00 -> 13:45 (13:30 + 15)', tha.time)
            ok(ice.time == dt.time(15, 0), '  Ice cream after it: 14:00 -> 15:00 (13:45 + 60 + 15)', ice.time)
            ok(far.time == dt.time(17, 0) and early.time == dt.time(9, 0),
               '  the evening walk (no longer run into) and breakfast (before it) are left alone')
            h = A.get(itin + '?retimed=1').content.decode('utf-8')
            ok('data-place-retimed' in h and 'O Thanasis now 13:45' in h and 'Ice cream now 15:00' in h,
               'the itinerary: "Made room - O Thanasis now 13:45, Ice cream now 15:00" with Undo')
            h = A.get(itin).content.decode('utf-8')
            ok('data-place-retimed' not in h, '  shown once - not on the next visit to the page')
            r = A.post('/travel/%d/untime/' % t.pk, {'next': itin + '?retimed=1'})
            tha.refresh_from_db()
            ice.refresh_from_db()
            ok(r.status_code == 302 and tha.time == dt.time(13, 0) and ice.time == dt.time(14, 0)
               and 'retimed' not in r['Location'], 'Undo puts O Thanasis back at 13:00 and Ice cream at 14:00')
            r = A.post('/travel/place/%d/' % mon.pk, {'name': 'Monastiraki', 'kind': 'sight', 'day': D.isoformat(),
                                                    'time': '11:00', 'visit_minutes': '150', 'back': itin,
                                                    'notes': 'x'})
            mon.refresh_from_db()
            r = A.post('/travel/place/%d/' % mon.pk, {'name': 'Monastiraki', 'kind': 'sight', 'day': D.isoformat(),
                                                    'time': '11:00', 'visit_minutes': '150', 'back': itin})
            ok(r['Location'] == itin, 'saving with nothing longer or later moves nothing (no retimed)', r['Location'])
            tha.time = dt.time(13, 0)
            tha.save()
            ice.time = dt.time(14, 0)
            ice.save()
            Place.objects.filter(pk=mon.pk).update(visit_minutes=60)
            mp = '/travel/m/place/%d/' % far.pk
            r = M.post('/travel/m/place/%d/length/' % far.pk, {'visit_minutes': '240', 'next': mp})
            ok(r['Location'] == mp, 'the phone: a longer last visit runs into nothing - nothing moves')
            r = M.post('/travel/m/place/%d/length/' % ice.pk, {'visit_minutes': '200', 'next': mp})
            far.refresh_from_db()
            ok(r['Location'] == mp + '?retimed=1' and far.time == dt.time(17, 45),
               'the phone: Ice cream 14:00 for 200 min ends 17:20 - the walk 17:00 -> 17:45; stays on the page', far.time)
            Place.objects.filter(pk=far.pk).update(visit_minutes=240)
            M.post('/travel/m/place/%d/length/' % ice.pk, {'visit_minutes': '240', 'next': mp})
            far.refresh_from_db()
            h = M.get(mp + '?retimed=1').content.decode('utf-8')
            ok('it runs into a booking, check the time' in h and 'data-place-untime' in h,
               'pushed into the 21:00 flight: it says check the time (the flight never moves)')
            r = A.post('/travel/place/%d/move/' % early.pk, {'day': D.isoformat(), 'time': '13:30', 'next': itin})
            ok('retimed=1' in r['Location'], 'Move to a later time makes room too')
            raise Rollback
    except Rollback:
        pass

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
