"""test_ra92_passports_phone.py - RA92, 20 Dec 2026.

Passports on the phone in the one Alivente app: the documents by person
with the most urgent renewal on top, Renewals, one document (the number
and the scan only when asked for, never kept), Applied for renewal, the
home tile, and renewal notifications through the shared set-up.

    python test_ra92_passports_phone.py
"""
import datetime as dt
import os
import sys
from unittest import mock

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.core.files.base import ContentFile  # noqa: E402
from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402
from django.utils import timezone  # noqa: E402

from pages.models import HouseholdMember, Passport  # noqa: E402
from pages.workspace import ensure_workspace  # noqa: E402

TODAY = dt.date.today()


def _user(name, *perms):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123')
    for p in perms:
        u.user_permissions.add(Permission.objects.get(codename=p))
    return User.objects.get(pk=u.pk)


def _doc(ws, holder, kind='passport', days=400, status='active', number='AT1234567',
         remind=None, member=None):
    return Passport.objects.create(
        workspace=ws, holder_name=holder, holder=member, document_type=kind,
        document_number=number, country_of_issue='Greece',
        expiry_date=TODAY + dt.timedelta(days=days), status=status,
        remind_months=remind)


class Base(TestCase):
    def setUp(self):
        self.u = _user('papa', 'can_access_passports', 'can_edit_passports')
        self.ws = ensure_workspace(self.u)
        self.client.force_login(self.u)


class Documents(Base):
    def test_by_person_with_the_most_urgent_on_top(self):
        _doc(self.ws, 'Demetri Manias', days=84)
        _doc(self.ws, 'Demetri Manias', kind='id', days=2000)
        _doc(self.ws, 'Erene Mania', days=1500)
        _doc(self.ws, 'Old', status='inactive', days=-30)
        r = self.client.get('/app/passports/')
        self.assertContains(r, '3 documents')
        self.assertContains(r, '1 needs renewing')
        self.assertContains(r, 'Renew Demetri Manias&rsquo;s passport')
        self.assertContains(r, 'in 84 days')
        self.assertContains(r, '84 days')
        self.assertContains(r, 'Inactive (1)')
        html = r.content.decode()
        self.assertLess(html.index('>Demetri Manias<'), html.index('>Erene Mania<'))

    def test_a_household_member_names_the_group(self):
        m = HouseholdMember.objects.create(workspace=self.ws, name='Angy')
        _doc(self.ws, 'Angela M', member=m)
        self.assertContains(self.client.get('/app/passports/'), '>Angy<')

    def test_only_this_workspace(self):
        other = _user('neighbour', 'can_access_passports')
        _doc(ensure_workspace(other), 'Someone Else')
        mine = _doc(self.ws, 'Demetri Manias')
        self.assertNotContains(self.client.get('/app/passports/'), 'Someone Else')
        theirs = Passport.objects.get(holder_name='Someone Else')
        self.assertEqual(self.client.get('/app/passports/%d/' % theirs.pk).status_code, 404)
        self.assertEqual(self.client.get('/app/passports/%d/' % mine.pk).status_code, 200)

    def test_without_the_permission_no_entry(self):
        self.client.force_login(_user('guest'))
        self.assertEqual(self.client.get('/app/passports/').status_code, 403)

    def test_an_earlier_reminder_counts(self):
        _doc(self.ws, 'Demetri Manias', days=250, remind=9)   # 9 months: due
        _doc(self.ws, 'Erene Mania', days=250)                # 6 months: not yet
        r = self.client.get('/app/passports/renewals/')
        html = r.content.decode()
        act = html[html.index('Act now'):html.index('Applied for')]
        self.assertIn('Demetri Manias', act)
        self.assertNotIn('Erene Mania', act)
        self.assertIn('Erene Mania', html[html.index('Coming up'):])


