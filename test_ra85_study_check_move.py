"""test_ra85_study_check_move.py - RA85, 19 Dec 2026.

Yesterday's check for sessions not ticked, and drag and drop on the week.

    python test_ra85_study_check_move.py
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
from study import planning as PL  # noqa: E402
from study.models import (Activity, ActivityType, Proposal,  # noqa: E402
                          Session, StudyProfile, Task)

LON = C.zone('Europe/London')


def _user(name, superuser=False):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123')
    if superuser:
        u.is_superuser = u.is_staff = True
        u.save()
    u.user_permissions.add(
        Permission.objects.get(codename='can_access_study_planner'))
    p = StudyProfile.for_user(u)
    p.time_zone = 'Europe/London'
    p.save()
    for d in p.week():
        d.is_on, d.window_start, d.window_end = True, dt.time(9), dt.time(18)
        d.study_minutes = None
        d.save()
    return u


def _type(u, code):
    return ActivityType.objects.get(user=u, builtin_code=code)


def _task(u, need=120, due_days=10):
    return Task.objects.create(
        user=u, type=_type(u, 'assignment'), title='Essay',
        minutes_needed=need,
        complete_by=dt.date.today() + dt.timedelta(days=due_days))


def _session(task, day, h, minutes=60, **kw):
    return Session.objects.create(
        task=task, start=C.aware(day, dt.time(h), LON).astimezone(
            dt.timezone.utc), minutes=minutes, **kw)


class Check(TestCase):
    def setUp(self):
        self.u = _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        self.t = _task(self.u, need=180)
        y = dt.datetime.now(LON).date() - dt.timedelta(days=1)
        self.a = _session(self.t, y, 10)
        self.b = _session(self.t, y, 14)
        self.c = _session(self.t, y - dt.timedelta(days=1), 15)

    def test_first_visit_of_the_day_goes_to_the_check(self):
        r = self.client.get('/study/month/')
        self.assertRedirects(r, '/study/check/')
        r = self.client.get('/study/month/')         # once a day
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'aren&rsquo;t ticked')

    def test_answers(self):
        r = self.client.get('/study/check/')
        self.assertContains(r, 'Fresh start today')
        r = self.client.post('/study/check/', {
            's%d' % self.a.pk: 'done', 's%d' % self.b.pk: 'short',
            'm%d' % self.b.pk: '40', 's%d' % self.c.pk: 'missed'})
        self.assertRedirects(r, '/study/plan/')
        self.t.refresh_from_db()
        self.assertEqual(self.t.minutes_done, 100)
        self.assertEqual(self.t.minutes_needed, 160)
        self.c.refresh_from_db()
        self.assertEqual(self.c.status, 'missed')
        prop = Proposal.objects.get(user=self.u, status='open')
        self.assertEqual(sum(s.minutes for s in prop.sessions.all()), 60)

    def test_nothing_missed_goes_to_today(self):
        r = self.client.post('/study/check/', {
            's%d' % x.pk: 'done' for x in (self.a, self.b, self.c)})
        self.assertRedirects(r, '/study/today/', fetch_redirect_response=False)
        self.t.refresh_from_db()
        self.assertEqual(self.t.status, 'done')


class Move(TestCase):
    def setUp(self):
        self.u = _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        self.day = dt.date.today() + dt.timedelta(days=3)
        self.t = _task(self.u)
        self.s = _session(self.t, self.day, 10)

    def _move(self, **body):
        return json.loads(self.client.post(
            '/study/move/', json.dumps(body),
            content_type='application/json').content)

    def test_session_dry_run_then_move_pins(self):
        when = '%sT07:00' % self.day.isoformat()
        r = self._move(kind='session', id=self.s.pk, start=when)
        self.assertTrue(any('outside the study window' in w
                            for w in r['warnings']))
        self.s.refresh_from_db()
        self.assertFalse(self.s.pinned)              # nothing moved yet
        self._move(kind='session', id=self.s.pk, start=when, commit=1)
        self.s.refresh_from_db()
        self.assertTrue(self.s.pinned)
        self.assertEqual(self.s.start.astimezone(LON).strftime('%H:%M'),
                         '07:00')

    def test_session_onto_another_pushes_it_out(self):
        other = _session(self.t, self.day, 15)
        r = self._move(kind='session', id=self.s.pk,
                       start='%sT15:00' % self.day.isoformat())
        self.assertTrue(any('pushes out' in w for w in r['warnings']))
        r = self._move(kind='session', id=self.s.pk,
                       start='%sT15:00' % self.day.isoformat(), commit=1)
        self.assertEqual(r.get('go'), '/study/plan/')
        prop = Proposal.objects.get(user=self.u, status='open')
        PL.accept(prop)
        self.assertFalse(Session.objects.filter(pk=other.pk).exists())

    def test_repeating_lecture_just_this_one(self):
        a = Activity.objects.create(
            user=self.u, type=_type(self.u, 'lecture'), title='Anatomy',
            start=C.aware(self.day, dt.time(9), LON).astimezone(
                dt.timezone.utc), duration_min=60, repeat='weekly',
            repeat_days=str(self.day.weekday()))
        nxt = self.day + dt.timedelta(days=7)
        key = C.aware(nxt, dt.time(9), LON).astimezone(
            dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        r = self._move(kind='fixed', id=a.pk, o=key,
                       start='%sT12:00' % nxt.isoformat())
        self.assertTrue(r['repeats'])
        self._move(kind='fixed', id=a.pk, o=key,
                   start='%sT12:00' % nxt.isoformat(), commit=1, scope='one')
        occ = {o.start.date(): o.start.strftime('%H:%M') for o in
               C.occurrences(self.u, self.day, nxt + dt.timedelta(days=7),
                             LON)}
        self.assertEqual(occ[nxt], '12:00')
        self.assertEqual(occ[self.day], '09:00')
        self.assertEqual(occ[nxt + dt.timedelta(days=7)], '09:00')

    def test_following_to_another_weekday_moves_the_repeat_day(self):
        # Demetri, 19 Dec: a Saturday lecture dragged to the Monday before,
        # "This and all following" - it must then be on Mondays.
        sat = self.day + dt.timedelta(days=(5 - self.day.weekday()) % 7)
        a = Activity.objects.create(
            user=self.u, type=_type(self.u, 'lecture'), title='Cancer',
            start=C.aware(sat, dt.time(10), LON).astimezone(dt.timezone.utc),
            duration_min=60, repeat='weekly', repeat_days='5')
        nxt = sat + dt.timedelta(days=7)
        mon = nxt - dt.timedelta(days=5)
        key = C.aware(nxt, dt.time(10), LON).astimezone(
            dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        self._move(kind='fixed', id=a.pk, o=key,
                   start='%sT10:00' % mon.isoformat(), commit=1,
                   scope='following')
        days = sorted(o.start.date() for o in C.occurrences(
            self.u, sat, sat + dt.timedelta(days=21), LON))
        self.assertIn(sat, days)                       # earlier one stays
        self.assertIn(mon, days)
        self.assertIn(mon + dt.timedelta(days=7), days)
        self.assertNotIn(nxt, days)
        self.assertNotIn(nxt + dt.timedelta(days=7), days)

    def test_lecture_onto_a_session_offers_a_new_plan(self):
        a = Activity.objects.create(
            user=self.u, type=_type(self.u, 'lecture'), title='Extra',
            start=C.aware(self.day, dt.time(16), LON).astimezone(
                dt.timezone.utc), duration_min=60)
        r = self._move(kind='fixed', id=a.pk,
                       start='%sT10:00' % self.day.isoformat(), commit=1)
        self.assertEqual(r.get('go'), '/study/plan/')

    def test_moved_session_stays_even_over_a_lecture(self):
        Activity.objects.create(
            user=self.u, type=_type(self.u, 'exercise'), title='Gym',
            start=C.aware(self.day, dt.time(16), LON).astimezone(
                dt.timezone.utc), duration_min=90)
        r = self._move(kind='session', id=self.s.pk,
                       start='%sT16:00' % self.day.isoformat(), commit=1)
        self.assertNotIn('go', r)
        self.s.refresh_from_db()
        self.assertEqual(self.s.start.astimezone(LON).strftime('%H:%M'),
                         '16:00')

    def test_week_page_has_drag(self):
        r = self.client.get('/study/week/?d=%s' % self.day.isoformat())
        self.assertContains(r, 'data-drag data-kind="session"')

    def test_others_items_are_404(self):
        other = _user('alexandra')
        t = _task(other)
        s = _session(t, self.day, 10)
        r = self.client.post('/study/move/', json.dumps({
            'kind': 'session', 'id': s.pk,
            'start': '%sT12:00' % self.day.isoformat(), 'commit': 1}),
            content_type='application/json')
        self.assertEqual(r.status_code, 404)


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
