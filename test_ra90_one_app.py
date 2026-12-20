"""test_ra90_one_app.py - RA90, 20 Dec 2026.

The one Alivente phone app: the home screen with a tile per part the person
has, the manifest (scope /, shortcuts by permission), the service worker
(the phone parts' pages only), 30 days signed in on the phone, the grid
back to the home screen in Study, Wellness and Travel, and Travel in sky
blue.

    python test_ra90_one_app.py
"""
import datetime as dt
import json
import os
import sys

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402
from django.utils import timezone  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
PHONE = ('Mozilla/5.0 (Linux; Android 14; SM-S921B) AppleWebKit/537.36 '
         '(KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36')
PERMS = {'study': 'can_access_study_planner', 'wellness': 'can_access_wellness',
         'travel': 'can_access_travel'}


def _user(name, *parts):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123',
                                 first_name=name.title())
    for p in parts:
        u.user_permissions.add(Permission.objects.get(codename=PERMS[p]))
    return User.objects.get(pk=u.pk)


def read(*path):
    with open(os.path.join(ROOT, *path), encoding='utf-8') as fh:
        return fh.read()


class Shell(TestCase):
    def test_manifest_covers_the_whole_site_signed_out(self):
        r = self.client.get('/app/manifest.webmanifest')
        self.assertEqual(r.status_code, 200)
        m = json.loads(r.content)
        self.assertEqual((m['id'], m['scope'], m['start_url']),
                         ('/app/', '/', '/app/?source=app'))
        self.assertEqual(m['short_name'], 'Alivente')
        self.assertEqual(m['shortcuts'], [])          # signed out: none

    def test_shortcuts_are_the_parts_this_person_has(self):
        self.client.force_login(_user('erene', 'study', 'wellness'))
        m = json.loads(self.client.get('/app/manifest.webmanifest').content)
        self.assertEqual([s['name'] for s in m['shortcuts']],
                         ['Study', 'Wellness'])
        self.assertEqual(m['shortcuts'][0]['url'],
                         '/study/today/?source=app')

    def test_service_worker_may_look_after_the_whole_site(self):
        r = self.client.get('/app/sw.js')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Service-Worker-Allowed'], '/')
        js = r.content.decode()
        self.assertIn('["/app/", "/study/", "/wellness/", "/travel/m/"]', js)
        # Every other page of the site passes straight through.
        self.assertIn('if (!inApp(url.pathname)) return;', js)
        self.assertIn("if (req.method !== 'GET') return;", js)

    def test_icons_are_public_and_nothing_else_is(self):
        for n in ('icon-192.png', 'icon-512.png', 'icon-maskable-512.png',
                  'apple-touch-icon.png'):
            r = self.client.get('/app/a/' + n)
            self.assertEqual((r.status_code, r['Content-Type']),
                             (200, 'image/png'))
        self.assertEqual(self.client.get('/app/a/settings.py').status_code,
                         404)


class Home(TestCase):
    def test_signed_out_goes_to_sign_in(self):
        r = self.client.get('/app/')
        self.assertEqual(r.status_code, 302)
        self.assertIn('/login/', r['Location'])

    def test_a_tile_for_each_part_in_order(self):
        self.client.force_login(_user('papa', 'travel', 'study', 'wellness'))
        r = self.client.get('/app/')
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        parts = [p for p in ('data-part="study"', 'data-part="wellness"',
                             'data-part="travel"') if p in html]
        self.assertEqual(len(parts), 3)
        self.assertLess(html.index('data-part="study"'),
                        html.index('data-part="travel"'))
        self.assertIn('Papa', html)
        self.assertIn('rel="manifest" href="/app/manifest.webmanifest" '
                      'crossorigin="use-credentials"', html)
        self.assertIn("register('/app/sw.js', {scope: '/'})", html)
        self.assertIn('<nav class="h-tiles" aria-label', html)   # three: rows

    def test_one_part_goes_straight_in(self):
        self.client.force_login(_user('alexandra', 'study'))
        r = self.client.get('/app/')
        self.assertEqual((r.status_code, r['Location']),
                         (302, '/study/today/'))

    def test_no_parts_says_so(self):
        self.client.force_login(_user('guest'))
        r = self.client.get('/app/')
        self.assertContains(r, 'Nothing here yet')

    def test_travel_tile_says_when_the_next_trip_is(self):
        from travel.models import Trip
        u = _user('papa', 'travel', 'study')
        today = timezone.localdate()
        Trip.objects.create(owner=u, name='Barcelona',
                            start_date=today + dt.timedelta(days=5),
                            end_date=today + dt.timedelta(days=9))
        self.client.force_login(u)
        self.assertContains(self.client.get('/app/'), 'Barcelona in 5 days')

    def test_wellness_tile_counts_the_habits_left(self):
        from wellness.models import Habit, HabitLog
        u = _user('angy', 'wellness', 'travel')
        today = timezone.localdate()
        a = Habit.objects.create(user=u, name='Walk',
                                 started_on=today - dt.timedelta(days=10))
        Habit.objects.create(user=u, name='Water',
                             started_on=today - dt.timedelta(days=10))
        Habit.objects.create(user=u, name='Read',
                             started_on=today - dt.timedelta(days=10))
        HabitLog.objects.create(habit=a, date=today, done=True)
        self.client.force_login(u)
        self.assertContains(self.client.get('/app/'), '2 habits left today')

    def test_study_tile_names_the_next_item(self):
        from study import calendar as C
        from study.models import ActivityType, Session, StudyProfile, Task
        u = _user('erene', 'study', 'travel')
        prof = StudyProfile.for_user(u)
        tz = C.zone(prof.time_zone)
        now = timezone.now().astimezone(tz)
        t = Task.objects.create(
            user=u, type=ActivityType.objects.filter(user=u).first(),
            title='Pathology', minutes_needed=60,
            complete_by=now.date() + dt.timedelta(days=3))
        start = (now + dt.timedelta(hours=1)).replace(second=0, microsecond=0)
        if start.date() != now.date():
            self.skipTest('too close to midnight to plan a session today')
        Session.objects.create(task=t, start=start, minutes=60)
        self.client.force_login(u)
        self.assertContains(self.client.get('/app/'),
                            'Pathology at %s' % start.strftime('%H:%M'))

    def test_a_broken_line_never_breaks_home(self):
        from hub import parts as P
        u = _user('papa', 'study', 'travel')
        real = P.LINES['travel']
        P.LINES['travel'] = lambda user: 1 / 0
        try:
            self.client.force_login(u)
            r = self.client.get('/app/')
        finally:
            P.LINES['travel'] = real
        self.assertContains(r, 'Trips, bookings and passes')


