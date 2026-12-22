"""RB08, 22 Dec 2026 - Demetri's workout feedback: continue a finished
workout (the clock carries on from where it stopped); your own exercise made
inside a workout goes straight into it; change or remove an exercise in a
live workout. Unticked sets are kept at Finish and never counted.
Run: python test_rb08_workout_continue.py"""
import datetime as dt
import os
import sys
import unittest
from decimal import Decimal as D

import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
django.setup()
from django.conf import settings  # noqa
settings.ALLOWED_HOSTS = ['*']
from django.contrib.auth.models import User  # noqa
from django.test import TestCase, Client  # noqa
from django.test.utils import setup_test_environment, get_runner  # noqa
from django.utils import timezone  # noqa

from wellness.models import Exercise, Routine, RoutineItem, WorkoutSession, WorkoutSet  # noqa


class Base(TestCase):
    def setUp(self):
        from django.contrib.auth.models import Permission
        from wellness.models import WellnessProfile
        self.u = User.objects.create_user('w8', password='x')
        perm = Permission.objects.get(codename='can_access_wellness', content_type__app_label='auth')
        self.u.user_permissions.add(perm)
        WellnessProfile.objects.create(user=self.u, onboarded=True)
        self.c = Client()
        self.c.force_login(self.u)
        self.rf = Exercise.objects.create(name='Reverse fly R8', kind='weight', muscle='back', equipment='dumbbell')
        self.df = Exercise.objects.create(name='Dumbbell fly R8', kind='weight', muscle='chest', equipment='dumbbell')
        self.dance = Exercise.objects.create(name='Dance R8', kind='time', muscle='cardio', equipment='bodyweight')
        self.r = Routine.objects.create(user=self.u, name='Test R8')
        RoutineItem.objects.create(routine=self.r, exercise=self.rf, position=0, sets=3, rep_min=8, rep_max=12)
        now = timezone.now()
        self.s = WorkoutSession.objects.create(user=self.u, routine=self.r, name='Test R8', date=timezone.localdate(),
                                               started_at=now - dt.timedelta(minutes=30))
        for n in (1, 2, 3):
            WorkoutSet.objects.create(session=self.s, exercise=self.rf, position=0, set_no=n,
                                      weight=D('10'), reps=11, done=n < 3)

    def get(self, url):
        r = self.c.get(url, follow=True)
        self.assertNotIn(r.status_code, (403, 404, 500), url)
        return r


class Continue(Base):
    def test_finish_keeps_unticked_and_counts_ticked(self):
        self.c.post('/wellness/workouts/%d/finish/' % self.s.pk, {'effort': '6'})
        self.s.refresh_from_db()
        self.assertEqual(self.s.sets.count(), 3)
        r = self.get('/wellness/workouts/%d/' % self.s.pk)
        self.assertEqual(r.context['volume'], 220)            # 2 ticked x 10 kg x 11
        self.assertContains(r, 'Continue this workout')
        self.assertContains(r, '1 set you did not tick is kept')

    def test_continue_resumes_the_clock(self):
        self.c.post('/wellness/workouts/%d/finish/' % self.s.pk, {})
        self.s.refresh_from_db()
        length = self.s.finished_at - self.s.started_at
        self.s.finished_at = self.s.finished_at - dt.timedelta(hours=2)   # finished two hours ago
        self.s.started_at = self.s.started_at - dt.timedelta(hours=2)
        self.s.save()
        start = self.s.started_at
        r = self.c.post('/wellness/workouts/%d/continue/' % self.s.pk)
        self.assertRedirects(r, '/wellness/workouts/%d/live/' % self.s.pk, fetch_redirect_response=False)
        self.s.refresh_from_db()
        self.assertIsNone(self.s.finished_at)
        self.assertEqual(self.s.started_at, start)                     # RB08.1: the start stays put
        r = self.get('/wellness/workouts/%d/live/' % self.s.pk)
        clock_start = dt.datetime.fromtimestamp(r.context['started_ms'] / 1000, tz=dt.timezone.utc)
        elapsed = timezone.now() - clock_start
        self.assertLess(abs((elapsed - length).total_seconds()), 5)   # not the two hours in between
        self.c.post('/wellness/workouts/%d/finish/' % self.s.pk, {})
        self.s.refresh_from_db()
        self.assertLess(abs(self.s.length_seconds() - length.total_seconds()), 5)

    def test_order_and_repair(self):
        from io import StringIO
        from django.core.management import call_command
        # an RB08-style continued workout: dated 3 days ago, start moved to today
        old = WorkoutSession.objects.create(user=self.u, name='Old R8', date=timezone.localdate() - dt.timedelta(days=3),
                                            started_at=timezone.now() - dt.timedelta(minutes=40),
                                            finished_at=timezone.now())
        out = StringIO()
        call_command('fix_continued_workouts', stdout=out)
        self.assertIn('Dry run', out.getvalue())
        old.refresh_from_db()
        self.assertEqual(timezone.localtime(old.started_at).date(), timezone.localdate())   # untouched
        call_command('fix_continued_workouts', '--apply', stdout=StringIO())
        old.refresh_from_db()
        self.assertEqual(timezone.localtime(old.started_at).date(), old.date)
        self.assertLess(abs(old.length_seconds() - 40 * 60), 2)
        self.assertEqual(list(WorkoutSession.objects.filter(user=self.u).values_list('name', flat=True)),
                         ['Test R8', 'Old R8'])
        self.get('/wellness/workouts/%d/live/' % self.s.pk)


