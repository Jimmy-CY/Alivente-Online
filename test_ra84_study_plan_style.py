"""test_ra84_study_plan_style.py - RA84, 19 Dec 2026.

Spread over the days, or as soon as possible: a default in Settings and a
choice on each task (Demetri, 19 Dec).

    python test_ra84_study_plan_style.py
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
from study import planning as PL  # noqa: E402
from study.models import ActivityType, StudyProfile, Task  # noqa: E402

LON = C.zone('Europe/London')
MON = dt.date(2027, 1, 4)


def _user(name):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123')
    u.user_permissions.add(
        Permission.objects.get(codename='can_access_study_planner'))
    p = StudyProfile.for_user(u)
    p.time_zone = 'Europe/London'
    p.save()
    for d in p.week():
        d.is_on = d.weekday < 5
        d.window_start, d.window_end = dt.time(9), dt.time(18)
        d.study_minutes = None
        d.save()
    return u


def _task(u, need=180, style=''):
    return Task.objects.create(
        user=u, type=ActivityType.objects.get(user=u, builtin_code='assignment'),
        title='Paper', minutes_needed=need,
        complete_by=MON + dt.timedelta(days=4), plan_style=style)


def _days(u):
    prop = PL.make_proposal(u, now=C.aware(MON, dt.time(8), LON))
    return [s.start.astimezone(LON).date() for s in prop.sessions.all()]


class Style(TestCase):
    def test_spread_is_the_default(self):
        u = _user('erene')
        _task(u)
        days = _days(u)
        self.assertGreater(len(set(days)), 1)
        self.assertEqual(len(days), len(set(days)))

    def test_asap_from_settings(self):
        u = _user('erene')
        p = u.study_profile
        p.plan_style = 'asap'
        p.save()
        _task(u)
        self.assertEqual(set(_days(u)), {MON})

    def test_task_overrides_default(self):
        u = _user('erene')
        _task(u, style='asap')
        self.assertEqual(set(_days(u)), {MON})
        u2 = _user('alexandra')
        p = u2.study_profile
        p.plan_style = 'asap'
        p.save()
        _task(u2, style='spread')
        self.assertGreater(len(set(_days(u2))), 1)

    def test_asap_uses_gaps_around_a_lecture(self):
        from study.models import Activity
        u = _user('erene')
        for d in u.study_profile.week():
            d.window_start, d.window_end = dt.time(9), dt.time(13)
            d.save()
        Activity.objects.create(
            user=u, type=ActivityType.objects.get(user=u, builtin_code='lecture'),
            title='Lecture', start=C.aware(MON, dt.time(11), LON),
            duration_min=60)
        _task(u, need=120, style='asap')
        days = _days(u)
        self.assertEqual(days.count(MON), 2)       # before and after it

    def test_pages(self):
        u = _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        r = self.client.get('/study/settings/')
        self.assertContains(r, 'As soon as possible')
        data = {'time_zone': 'Europe/London', 'break_between': '15',
                'long_break': '30', 'long_every': '60', 'shortest': '30',
                'early': '1', 'remind': '15', 'sound': '1',
                'sunday_email': '0', 'plan_style': 'asap'}
        for d in range(7):
            data.update({'on_%d' % d: '1', 'start_%d' % d: '09:00',
                         'end_%d' % d: '18:00', 'cap_%d' % d: 'whole'})
        self.client.post('/study/settings/save/', data)
        u.study_profile.refresh_from_db()
        self.assertEqual(u.study_profile.plan_style, 'asap')
        r = self.client.get('/study/add/')
        self.assertContains(r, 'My usual way (as soon as possible)')
        self.client.post('/study/add/', {
            'type': ActivityType.objects.get(user=u,
                                             builtin_code='assignment').pk,
            'title': 'Essay', 'need': '120', 'due': '2027-01-15',
            'plan_style': 'spread'})
        self.assertEqual(Task.objects.get(title='Essay').plan_style, 'spread')


class TaskPlan(TestCase):
    """Demetri: a task shows its planned days and times, and its plan can
    be changed completely or a session at a time."""

    def setUp(self):
        self.u = _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        self.t = _task(self.u, need=180)
        PL.accept(PL.make_proposal(self.u, [self.t.pk],
                                   now=C.aware(MON, dt.time(8), LON)))
        from study.models import Session
        self.S = Session

    def test_task_page_lists_sessions_first(self):
        r = self.client.get('/study/task/%d/' % self.t.pk)
        html = r.content.decode()
        self.assertIn('Plan for this task', html)
        self.assertLess(html.index('Plan for this task'),
                        html.index('What is it?'))
        self.assertIn('Re-plan this task', html)

    def test_change_one_session_pins_it(self):
        s = self.S.objects.filter(task=self.t).order_by('start').first()
        r = self.client.post('/study/session/%d/change/' % s.pk, {
            'date': (MON + dt.timedelta(days=1)).isoformat(),
            'time': '07:00', 'minutes': '60'}, follow=True)
        s.refresh_from_db()
        self.assertTrue(s.pinned)
        self.assertEqual(s.start.astimezone(LON).strftime('%H:%M'), '07:00')
        self.assertContains(r, 'outside the study window')

    def test_remove_then_plan_what_is_left(self):
        s = self.S.objects.filter(task=self.t).first()
        self.client.post('/study/session/%d/remove/' % s.pk)
        self.assertGreater(PL.left_to_place(self.t), 0)

    def test_replan_whole_task(self):
        before = set(self.S.objects.filter(task=self.t).values_list(
            'pk', flat=True))
        r = self.client.post('/study/task/%d/replan/' % self.t.pk)
        self.assertRedirects(r, '/study/plan/')
        self.assertFalse(self.S.objects.filter(pk__in=before).exists())

    def test_top_up_does_not_double_a_day(self):
        # 3 h became 4 h: the extra hour goes on a day with no session yet.
        self.t.minutes_needed = 240
        self.t.save()
        prop = PL.make_proposal(self.u, [self.t.pk],
                                now=C.aware(MON, dt.time(8), LON))
        old = {s.start.astimezone(LON).date() for s in self.S.objects.filter(
            task=self.t, proposal__isnull=True)}
        new = {s.start.astimezone(LON).date() for s in prop.sessions.all()}
        self.assertFalse(old & new, (old, new))

    def test_others_session_is_404(self):
        other = _user('alexandra')
        t = _task(other)
        PL.accept(PL.make_proposal(other, [t.pk],
                                   now=C.aware(MON, dt.time(8), LON)))
        s = self.S.objects.filter(task=t).first()
        self.assertEqual(self.client.post('/study/session/%d/remove/'
                                          % s.pk).status_code, 404)
        self.assertEqual(self.client.post('/study/task/%d/replan/'
                                          % t.pk).status_code, 404)


class Clash(TestCase):
    """A fixed item added or moved onto planned study: a warning and a new
    plan (Demetri, 19 Dec)."""

    def setUp(self):
        self.u = _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        t = _task(self.u, need=60, style='asap')     # one session
        PL.accept(PL.make_proposal(self.u, [t.pk],
                                   now=C.aware(MON, dt.time(8), LON)))
        from study.models import Session
        self.s = Session.objects.get(task=t)
        self.st = self.s.start.astimezone(LON)

    def _lecture(self, h, m=0):
        return self.client.post('/study/add/', {
            'type': ActivityType.objects.get(user=self.u,
                                             builtin_code='lecture').pk,
            'title': 'New lecture', 'date': self.st.date().isoformat(),
            'time': '%02d:%02d' % (h, m), 'duration': '60', 'repeat': 'none'})

    def test_overlap_gives_a_new_plan(self):
        r = self._lecture(self.st.hour, self.st.minute)
        self.assertRedirects(r, '/study/plan/')
        from study.models import Proposal, Session
        prop = Proposal.objects.get(user=self.u, status='open')
        self.assertTrue(any(w.get('kind') == 'replace' for w in prop.warnings))
        self.assertTrue(Session.objects.filter(pk=self.s.pk).exists())
        PL.accept(prop)
        self.assertFalse(Session.objects.filter(pk=self.s.pk).exists())
        new = Session.objects.filter(task=self.s.task, proposal__isnull=True)
        self.assertEqual(sum(x.minutes for x in new), 60)

    def test_break_counts_as_a_clash(self):
        # A lecture ending 10 min before the session: inside the 15-min break.
        end = self.st - dt.timedelta(minutes=10)
        start = end - dt.timedelta(minutes=60)
        r = self._lecture(start.hour, start.minute)
        self.assertRedirects(r, '/study/plan/')

    def test_no_clash_no_prompt(self):
        r = self._lecture(23, 0)
        self.assertNotEqual(r.url, '/study/plan/')

    def test_discard_keeps_the_session(self):
        self._lecture(self.st.hour, self.st.minute)
        from study.models import Proposal, Session
        PL.discard(Proposal.objects.get(user=self.u, status='open'))
        self.assertTrue(Session.objects.filter(pk=self.s.pk).exists())


class Ticking(TestCase):
    def setUp(self):
        self.u = _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        self.t = _task(self.u, need=180)
        PL.accept(PL.make_proposal(self.u, [self.t.pk],
                                   now=C.aware(MON, dt.time(8), LON)))
        from study.models import Session
        self.ss = list(Session.objects.filter(task=self.t).order_by('start'))

    def _tick(self, s, how='done', **kw):
        kw.update({'how': how})
        return self.client.post('/study/session/%d/tick/' % s.pk, kw)

    def test_done_counts_and_untick_undoes(self):
        self._tick(self.ss[0])
        self.t.refresh_from_db()
        self.assertEqual(self.t.minutes_done, self.ss[0].minutes)
        self._tick(self.ss[0], 'untick')
        self.t.refresh_from_db()
        self.assertEqual(self.t.minutes_done, 0)

    def test_less_time_frees_the_rest(self):
        s = self.ss[0]
        self._tick(s, 'short', minutes=str(s.minutes - 15))
        self.t.refresh_from_db()
        self.assertEqual(self.t.minutes_done, s.minutes - 15)
        self.assertEqual(self.t.minutes_needed, 165)
        self.assertEqual(PL.left_to_place(self.t), 0)

    def test_last_tick_completes_the_task(self):
        for s in self.ss:
            self._tick(s)
        self.t.refresh_from_db()
        self.assertEqual(self.t.status, 'done')

    def test_finished_whole_task(self):
        self._tick(self.ss[0], 'finish')
        self.t.refresh_from_db()
        self.assertEqual(self.t.status, 'done')
        from study.models import Session
        self.assertEqual(Session.objects.filter(task=self.t,
                                                status='planned').count(), 0)
        r = self.client.get('/study/tasks/')
        self.assertContains(r, 'Done')

    def test_tick_from_the_day_view(self):
        d = self.ss[0].start.astimezone(LON).date().isoformat()
        r = self.client.get('/study/day/?d=%s' % d)
        self.assertContains(r, 'sp-tick-btn')
        self._tick(self.ss[0], next='/study/day/?d=%s' % d)
        r = self.client.get('/study/day/?d=%s' % d)
        self.assertContains(r, 'sp-tick-btn is-done')


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
