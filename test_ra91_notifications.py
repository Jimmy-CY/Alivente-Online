"""test_ra91_notifications.py - RA91, 20 Dec 2026.

One notification set-up for the Alivente app: one "allow" per phone, a
switch per part per phone (Demetri: "What if I had all three modules, but
only wanted to be notified from the Study App? This must be possible."),
the old per-app phones used only until the app is on a phone, a tap opens
the right part. No real push is sent: wellness.push.send is replaced.

    python test_ra91_notifications.py
"""
import json
import os
import sys
from unittest import mock

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402

from hub import notify as N  # noqa: E402
from hub.models import AppDevice  # noqa: E402
from wellness import push as WP  # noqa: E402

PERMS = {'study': 'can_access_study_planner', 'wellness': 'can_access_wellness',
         'travel': 'can_access_travel'}
PHONE = ('Mozilla/5.0 (Linux; Android 14; SM-S921B) AppleWebKit/537.36 '
         '(KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36')
KEYS = {'WELLNESS_VAPID_PUBLIC': 'BPublicKeyForTests',
        'WELLNESS_VAPID_PRIVATE': 'private-for-tests'}


def _user(name, *parts):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123')
    for p in parts:
        u.user_permissions.add(Permission.objects.get(codename=PERMS[p]))
    return User.objects.get(pk=u.pk)


def _sub(n=1):
    return {'endpoint': 'https://fcm.googleapis.com/fcm/send/phone-%d' % n,
            'keys': {'p256dh': 'BKey%d' % n, 'auth': 'auth%d' % n}}


def _app(user, n=1, off=()):
    s = _sub(n)
    return AppDevice.objects.create(
        user=user, endpoint=s['endpoint'],
        endpoint_hash=WP.endpoint_hash(s['endpoint']),
        p256dh=s['keys']['p256dh'], auth=s['keys']['auth'],
        parts_off=list(off))


def _old(user, part, n=9):
    if part == 'wellness':
        from wellness.models import PushDevice
    else:
        from study.models import PushDevice
    e = 'https://old.example/%s-%d-%d' % (part, user.pk, n)
    return PushDevice.objects.create(user=user, endpoint=e,
                                     endpoint_hash=WP.endpoint_hash(e),
                                     p256dh='k', auth='a')


class Sent(list):
    def __call__(self, device, title, body, url='/', tag=''):
        self.append((type(device).__name__, device.pk, title, url, tag))
        return True


class Routing(TestCase):
    def setUp(self):
        self.u = _user('papa', 'study', 'wellness', 'travel')

    def test_before_the_app_the_old_phones_still_get_them(self):
        _old(self.u, 'wellness')
        sent = Sent()
        with mock.patch.object(WP, 'send', sent):
            n = WP.send_to_user(self.u, 'Walk', 'Time for a walk')
        self.assertEqual(n, 1)
        self.assertEqual(sent[0][0], 'PushDevice')

    def test_with_the_app_only_its_phones_and_only_switched_on_parts(self):
        _old(self.u, 'wellness')
        _old(self.u, 'study')
        a = _app(self.u, 1)                       # everything on
        b = _app(self.u, 2, off=['wellness'])     # Study only
        sent = Sent()
        with mock.patch.object(WP, 'send', sent):
            WP.send_to_user(self.u, 'Walk', 'Time for a walk')
            from study.phone import send_to_user
            send_to_user(self.u, 'Pathology', 'In 15 minutes')
        wl = [s for s in sent if s[2] == 'Walk']
        st = [s for s in sent if s[2] == 'Pathology']
        self.assertEqual([s[1] for s in wl], [a.pk])          # not b, no old
        self.assertEqual(sorted(s[1] for s in st), sorted([a.pk, b.pk]))
        self.assertTrue(all(s[0] == 'AppDevice' for s in sent))
        self.assertEqual(st[0][3], '/study/today/')            # tap opens Study

    def test_a_phone_with_every_part_off_gets_nothing(self):
        _app(self.u, 1, off=['study', 'wellness'])
        sent = Sent()
        with mock.patch.object(WP, 'send', sent):
            self.assertEqual(WP.send_to_user(self.u, 'Walk', 'x'), 0)
        self.assertEqual(sent, [])