class OneDocument(Base):
    def test_the_number_is_masked_and_fetched_only_when_asked(self):
        d = _doc(self.ws, 'Demetri Manias', number='AT 1234 2741')
        r = self.client.get('/app/passports/%d/' % d.pk)
        self.assertContains(r, '•••• 2741')
        self.assertNotContains(r, 'AT 1234 2741')
        r = self.client.get('/app/passports/%d/number/' % d.pk)
        self.assertEqual(r.json()['number'], 'AT 1234 2741')
        self.assertEqual(r['Cache-Control'], 'no-store, private')

    def test_the_scan_opens_online_only(self):
        d = _doc(self.ws, 'Demetri Manias')
        d.document_file.save('scan.pdf', ContentFile(b'%PDF-1.4 test'), save=True)
        r = self.client.get('/app/passports/%d/' % d.pk)
        self.assertContains(r, 'Opens online only')
        r = self.client.get('/app/passports/%d/scan/' % d.pk)
        self.assertEqual((r.status_code, r['Content-Type']), (200, 'application/pdf'))
        self.assertEqual(r['Cache-Control'], 'no-store, private')
        self.assertEqual(b''.join(r.streaming_content), b'%PDF-1.4 test')
        js = self.client.get('/app/sw.js').content.decode()
        self.assertIn("const NEVER = ['/scan/', '/number/'", js)   # RA93 adds to the list
        d.document_file.delete(save=False)

    def test_applied_for_renewal_and_back(self):
        d = _doc(self.ws, 'Demetri Manias', days=84)
        r = self.client.post('/app/passports/%d/status/' % d.pk, {'to': 'renewal'})
        self.assertEqual(r['Location'], '/app/passports/%d/' % d.pk)
        d.refresh_from_db()
        self.assertEqual(d.status, 'renewal')
        self.assertNotContains(self.client.get('/app/passports/'), 'Renew Demetri')
        self.assertContains(self.client.get('/app/passports/renewals/'), 'Applied for')
        self.client.post('/app/passports/%d/status/' % d.pk, {'to': 'active'})
        d.refresh_from_db()
        self.assertEqual(d.status, 'active')

    def test_changing_needs_the_edit_permission(self):
        d = _doc(self.ws, 'Demetri Manias', days=84)
        viewer = _user('angy', 'can_access_passports')
        viewer.profile.workspace = self.ws
        viewer.profile.save()
        self.client.force_login(viewer)
        self.assertNotContains(self.client.get('/app/passports/'), 'Mark as applied')
        self.assertEqual(self.client.post('/app/passports/%d/status/' % d.pk,
                                          {'to': 'renewal'}).status_code, 403)


class Home(Base):
    def test_the_tile_says_what_needs_renewing(self):
        self.u.user_permissions.add(Permission.objects.get(codename='can_access_travel'))
        self.client.force_login(User.objects.get(pk=self.u.pk))
        _doc(self.ws, 'Demetri Manias', days=84)
        r = self.client.get('/app/')
        self.assertContains(r, 'data-part="passports"')
        self.assertContains(r, 'Demetri Manias\u2019s passport to renew')

    def test_the_notifications_page_has_a_passports_switch(self):
        with mock.patch.dict(os.environ, {'WELLNESS_VAPID_PUBLIC': 'BKey',
                                          'WELLNESS_VAPID_PRIVATE': 'x'}):
            r = self.client.get('/app/notifications/')
        self.assertContains(r, 'data-n-part="passports"')


class Reminders(Base):
    def _run(self, hour=9, day=None):
        from hub import passport_reminders as PR
        now = timezone.make_aware(dt.datetime.combine(day or TODAY, dt.time(hour, 15)))
        sent = []
        with mock.patch('hub.notify.send_to_user',
                        lambda u, part, t, b, url, tag=None: sent.append((u.username, part, b, url)) or 1):
            PR.run(now)
        return sent

    def test_one_per_document_at_its_latest_step_once(self):
        a = _doc(self.ws, 'Demetri Manias', days=84)
        _doc(self.ws, 'Erene Mania', days=20)
        _doc(self.ws, 'Angy', days=5000)
        _doc(self.ws, 'Applied', days=10, status='renewal')
        sent = self._run()
        self.assertEqual(len(sent), 2)
        self.assertTrue(all(s[1] == 'passports' for s in sent))
        self.assertIn('/app/passports/%d/' % a.pk, [s[3] for s in sent])
        self.assertIn('Erene Mania\u2019s passport expires on', ' '.join(s[2] for s in sent))
        self.assertEqual(self._run(), [])             # once

    def test_only_in_the_morning(self):
        _doc(self.ws, 'Demetri Manias', days=20)
        self.assertEqual(self._run(hour=14), [])
        self.assertEqual(len(self._run(hour=8)), 1)

    def test_the_next_step_sends_again(self):
        d = _doc(self.ws, 'Demetri Manias', days=35)
        self.assertEqual(len(self._run()), 1)          # d60
        self.assertEqual(self._run(day=TODAY + dt.timedelta(days=2)), [])
        self.assertEqual(len(self._run(day=TODAY + dt.timedelta(days=6))), 1)   # d30
        self.assertIsNotNone(d)

    def test_steps(self):
        from hub.passport_reminders import step
        self.assertEqual([step(n, 180) for n in (-1, 0, 7, 8, 30, 60, 61, 180, 181)],
                         ['gone', 'd7', 'd7', 'd30', 'd30', 'd60', 'start', 'start', None])


class StudyBackToApp(Base):
    """Demetri, 20 Dec: Study's Back should take him back to the Alivente app."""

    def test_phone_script_runs_after_the_page_and_sends_back_to_app(self):
        u = _user('sbk', 'can_access_study_planner')
        self.client.force_login(u)
        html = self.client.get('/study/month/').content.decode()
        self.assertIn("function forPhone()", html)
        self.assertIn("DOMContentLoaded', forPhone", html)
        self.assertIn('a.action-back[href="/personal/"]', html)
        self.assertIn("b.href = '/app/'", html)


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
