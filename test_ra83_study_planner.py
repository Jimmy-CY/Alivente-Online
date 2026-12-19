"""test_ra83_study_planner.py - RA83, 19 Dec 2026.

Study Planner, stage 3: plannable tasks, the planner and Plan my week.

    python test_ra83_study_planner.py

Runs on the test database Django makes; nothing outside is called.
"""
import datetime as dt
import os
import sys

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402

from study import calendar as C  # noqa: E402
from study import planner as P  # noqa: E402
from study import planning as PL  # noqa: E402
from study.models import (Activity, ActivityType, DayOff,  # noqa: E402
                          Proposal, Session, StudyProfile, Task)

LON = C.zone('Europe/London')
MON = dt.date(2027, 1, 4)          # a Monday


def _user(name, superuser=False):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123',
                                 first_name=name.title())
    if superuser:
        u.is_superuser = u.is_staff = True
        u.save()
    u.user_permissions.add(
        Permission.objects.get(codename='can_access_study_planner'))
    prof = StudyProfile.for_user(u)
    prof.time_zone = 'Europe/London'
    prof.save()
    return u


def _t(u, code):
    return ActivityType.objects.get(user=u, builtin_code=code)


def _task(u, title, need, due, important=False):
    return Task.objects.create(user=u, type=_t(u, 'assignment'), title=title,
                               minutes_needed=need, complete_by=due,
                               important=important)


def _at(d, h, m=0):
    return C.aware(d, dt.time(h, m), LON)


def _run(u, now):
    prop = PL.make_proposal(u, now=now)
    return prop, list(prop.sessions.order_by('start')) if prop else []


class Planner(TestCase):
    def setUp(self):
        self.u = _user('erene')
        self.p = self.u.study_profile
        # Mon-Fri 16:00-20:00 (Demetri's example), weekends off.
        for d in self.p.week():
            d.is_on = d.weekday < 5
            d.window_start, d.window_end = dt.time(16), dt.time(20)
            d.study_minutes = None
            d.save()

    def test_breaks_count_as_time(self):
        self.assertEqual(P.wall(240, self.p), 330)
        self.assertEqual(P.work_in(330, self.p), 240)

    def test_only_inside_windows_and_before_target(self):
        t = _task(self.u, 'Notes', 240, MON + dt.timedelta(days=4))  # Fri
        prop, ss = _run(self.u, _at(MON, 8))
        self.assertTrue(ss)
        self.assertEqual(sum(s.minutes for s in ss), 240)
        for s in ss:
            st = s.start.astimezone(LON)
            self.assertGreaterEqual(st.time(), dt.time(16))
            end = st + dt.timedelta(minutes=P.wall(s.minutes, self.p))
            self.assertLessEqual(end.time(), dt.time(20))
            self.assertLessEqual(st.date(), MON + dt.timedelta(days=3),
                                 'a day early: by Thursday')
        # Spread: one session a day.
        days = [s.start.astimezone(LON).date() for s in ss]
        self.assertEqual(len(days), len(set(days)))
        self.assertFalse(Session.objects.filter(task=t,
                                                proposal__isnull=True))

    def test_around_fixed_items_with_the_break(self):
        Activity.objects.create(
            user=self.u, type=_t(self.u, 'exercise'), title='Netball',
            start=_at(MON, 17).astimezone(dt.timezone.utc),
            duration_min=60, repeat='daily', repeat_count=5)
        _task(self.u, 'Notes', 120, MON + dt.timedelta(days=4))
        prop, ss = _run(self.u, _at(MON, 8))
        for s in ss:
            st = s.start.astimezone(LON)
            end = st + dt.timedelta(minutes=P.wall(s.minutes, self.p))
            # Netball 17:00-18:00, kept clear 16:45-18:15.
            self.assertTrue(end <= _at(st.date(), 16, 45) or
                            st >= _at(st.date(), 18, 15),
                            '%s-%s' % (st, end))

    def test_study_time_cap(self):
        for d in self.p.week():
            d.study_minutes = 60
            d.save()
        _task(self.u, 'Notes', 240, MON + dt.timedelta(days=11))
        prop, ss = _run(self.u, _at(MON, 8))
        per_day = {}
        for s in ss:
            d = s.start.astimezone(LON).date()
            per_day[d] = per_day.get(d, 0) + P.wall(s.minutes, self.p)
        self.assertTrue(all(v <= 60 for v in per_day.values()), per_day)

    def test_day_off_range_skipped(self):
        DayOff.objects.create(profile=self.p, date=MON,
                              end_date=MON + dt.timedelta(days=2))
        _task(self.u, 'Notes', 120, MON + dt.timedelta(days=4))
        prop, ss = _run(self.u, _at(MON, 8))
        self.assertTrue(all(s.start.astimezone(LON).date() >
                            MON + dt.timedelta(days=2) for s in ss))

    def test_no_scrap_under_shortest(self):
        _task(self.u, 'Notes', 250, MON + dt.timedelta(days=4))
        prop, ss = _run(self.u, _at(MON, 8))
        self.assertTrue(all(s.minutes >= 30 for s in ss),
                        [s.minutes for s in ss])
        self.assertEqual(sum(s.minutes for s in ss), 250)

    def test_late_then_short_with_warnings(self):
        # Due Tuesday: aim Monday (one window of 4 h = 2 h 55 of work with
        # hourly breaks), then the due date, then short.
        _task(self.u, 'Big essay', 12 * 60, MON + dt.timedelta(days=1))
        prop, ss = _run(self.u, _at(MON, 8))
        kinds = {w['kind'] for w in prop.warnings}
        self.assertIn('late', kinds)
        self.assertIn('short', kinds)

    def test_important_first_on_equal_dates(self):
        for d in self.p.week():
            d.study_minutes = 60
            d.save()
        _task(self.u, 'Plain', 60, MON + dt.timedelta(days=1))
        _task(self.u, 'Star', 60, MON + dt.timedelta(days=1), True)
        prop, ss = _run(self.u, _at(MON, 8))
        self.assertEqual(ss[0].task.title, 'Star')

    def test_today_only_from_now(self):
        _task(self.u, 'Notes', 60, MON + dt.timedelta(days=4))
        prop, ss = _run(self.u, _at(MON, 18, 5))
        self.assertGreaterEqual(ss[0].start.astimezone(LON), _at(MON, 18, 15))

    def test_accept_puts_it_on_the_calendar_discard_does_not(self):
        t = _task(self.u, 'Notes', 120, MON + dt.timedelta(days=4))
        prop, ss = _run(self.u, _at(MON, 8))
        cal = C.items(self.u, MON, MON + dt.timedelta(days=6), LON)
        self.assertFalse([o for o in cal if o.kind == 'session'])
        PL.discard(prop)
        self.assertFalse(Session.objects.exists())
        prop, ss = _run(self.u, _at(MON, 8))
        PL.accept(prop)
        t.refresh_from_db()
        self.assertEqual(t.status, 'planned')
        cal = C.items(self.u, MON, MON + dt.timedelta(days=6), LON)
        sess = [o for o in cal if o.kind == 'session']
        self.assertEqual(len(sess), len(ss))
        self.assertTrue(sess[0].label.startswith('Session 1 of'))
        self.assertTrue([o for o in cal if o.kind == 'due'])
        self.assertEqual(PL.left_to_place(t), 0)
        self.assertIsNone(PL.make_proposal(self.u, now=_at(MON, 8)))

    def test_accepted_sessions_are_worked_around(self):
        _task(self.u, 'First', 120, MON + dt.timedelta(days=4))
        prop, _ = _run(self.u, _at(MON, 8))
        PL.accept(prop)
        _task(self.u, 'Second', 120, MON + dt.timedelta(days=4))
        prop, ss = _run(self.u, _at(MON, 8))
        mine = [(s.start, s.start + dt.timedelta(
            minutes=P.wall(s.minutes, self.p))) for s in ss]
        old = [(s.start, s.start + dt.timedelta(
            minutes=P.wall(s.minutes, self.p))) for s in
            Session.objects.filter(proposal__isnull=True)]
        for a, b in mine:
            for c, d in old:
                self.assertTrue(b <= c or a >= d)