class Page(TestCase):
    def setUp(self):
        self.u = _user('erene', 'study', 'wellness')
        self.client.force_login(self.u)

    def _post(self, name, data):
        return self.client.post('/app/push/%s/' % name, json.dumps(data),
                                content_type='application/json',
                                HTTP_USER_AGENT=PHONE)

    def test_the_page_lists_this_persons_parts(self):
        with mock.patch.dict(os.environ, KEYS):
            r = self.client.get('/app/notifications/')
        self.assertContains(r, 'data-n-part="study"')
        self.assertContains(r, 'data-n-part="wellness"')
        self.assertNotContains(r, 'data-n-part="travel"')
        self.assertContains(r, 'Turn on notifications on this phone')
        self.assertContains(r, 'data-key="BPublicKeyForTests"')

    def test_without_the_keys_it_says_so(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('WELLNESS_VAPID_PUBLIC', None)
            r = self.client.get('/app/notifications/')
        self.assertContains(r, 'not switched on for Alivente yet')

    def test_allow_then_switch_study_only(self):
        r = self._post('subscribe', {'subscription': _sub(1)}).json()
        self.assertEqual((r['ok'], r['off']), (True, []))
        self.assertEqual(r['label'], 'Samsung · Chrome')
        ep = _sub(1)['endpoint']
        r = self._post('part', {'endpoint': ep, 'part': 'wellness',
                                'on': False}).json()
        self.assertEqual(r['off'], ['wellness'])
        self.assertEqual(self._post('state', {'endpoint': ep}).json()['off'],
                         ['wellness'])
        r = self._post('part', {'endpoint': ep, 'part': 'wellness',
                                'on': True}).json()
        self.assertEqual(r['off'], [])

    def test_first_switches_follow_the_old_phones(self):
        _old(self.u, 'wellness')                 # had Wellness, never Study
        r = self._post('subscribe', {'subscription': _sub(3)}).json()
        self.assertEqual(r['off'], ['study'])

    def test_resubscribing_keeps_the_switches(self):
        self._post('subscribe', {'subscription': _sub(1)})
        ep = _sub(1)['endpoint']
        self._post('part', {'endpoint': ep, 'part': 'study', 'on': False})
        r = self._post('subscribe', {'subscription': _sub(1)}).json()
        self.assertEqual(r['off'], ['study'])

    def test_bad_subscriptions_and_unknown_parts_are_refused(self):
        self.assertEqual(self._post('subscribe', {'subscription': {
            'endpoint': 'http://x', 'keys': {}}}).status_code, 400)
        self._post('subscribe', {'subscription': _sub(1)})
        self.assertEqual(self._post('part', {
            'endpoint': _sub(1)['endpoint'], 'part': 'passports',
            'on': False}).status_code, 400)

    def test_switches_on_someone_elses_phone_are_refused(self):
        other = _user('alexandra', 'study')
        _app(other, 5)
        self.assertEqual(self._post('part', {
            'endpoint': _sub(5)['endpoint'], 'part': 'study',
            'on': False}).status_code, 400)

    def test_stop_this_phone_or_another_of_mine_only(self):
        mine = _app(self.u, 1)
        other = _app(_user('angy', 'wellness'), 2)
        r = self.client.post('/app/push/forget/', {'device': other.pk})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(AppDevice.objects.filter(pk=other.pk).exists())
        self.client.post('/app/push/forget/', {'device': mine.pk})
        self.assertFalse(AppDevice.objects.filter(pk=mine.pk).exists())
        _app(self.u, 3)
        self._post('forget', {'endpoint': _sub(3)['endpoint']})
        self.assertFalse(AppDevice.objects.filter(user=self.u).exists())

    def test_send_a_test(self):
        _app(self.u, 1)
        sent = Sent()
        with mock.patch.object(WP, 'send', sent):
            r = self.client.post('/app/push/test/')
        self.assertEqual(r['Location'], '/app/notifications/?tested=1')
        self.assertEqual(sent[0][3], '/app/notifications/')


class Joined(TestCase):
    def test_the_service_worker_shows_and_opens_them(self):
        js = self.client.get('/app/sw.js').content.decode()
        self.assertIn("self.addEventListener('push'", js)
        self.assertIn("self.addEventListener('notificationclick'", js)
        self.assertIn("badge: '/app/a/badge-96.png'", js)
        self.assertEqual(self.client.get('/app/a/badge-96.png').status_code,
                         200)

    def test_every_way_in_leads_to_the_one_page(self):
        u = _user('papa', 'study', 'wellness')
        self.client.force_login(u)
        self.assertContains(self.client.get('/app/'),
                            'href="/app/notifications/" aria-label="Notifications"')
        r = self.client.get('/study/phone/')
        self.assertEqual((r.status_code, r['Location']),
                         (302, '/app/notifications/'))
        self.assertContains(self.client.get('/study/settings/'),
                            'href="/app/notifications/"')
        self.assertContains(self.client.get('/wellness/settings/'),
                            'href="/app/notifications/"')

    def test_my_profile_counts_the_phones(self):
        u = _user('papa', 'study')
        _app(u, 1)
        _app(u, 2)
        self.client.force_login(u)
        self.assertContains(self.client.get('/my-profile/'),
                            '2 phones have them on now.')


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
