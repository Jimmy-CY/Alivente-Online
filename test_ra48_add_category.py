# -*- coding: utf-8 -*-
"""test_ra48_add_category.py - round RA48, 6 Dec 2026.

RELEASE RA48 - TRAVEL: ADD A CATEGORY ON THE SUGGESTIONS PAGE; UNDO PLAN
ON PAST TRIPS TOO.

Demetri, 6 Dec 2026: "if I didn't select a category in the beginning, and
I now realise that I want things to do for a new category, I must be able
to tick a new category. This must only add those things to do for the new
category, without altering any things to do I have already selected."

    - ideas.asked / not_asked / cities_asked / begin_also: a run for the
      new categories only, every city, nothing deleted (unlike Change what
      you like), marked New; the categories join what was asked for.
    - views_ideas.also (ideas_also / m_ideas_also): back with the ticks.
    - travel/_ideas_also.html on both Suggestions pages; "New ... for
      Restaurants" names the category.
    - planner.undoable: the last plan applied, after the trip has ended
      too (Demetri, 6 Dec 2026: "Let's add this to past trips as well").
    - Move on the phone's Your plan fits the screen (Demetri: "The move
      functions runs off to the right on the mobile travel app"): .sr-only
      in travel.css, the form wraps, the rows cannot grow wider; tv27-1.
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

SUFFIX = '.bak_ra48'
ME = 'test_ra48_add_category.py'
PATCHER = 'apply_ra48_add_category.py'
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
A_ = read(J(ROOT, 'travel/templates/travel/_ideas_also.html'))
ok('name="also"' in A_ and '{{ also_url }}' in A_ and 'also_choices' in A_ and "input[name=idea]:checked" in A_,
   'Add a category: the categories not asked yet, posted with what is ticked in the list')
for f in ('travel/templates/travel/ideas.html', 'travel/templates/travel/m/ideas.html'):
    ok("{% include 'travel/_ideas_also.html' %}" in read(J(ROOT, f)), '%s has + Add a category' % f.split('templates/')[1])
ok('{% if new_for %} for {{ new_for }}' in read(J(ROOT, 'travel/templates/travel/_ideas_top.html')),
   'the New line names the category ("for Restaurants")')
U = read(J(ROOT, 'travel/urls.py'))
ok("name='ideas_also'" in U and "name='m_ideas_also'" in U, 'the computer and phone addresses')
ok('+ Add a category</strong>' in read(J(ROOT, 'pages/help_content/administration.html')), 'HELP (computer)')
ok('<b>+ Add a category</b>' in read(J(ROOT, 'travel/templates/travel/m/help.html')), 'HELP (phone)')
CSS = read(J(ROOT, 'travel/assets/travel.css'))
ok('.sr-only {' in CSS and 'flex-wrap: wrap; }' in CSS.split('.tv-pl-move form {')[1].split('\n')[0]
   and 'grid-template-columns: 46px minmax(0, 1fr)' in CSS,
   'PHONE: Move on Your plan wraps, its hidden labels stay hidden, rows never wider than the screen')
ok("SW_VERSION = 'tv27-1'" in read(J(ROOT, 'travel/phone.py'))
   and read(J(ROOT, 'travel/templates/travel/m/base.html')).count('?v=tv27-1') == 2,
   'THE PHONE APP moves to tv27-1, so phones fetch the new style')
PLN = read(J(ROOT, 'travel/planner.py'))
ok('end < today' not in PLN.split('def undoable')[1].split('def ')[0], 'Undo plan no longer stops when the trip ends')
ok('until you plan again &ndash; after the trip has ended too' in read(J(ROOT, 'pages/help_content/administration.html'))
   and 'stays until you plan again, even after the trip' in read(J(ROOT, 'travel/templates/travel/m/help.html')),
   'HELP: Undo plan on past trips, computer and phone')

os.environ.setdefault('SECRET_KEY', 'test-only-not-a-secret')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django                                                 # noqa: E402
django.setup()
from travel import ideas as ID, places as PP, gplaces as GG    # noqa: E402

GG.enabled = lambda: False
CALLS = []
NAMES = {'musts': ['Acropolis', 'Parthenon'], 'museums': ['National Archaeological', 'Benaki Museum'],
         'restaurants': ['Funky Gourmet', 'Varoulko'], 'daytrips': ['Cape Sounion', 'Delphi'],
         'cafes': ['Little Tree Books', 'Taf Coffee']}
NAMES_N = {'musts': ['Palamidi Fortress', 'Bourtzi Castle'], 'museums': ['Peloponnesian Folklore', 'Komboloi Museum'],
           'restaurants': ['Arapakos Taverna', 'Pidalio Grill'], 'daytrips': ['Epidaurus Theatre', 'Mycenae Ruins'],
           'cafes': ['Antica Gelateria', 'Bodega Kafeneio']}


def fake_ideas(city, country, dates, interests, style, extra, leave_out, count=12, client=None, km=None, food=''):
    keys = [k for k, _w in interests]
    CALLS.append((city, tuple(keys)))
    out = []
    for k in keys:
        for n in (NAMES if city == 'Athens' else NAMES_N).get(k, []):
            out.append({'name': n, 'interest': k,
                        'kind': 'sight', 'blurb': 'b'})
    return out


PP.call_ideas = fake_ideas
PP.start_many = lambda ids: None
ID.SYNC = True

head('2. DRIVEN')
have_db = False
try:
    from django.db import transaction
    from django.test import Client
    from django.contrib.auth.models import User, Permission
    from pages.models import UserProfile
    from pages.workspace import ensure_workspace
    from travel.models import Trip, Booking, Idea, IdeaRun
    IdeaRun.objects.exists()
    have_db = True
except Exception as e:                                        # noqa: BLE001
    skip('section 2', 'the database would not start: %s' % str(e).split('\n')[0][:80])


class Rollback(Exception):
    """Nothing this suite writes survives it."""


if have_db:
    from django.conf import settings as _dj
    if 'testserver' not in _dj.ALLOWED_HOSTS and '*' not in _dj.ALLOWED_HOSTS:
        _dj.ALLOWED_HOSTS = list(_dj.ALLOWED_HOSTS) + ['testserver']
    _dj.DB_FORCE_CLEANUP_INTERVAL = 10 ** 9
    PHONE = 'Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36'
    try:
        with transaction.atomic():
            perm, _ = Permission.objects.get_or_create(codename='can_access_travel', content_type__app_label='auth',
                                                       defaults={'name': 'can_access_travel'})
            u = User.objects.create_user('ra48tv', 'ra48tv@example.com', 'x')
            u.user_permissions.add(perm)
            UserProfile.objects.update_or_create(user=u, defaults={'workspace': ensure_workspace(u)})
            A = Client(SERVER_NAME='localhost')
            A.force_login(u)
            M = Client(SERVER_NAME='localhost', HTTP_USER_AGENT=PHONE)
            M.force_login(u)
            d0 = dt.date.today() + dt.timedelta(days=30)
            t = Trip.objects.create(owner=u, name='RA48 Greece')
            for c, n in (('Athens', 0), ('Nafplio', 3)):
                Booking.objects.create(trip=t, added_by=u, kind='stay', title='Hotel ' + c, city=c,
                                       start_date=d0 + dt.timedelta(days=n),
                                       end_date=d0 + dt.timedelta(days=n + 3))
            A.post('/travel/%d/ideas/new/' % t.pk, {'city': ['Athens', 'Nafplio'], 'interest': ['musts', 'museums']})
            first = {i.pk: (i.name, i.state) for i in Idea.objects.filter(trip=t)}
            ok(len(first) == 8, 'the first suggestions: must-sees and museums for Athens and Nafplio (%d)' % len(first))
            acro = Idea.objects.get(trip=t, name='Acropolis')
            bm = Idea.objects.get(trip=t, name='Benaki Museum')
            ID.add(t, [bm.pk], u)
            sun = Idea.objects.get(trip=t, name='Parthenon')
            sun.state = 'hidden'
            sun.save()
            h = A.get('/travel/%d/ideas/' % t.pk).content.decode('utf-8')
            ok('data-idea-also' in h and 'value="restaurants"' in h and 'value="musts"' not in h.split(
                'data-idea-also')[1].split('</details>')[0],
               'Suggestions offers + Add a category - only the ones not asked for (no Must-sees there)')
            CALLS.clear()
            r = A.post('/travel/%d/ideas/also/' % t.pk, {'also': ['restaurants', 'daytrips'], 'idea': [str(acro.pk)]})
            loc = r.get('Location', '')
            ok(r.status_code == 302 and ('t=%d' % acro.pk) in loc and loc.endswith('#new'),
               'Get ideas for these: back with Acropolis still ticked, at the first new one', loc)
            asked = sorted(set(k for _c, ks in CALLS for k in ks))
            ok(asked == ['daytrips', 'restaurants'] and sorted(set(c for c, _k in CALLS)) == ['Athens', 'Nafplio'],
               'only the new categories were asked for, in every city', CALLS)
            now = {i.pk: (i.name, i.state) for i in Idea.objects.filter(pk__in=first)}
            ok(set(now) == set(first) and all(now[pk][0] == n for pk, (n, _s) in first.items()),
               'every earlier suggestion is still there', set(first) - set(now))
            bm.refresh_from_db()
            sun.refresh_from_db()
            ok(bm.state == 'added' and sun.state == 'hidden' and Idea.objects.filter(pk=acro.pk, state='').exists(),
               'what was added stays added, what was hidden stays hidden, the untouched one stays')
            new = Idea.objects.filter(trip=t).exclude(pk__in=first)
            ok(new.count() == 8 and set(new.values_list('interest', flat=True)) == {'restaurants', 'daytrips'},
               'eight new ones, all restaurants and day trips', list(new.values_list('name', 'interest')))
            h = A.get(loc.split('#')[0]).content.decode('utf-8')
            ok('value="%d" checked' % acro.pk in h and 'for Restaurants, Day trips' in h,
               'the page: Acropolis still ticked; "8 more ideas for Restaurants, Day trips"')
            ok('value="restaurants"' not in h, 'Restaurants is no longer offered to add')
            last = ID.last_answers(t)
            ok(set(last.get('interests')) == {'musts', 'museums', 'restaurants', 'daytrips'},
               'they now count as asked for (Change what you like and Show me more include them)', last)
            r = A.post('/travel/%d/ideas/also/' % t.pk, {'also': ['restaurants']})
            ok(Idea.objects.filter(trip=t).count() == 16 and r.status_code == 302, 'asking again for one already there adds nothing')
            r = M.post('/travel/m/trip/%d/ideas/also/' % t.pk, {'also': ['cafes']})
            ok(r.status_code == 302 and '/travel/m/trip/%d/ideas/' % t.pk in r['Location']
               and Idea.objects.filter(trip=t, interest='cafes').count() == 4,
               'the phone: Cafés added, back on the phone\'s Suggestions', r.get('Location'))
            r = A.post('/travel/%d/ideas/also/' % t.pk, {})
            ok(r.status_code == 302 and Idea.objects.filter(trip=t).count() == 20, 'nothing ticked: nothing asked')

            head('3. UNDO PLAN ON A PAST TRIP')
            from travel.models import TripPlan, Place
            from travel import planner as PL
            past = Trip.objects.create(owner=u, name='RA48 Athens past', start_date=dt.date(2026, 11, 3),
                                       end_date=dt.date(2026, 11, 11))
            pp = Place.objects.create(trip=past, name='Psyrri', kind='sight', added_by=u, day=dt.date(2026, 11, 3),
                                      time=dt.time(14, 30))
            tp = TripPlan.objects.create(trip=past, status='applied', created_by=u, answers={},
                                         before={'at': '2026-11-01T10:00:00+00:00',
                                                 'places': {str(pp.pk): {'day': None, 'time': None}}},
                                         applied={str(pp.pk): {'day': '2026-11-03', 'time': '14:30'}})
            ok(PL.undoable(past, today=dt.date(2026, 12, 6)) == tp, 'the plan of a trip that ended can be undone')
            for C, url, label in ((A, '/travel/%d/itinerary/' % past.pk, 'computer itinerary'),
                                  (A, '/travel/%d/wish-list/' % past.pk, 'computer Things to do'),
                                  (M, '/travel/m/trip/%d/?tab=itinerary' % past.pk, 'phone')):
                h = C.get(url).content.decode('utf-8')
                ok('data-plan-undo' in h, '%s of a past trip shows Undo plan' % label)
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