class Pages(TestCase):
    def setUp(self):
        self.u = _user('erene')
        self.client.login(username='erene', password='pw-x-123')

    def test_add_a_task_then_plan_now(self):
        r = self.client.post('/study/add/', {
            'type': _t(self.u, 'assignment').pk,
            'title': 'Prepare Cancer Lecture Notes', 'need': '240',
            'due': (dt.date.today() + dt.timedelta(days=10)).isoformat(),
            'important': '1', 'back': 'month'})
        t = Task.objects.get(title='Prepare Cancer Lecture Notes')
        self.assertRedirects(r, '/study/task/%d/ready/' % t.pk)
        self.assertTrue(t.important)
        r = self.client.get('/study/task/%d/ready/' % t.pk)
        self.assertContains(r, 'Plan now')
        self.assertContains(r, '5 h 30')
        r = self.client.post('/study/plan/make/', {'task': t.pk})
        self.assertRedirects(r, '/study/plan/')
        r = self.client.get('/study/plan/')
        self.assertContains(r, 'Accept')
        prop = Proposal.objects.get(user=self.u, status='open')
        r = self.client.post('/study/plan/accept/', {'proposal': prop.pk})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Session.objects.filter(
            task=t, proposal__isnull=True).exists())

    def test_tasks_page_and_badge(self):
        _task(self.u, 'Essay', 120, dt.date.today() + dt.timedelta(days=9))
        r = self.client.get('/study/tasks/')
        self.assertContains(r, 'Essay')
        self.assertContains(r, 'not planned')
        r = self.client.get('/study/month/')
        self.assertContains(r, 'sp-count-badge')

    def test_edit_task(self):
        t = _task(self.u, 'Essay', 120, dt.date.today() + dt.timedelta(days=9))
        r = self.client.get('/study/task/%d/' % t.pk)
        self.assertContains(r, 'EDIT TASK')
        self.client.post('/study/task/%d/' % t.pk, {
            'type': t.type_id, 'title': 'Essay v2', 'need': '180',
            'due': t.complete_by.isoformat()})
        t.refresh_from_db()
        self.assertEqual((t.title, t.minutes_needed), ('Essay v2', 180))

    def test_a_fixed_item_still_adds(self):
        self.client.post('/study/add/', {
            'type': _t(self.u, 'lecture').pk, 'title': 'Anatomy',
            'date': '2027-01-04', 'time': '09:00', 'duration': '60',
            'repeat': 'none'})
        self.assertTrue(Activity.objects.filter(title='Anatomy').exists())