class OwnExercise(Base):
    def test_made_inside_a_workout_goes_in(self):
        r = self.get('/wellness/workouts/%d/live/' % self.s.pk)
        self.assertContains(r, '+ Your own exercise')
        r = self.c.post('/wellness/workouts/exercises/new/', {
            'name': 'Cable crunch R8', 'kind': 'weight', 'muscle': 'core', 'equipment': 'machine',
            'session': self.s.pk, 'next': '/wellness/workouts/%d/live/' % self.s.pk})
        ex = Exercise.objects.get(name='Cable crunch R8', user=self.u)
        self.assertTrue(self.s.sets.filter(exercise=ex).exists())
        self.assertIn('/wellness/workouts/%d/live/' % self.s.pk, r['Location'])


class ChangeRemove(Base):
    def test_change_keeping_sets_and_routine(self):
        old = WorkoutSession.objects.create(user=self.u, name='Before', date=timezone.localdate() - dt.timedelta(days=7),
                                            started_at=timezone.now() - dt.timedelta(days=7),
                                            finished_at=timezone.now() - dt.timedelta(days=7))
        WorkoutSet.objects.create(session=old, exercise=self.df, set_no=1, weight=D('8'), reps=10, done=True)
        self.get('/wellness/workouts/%d/exercise/%d/change/' % (self.s.pk, self.rf.pk))
        self.c.post('/wellness/workouts/%d/exercise/%d/change/' % (self.s.pk, self.rf.pk),
                    {'exercise': self.df.pk, 'keep': 'yes', 'routine': 'yes'})
        self.assertEqual(self.s.sets.filter(exercise=self.df).count(), 3)
        self.assertEqual(list(self.s.sets.filter(exercise=self.df).values_list('weight', 'reps', 'done')),
                         [(D('10.00'), 11, True), (D('10.00'), 11, True), (D('10.00'), 11, False)])
        self.assertTrue(self.r.items.filter(exercise=self.df).exists())
        # 10 kg beats last week's 8 kg at dumbbell fly: a record now
        self.assertTrue(self.s.sets.get(exercise=self.df, set_no=1).is_pr)
        self.assertFalse(self.s.sets.get(exercise=self.df, set_no=2).is_pr)

    def test_change_to_another_kind_starts_fresh(self):
        self.c.post('/wellness/workouts/%d/exercise/%d/change/' % (self.s.pk, self.rf.pk),
                    {'exercise': self.dance.pk, 'keep': 'yes'})
        sets = list(self.s.sets.filter(exercise=self.dance))
        self.assertEqual(len(sets), 3)
        self.assertTrue(all(x.weight is None and not x.done for x in sets))
        self.assertTrue(self.r.items.filter(exercise=self.rf).exists())   # routine left alone

    def test_remove(self):
        self.c.post('/wellness/workouts/%d/exercise/%d/remove/' % (self.s.pk, self.rf.pk), {})
        self.assertFalse(self.s.sets.exists())
        self.assertTrue(self.r.items.filter(exercise=self.rf).exists())
        self.s.sets.create(exercise=self.rf, position=0, set_no=1)
        self.c.post('/wellness/workouts/%d/exercise/%d/remove/' % (self.s.pk, self.rf.pk), {'routine': 'yes'})
        self.assertFalse(self.r.items.filter(exercise=self.rf).exists())

    def test_live_page_offers_both(self):
        r = self.get('/wellness/workouts/%d/live/' % self.s.pk)
        self.assertContains(r, 'Change exercise')
        self.assertContains(r, 'Remove from this workout')
        self.assertContains(r, 'Take it out of the routine too')


if __name__ == '__main__':

    runner = get_runner(settings)(verbosity=1)
    sys.exit(bool(runner.run_tests(['__main__'])))
