"""test_ra86_study_phone.py - RA86, 19 Dec 2026.

The Study Planner phone app, its reminders and the Sunday email. No push
service and no mail server are called: sending is replaced in the tests.

    python test_ra86_study_phone.py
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

from study import calendar as C  # noqa: E402
from study import phone as PH  # noqa: E402
from study import reminders as R  # noqa: E402
from study.models import (Activity, ActivityType, PushDevice,  # noqa: E402
                          ReminderSent, Session, StudyProfile, Task)

LON = C.zone('Europe/London')
MON = dt.date(2027, 1, 4)


def _user(name):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123')
    u.user_permissions.add(
        Permission.objects.get(codename='can_access_study_planner'))
    p = StudyProfile.for_user(u)
    p.time_zone = 'Europe/London'
    p.save()
    return u


def _dev(u):
    return PushDevice.objects.create(user=u, endpoint='https://push/x',
                                     endpoint_hash='h-%d' % u.pk,
                                     p256dh='k', auth='a')


class Shell(TestCase):
    def test_manifest_and_worker_need_no_sign_in(self):
        r = self.client.get('/study/app/manifest.webmanifest')
        self.assertEqual(r.status_code, 200)
        m = json.loads(r.content)
        self.assertEqual((m['scope'], m['display']), ('/study/', 'standalone'))
        r = self.client.get('/study/app/sw.js')
        self.assertEqual(r['Service-Worker-Allowed'], '/study/')
        self.assertIn(b"addEventListener('push'", r.content)
        self.assertEqual(self.client.get('/study/app/icon-192.png')
                         .status_code, 200)
        self.assertEqual(self.client.get('/study/app/nope.png')
                         .status_code, 404)
        # The pages themselves still need a sign-in.
        self.assertEqual(self.client.get('/study/today/').status_code, 302)

    def test_pages_carry_the_manifest_and_bar(self):
        _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        r = self.client.get('/study/today/')
        self.assertContains(r, 'rel="manifest"')
        self.assertContains(r, 'class="sp-tabbar"')
        self.assertContains(r, "register('/study/app/sw.js'")

    def test_phone_gets_thirty_days(self):
        _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        self.client.get('/study/today/', HTTP_USER_AGENT='Mozilla Android Mobi')
        self.assertGreater(self.client.session.get_expiry_age(), 20 * 86400)

    def test_days_off_page(self):
        _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        r = self.client.get('/study/month/')
        self.assertContains(r, 'href="/study/days-off/"')
        r = self.client.post('/study/settings/day-off/add/', {
            'date': '2027-12-23', 'end_date': '2028-01-02', 'note': 'Xmas'})
        self.assertRedirects(r, '/study/days-off/')
        self.assertContains(self.client.get('/study/days-off/'), 'Xmas')
        self.assertNotContains(self.client.get('/study/settings/'),
                               'name="end_date"')

    def test_phone_page(self):
        _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        r = self.client.get('/study/phone/')
        # RA91, 20 Dec 2026 - notifications are set in one place now: the
        # Alivente app's Notifications page (installing is on My Profile).
        self.assertEqual((r.status_code, r['Location']),
                         (302, '/app/notifications/'))


class Push(TestCase):
    def setUp(self):
        self.u = _user('erene')
        self.client.login(username='erene', password='pw-x-123')

    def test_subscribe_and_unsubscribe(self):
        sub = {'endpoint': 'https://fcm.example/abc',
               'keys': {'p256dh': 'BKEY', 'auth': 'AUTH'}}
        r = self.client.post('/study/push/subscribe/',
                             json.dumps({'subscription': sub}),
                             content_type='application/json')
        self.assertTrue(json.loads(r.content)['ok'])
        self.assertEqual(PushDevice.objects.filter(user=self.u).count(), 1)
        self.client.post('/study/push/unsubscribe/',
                         json.dumps({'endpoint': sub['endpoint']}),
                         content_type='application/json')
        self.assertFalse(PushDevice.objects.exists())

    def test_bad_subscription_refused(self):
        r = self.client.post('/study/push/subscribe/',
                             json.dumps({'subscription': {
                                 'endpoint': 'http://x', 'keys': {}}}),
                             content_type='application/json')
        self.assertFalse(json.loads(r.content)['ok'])


class Reminders(TestCase):
    def setUp(self):
        self.u = _user('erene')
        self.p = self.u.study_profile
        _dev(self.u)
        self.sent = []
        self._real = PH.send_to_user
        PH.send_to_user = lambda u, t, b, url='', tag='': (
            self.sent.append((t, b, url)) or 1)

    def tearDown(self):
        PH.send_to_user = self._real

    def _lecture(self, h, m=0):
        return Activity.objects.create(
            user=self.u, type=ActivityType.objects.get(
                user=self.u, builtin_code='lecture'),
            title='Anatomy', location='LT1',
            start=C.aware(MON, dt.time(h, m), LON), duration_min=60)

    def test_before_a_lecture_once(self):
        self._lecture(11)
        at = C.aware(MON, dt.time(10, 46), LON)
        R.run(at)
        self.assertEqual(len(self.sent), 1)
        self.assertIn('11:00', self.sent[0][1])
        R.run(at + dt.timedelta(minutes=5))
        self.assertEqual(len(self.sent), 1)          # once only

    def test_not_too_early_and_off_means_off(self):
        self._lecture(11)
        R.run(C.aware(MON, dt.time(10, 20), LON))
        self.assertEqual(self.sent, [])
        self.p.remind_before_min = 0
        self.p.save()
        R.run(C.aware(MON, dt.time(10, 46), LON))
        self.assertEqual(self.sent, [])

    def test_before_a_session(self):
        t = Task.objects.create(user=self.u, type=ActivityType.objects.get(
            user=self.u, builtin_code='assignment'), title='Essay',
            minutes_needed=60, complete_by=MON + dt.timedelta(days=3))
        Session.objects.create(task=t, start=C.aware(MON, dt.time(16), LON),
                               minutes=60)
        R.run(C.aware(MON, dt.time(15, 50), LON))
        self.assertEqual(self.sent[0][0], 'Essay')

    def test_morning_note(self):
        t = Task.objects.create(user=self.u, type=ActivityType.objects.get(
            user=self.u, builtin_code='assignment'), title='Essay',
            minutes_needed=60, complete_by=MON + dt.timedelta(days=2))
        R.run(C.aware(MON, dt.time(8), LON))
        self.assertEqual(self.sent[0][0], 'Good morning')
        self.assertIn('not planned', self.sent[0][1])
        R.run(C.aware(MON, dt.time(9), LON))
        self.assertEqual(len(self.sent), 1)
        self.assertTrue(t.pk)

    def test_no_phone_no_push(self):
        PushDevice.objects.all().delete()
        self._lecture(11)
        R.run(C.aware(MON, dt.time(10, 46), LON))
        self.assertEqual(self.sent, [])

    def test_sunday_email(self):
        import wellness.weekly as W
        mails, real = [], W.send
        W.send = lambda to, s, t, h: mails.append((to, s, t)) or True
        try:
            self.p.sunday_email_on = True
            self.p.save()
            self._lecture(11)
            sun = MON - dt.timedelta(days=1)
            R.run(C.aware(sun, dt.time(17), LON))
            self.assertEqual(mails, [])
            R.run(C.aware(sun, dt.time(19), LON))
            R.run(C.aware(sun, dt.time(20), LON))
            self.assertEqual(len(mails), 1)
            self.assertIn('Anatomy', mails[0][2])
            self.assertEqual(mails[0][0], 'erene@example.com')
        finally:
            W.send = real

    def test_sunday_email_off_by_default(self):
        import wellness.weekly as W
        mails, real = [], W.send
        W.send = lambda *a: mails.append(a) or True
        try:
            R.run(C.aware(MON - dt.timedelta(days=1), dt.time(19), LON))
            self.assertEqual(mails, [])
        finally:
            W.send = real

    def test_rides_on_the_wellness_job(self):
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                'wellness', 'management', 'commands',
                                'wellness_reminders.py')).read()
        self.assertIn('from study import reminders as SR', src)
        self.assertFalse(ReminderSent.objects.exists())


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