class FeedbackRA82(TestCase):
    """Demetri's RA82 feedback, 19 Dec."""

    def setUp(self):
        self.u = _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        self.a = Activity.objects.create(
            user=self.u, type=_t(self.u, 'lecture'), title='Pathology',
            start=_at(MON, 9).astimezone(dt.timezone.utc), duration_min=60,
            repeat='weekly', repeat_days='0', location='LT1')
        self.key = _at(MON + dt.timedelta(days=7), 9).astimezone(
            dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')

    def _save_one(self, **kw):
        data = {'o': self.key, 'scope': 'one', 'type': self.a.type_id,
                'title': 'Pathology', 'date': (MON + dt.timedelta(days=7)
                                               ).isoformat(),
                'time': '09:00', 'duration': '60', 'repeat': 'weekly',
                'repeat_days': ['0'], 'location': 'LT1'}
        data.update(kw)
        return self.client.post('/study/item/%d/' % self.a.pk, data)

    def test_changed_week_still_asks(self):
        # "I then opened again ... it didn't prompt me".
        self._save_one(location='Room 9')
        r = self.client.get('/study/item/%d/?o=%s' % (self.a.pk, self.key))
        self.assertContains(r, 'Just this one')
        self.assertContains(r, 'value="Room 9"')
        self._save_one(location='Room 10', time='10:00')
        occ = {o.start.date(): (o.location, o.start.strftime('%H:%M'))
               for o in C.occurrences(self.u, MON, MON + dt.timedelta(
                   days=20), LON)}
        self.assertEqual(occ[MON + dt.timedelta(days=7)], ('Room 10', '10:00'))
        self.assertEqual(occ[MON], ('LT1', '09:00'))
        self.assertEqual(occ[MON + dt.timedelta(days=14)], ('LT1', '09:00'))
        self.assertEqual(Activity.objects.filter(user=self.u).count(), 1)

    def test_whole_series_change_after_one(self):
        self._save_one(location='Room 9')
        self.client.post('/study/item/%d/' % self.a.pk, {
            'o': self.key, 'scope': 'following', 'type': self.a.type_id,
            'title': 'Pathology B', 'date': (MON + dt.timedelta(days=7)
                                             ).isoformat(),
            'time': '09:00', 'duration': '60', 'repeat': 'weekly',
            'repeat_days': ['0'], 'location': 'LT2'})
        occ = {o.start.date(): (o.title, o.location) for o in C.occurrences(
            self.u, MON, MON + dt.timedelta(days=20), LON)}
        self.assertEqual(occ[MON + dt.timedelta(days=7)], ('Pathology B', 'LT2'))
        self.assertEqual(occ[MON], ('Pathology', 'LT1'))

    def test_day_click_opens_the_day(self):
        r = self.client.get('/study/month/?d=%s' % MON.isoformat())
        self.assertContains(r, '/study/day/?d=%s' % MON.isoformat())

    def test_back_goes_to_the_month(self):
        r = self.client.get('/study/day/?d=%s' % MON.isoformat())
        self.assertContains(r, 'aria-label="Back to the month"')
        self.assertContains(r, 'href="/study/month/?d=%s"' % MON.isoformat())
        r = self.client.get('/study/week/?d=%s' % MON.isoformat())
        self.assertContains(r, 'aria-label="Back to the month"')
        r = self.client.get('/study/month/')
        self.assertContains(r, 'aria-label="Back to Personal"')


class Isolation(TestCase):
    def test_other_persons_task_and_plan(self):
        a = _user('alexandra')
        t = _task(a, 'Secret essay', 120, dt.date.today() +
                  dt.timedelta(days=9))
        prop = PL.make_proposal(a)
        _user('boss', superuser=True)
        self.client.login(username='boss', password='pw-x-123')
        self.assertEqual(self.client.get('/study/task/%d/' % t.pk)
                         .status_code, 404)
        self.assertEqual(self.client.post('/study/plan/accept/', {
            'proposal': prop.pk}).status_code, 404)
        self.client.post('/study/plan/make/', {'task': t.pk})
        self.assertFalse(Proposal.objects.filter(
            user__username='boss').exists())
        self.assertNotContains(self.client.get('/study/tasks/'),
                               'Secret essay')


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