class PhoneSignIn(TestCase):
    def test_the_home_screen_gives_the_phone_its_30_days(self):
        self.client.force_login(_user('papa', 'study', 'travel'))
        self.client.get('/app/', HTTP_USER_AGENT=PHONE)
        self.assertTrue(self.client.session.get('wl_long'))
        self.assertGreater(self.client.session.get_expiry_age(), 29 * 86400)


class OnePlace(TestCase):
    """Demetri, 20 Dec: the Phone app buttons come off each part; one place,
    on My Profile."""
    def test_my_profile_has_the_card_with_this_persons_parts(self):
        self.client.force_login(_user('erene', 'study', 'wellness'))
        r = self.client.get('/my-profile/')
        self.assertContains(r, 'id="phone-app"')
        self.assertContains(r, 'Alivente on your phone')
        self.assertContains(r, 'alivente.online/app/')
        self.assertContains(r, '<strong>Study</strong> and <strong>Wellness</strong>')
        self.assertContains(r, '<svg')                 # the code to scan

    def test_without_parts_the_card_says_so(self):
        self.client.force_login(_user('guest'))
        self.assertContains(self.client.get('/my-profile/'),
                            'Nothing to put on your phone yet')

    def test_the_parts_lost_their_phone_app_buttons(self):
        self.assertNotIn('Phone app</a>',
                         read('travel', 'templates', 'travel', 'trips.html'))
        self.assertNotIn("study:phone",
                         read('study', 'templates', 'study', '_nav.html'))
        self.client.force_login(_user('papa', 'travel', 'study'))
        self.assertNotContains(self.client.get('/travel/'), 'data-phone-button')


class InEveryPart(TestCase):
    def test_travel_is_sky_blue(self):
        css = read('travel', 'assets', 'travel.css')
        self.assertIn('--tv-teal: #0369A1;', css)
        for old in ('#0F7480', '#0B5A63', '#E3F1F3', '#7CC9D2'):
            self.assertNotIn(old.lower(), css.lower())
        self.assertIn('content="#0369A1"',
                      read('travel', 'templates', 'travel', 'm', 'base.html'))
        from PIL import Image
        im = Image.open(os.path.join(ROOT, 'travel', 'assets',
                                     'icon-192.png')).convert('RGB')
        self.assertEqual(im.getpixel((10, 10)), (3, 105, 161))

    def test_travel_desktop_plan_keeps_its_teal(self):
        b = read('travel', 'templates', 'travel', '_plan_choices.html')
        self.assertIn('var(--tv-teal, #0F7480)', b)
        self.assertNotIn('stroke="var(', b)

    def test_the_grid_back_home_is_in_each_part(self):
        self.assertIn('href="/app/"',
                      read('travel', 'templates', 'travel', 'm', '_apps.html'))
        for f in ('today', 'trips', 'check', 'passes'):
            self.assertIn("{% include 'travel/m/_apps.html' %}<h1>",
                          read('travel', 'templates', 'travel', 'm',
                               f + '.html'), f)
        self.assertIn('class="w-icon-btn w-apps" href="/app/"',
                      read('wellness', 'templates', 'wellness', 'base.html'))
        self.assertIn("a.className = 'sp-apps'; a.href = '/app/'",
                      read('study', 'templates', 'study', '_phone.html'))


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
