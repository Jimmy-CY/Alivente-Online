"""test_ra82_study_calendar.py - RA82, 19 Dec 2026.

Study Planner, stage 2: fixed items with repeats, "just this one" and
"this and all following", and the Today, Day, Week and Month views.

    python test_ra82_study_calendar.py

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
from study.models import (Activity, ActivityException,  # noqa: E402
                          ActivityType, Course, StudyProfile)

LON = C.zone('Europe/London')


def _user(name, superuser=False):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123',
                                 first_name=name.title())
    if superuser:
        u.is_superuser = u.is_staff = True
        u.save()
    u.user_permissions.add(
        Permission.objects.get(codename='can_access_study_planner'))
    StudyProfile.for_user(u)
    return u


def _t(u, code):
    return ActivityType.objects.get(user=u, builtin_code=code)


def _mk(u, code, d, h, m=0, dur=60, **kw):
    return Activity.objects.create(
        user=u, type=_t(u, code), title=kw.pop('title', code.title()),
        start=C.aware(d, dt.time(h, m), LON).astimezone(dt.timezone.utc),
        duration_min=dur, **kw)


def _days(u, a, b):
    return [(o.start.date(), o.start.strftime('%H:%M'))
            for o in C.occurrences(u, a, b, LON)]


class Repeats(TestCase):
    def setUp(self):
        self.u = _user('erene')

    def test_weekly_on_chosen_days_until(self):
        _mk(self.u, 'lecture', dt.date(2027, 1, 4), 9, repeat='weekly',
            repeat_days='0,2', repeat_until=dt.date(2027, 1, 13))
        got = [d for d, _ in _days(self.u, dt.date(2027, 1, 1),
                                   dt.date(2027, 1, 31))]
        self.assertEqual(got, [dt.date(2027, 1, 4), dt.date(2027, 1, 6),
                               dt.date(2027, 1, 11), dt.date(2027, 1, 13)])

    def test_every_two_weeks_count(self):
        _mk(self.u, 'seminar', dt.date(2027, 1, 8), 11, repeat='weeks',
            repeat_interval=2, repeat_days='4', repeat_count=3)
        got = [d for d, _ in _days(self.u, dt.date(2027, 1, 1),
                                   dt.date(2027, 3, 31))]
        self.assertEqual(got, [dt.date(2027, 1, 8), dt.date(2027, 1, 22),
                               dt.date(2027, 2, 5)])

    def test_monthly_skips_missing_day(self):
        _mk(self.u, 'exercise', dt.date(2027, 1, 31), 18, repeat='monthly',
            repeat_count=3)
        got = [d for d, _ in _days(self.u, dt.date(2027, 1, 1),
                                   dt.date(2027, 6, 30))]
        self.assertEqual(got, [dt.date(2027, 1, 31), dt.date(2027, 3, 31),
                               dt.date(2027, 5, 31)])

    def test_daily(self):
        _mk(self.u, 'exercise', dt.date(2027, 1, 1), 7, repeat='daily',
            repeat_count=5)
        self.assertEqual(len(_days(self.u, dt.date(2027, 1, 1),
                                   dt.date(2027, 1, 31))), 5)

    def test_clock_change_keeps_wall_time(self):
        # UK clocks go forward on 28 Mar 2027: the lecture stays at 09:00.
        _mk(self.u, 'lecture', dt.date(2027, 3, 22), 9, repeat='weekly',
            repeat_days='0')
        got = _days(self.u, dt.date(2027, 3, 22), dt.date(2027, 4, 5))
        self.assertEqual([t for _, t in got], ['09:00', '09:00', '09:00'])

    def test_range_only(self):
        _mk(self.u, 'lecture', dt.date(2026, 9, 7), 9, repeat='weekly',
            repeat_days='0')
        got = _days(self.u, dt.date(2027, 1, 4), dt.date(2027, 1, 10))
        self.assertEqual(got, [(dt.date(2027, 1, 4), '09:00')])


class Editing(TestCase):
    def setUp(self):
        self.u = _user('erene')
        self.a = _mk(self.u, 'lecture', dt.date(2027, 1, 4), 9,
                     repeat='weekly', repeat_days='0', title='Anatomy')

    def _key(self, d):
        return C.aware(d, dt.time(9), LON).astimezone(dt.timezone.utc)

    def _range(self):
        return C.occurrences(self.u, dt.date(2027, 1, 1),
                             dt.date(2027, 1, 31), LON)

    def test_just_this_one(self):
        C.edit_one(self.a, self._key(dt.date(2027, 1, 11)), LON,
                   {'title': 'Anatomy (moved)',
                    'start': C.aware(dt.date(2027, 1, 12), dt.time(14),
                                     LON).astimezone(dt.timezone.utc)})
        occ = self._range()
        titles = [(o.start.date(), o.title) for o in occ]
        self.assertIn((dt.date(2027, 1, 12), 'Anatomy (moved)'), titles)
        self.assertNotIn(dt.date(2027, 1, 11), [d for d, _ in titles])
        self.assertIn((dt.date(2027, 1, 18), 'Anatomy'), titles)

    def test_this_and_following(self):
        C.edit_following(self.a, self._key(dt.date(2027, 1, 18)), LON,
                         {'title': 'Anatomy B',
                          'start': self._key(dt.date(2027, 1, 18))})
        occ = [(o.start.date(), o.title) for o in self._range()]
        self.assertEqual(occ, [(dt.date(2027, 1, 4), 'Anatomy'),
                               (dt.date(2027, 1, 11), 'Anatomy'),
                               (dt.date(2027, 1, 18), 'Anatomy B'),
                               (dt.date(2027, 1, 25), 'Anatomy B')])

    def test_following_from_first_is_whole_series(self):
        C.edit_following(self.a, self._key(dt.date(2027, 1, 4)), LON,
                         {'title': 'All of it'})
        self.assertEqual(Activity.objects.filter(user=self.u).count(), 1)
        self.assertEqual({o.title for o in self._range()}, {'All of it'})

    def test_following_keeps_count(self):
        self.a.repeat_count = 4
        self.a.save()
        C.edit_following(self.a, self._key(dt.date(2027, 1, 18)), LON,
                         {'title': 'Later'})
        self.assertEqual(len(self._range()), 4)

    def test_delete_one_and_following(self):
        C.delete_one(self.a, self._key(dt.date(2027, 1, 11)))
        self.assertEqual(len(self._range()), 3)
        C.delete_following(self.a, self._key(dt.date(2027, 1, 25)), LON)
        self.assertEqual([o.start.date() for o in self._range()],
                         [dt.date(2027, 1, 4), dt.date(2027, 1, 18)])

    def test_moved_by_exception(self):
        ActivityException.objects.create(
            activity=self.a, original_start=self._key(dt.date(2027, 1, 11)),
            new_start=C.aware(dt.date(2027, 1, 11), dt.time(15),
                              LON).astimezone(dt.timezone.utc))
        occ = {o.start.date(): o.start.strftime('%H:%M')
               for o in self._range()}
        self.assertEqual(occ[dt.date(2027, 1, 11)], '15:00')


class Pages(TestCase):
    def setUp(self):
        self.u = _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        self.a = _mk(self.u, 'lecture', dt.date(2027, 1, 4), 9,
                     repeat='weekly', repeat_days='0,2', title='Anatomy',
                     location='Room 2.14')
        _mk(self.u, 'exam', dt.date(2027, 1, 21), 10, dur=120,
            title='Anatomy exam')

    def test_views_show_items_in_own_time(self):
        for url in ('/study/month/?d=2027-01-04', '/study/week/?d=2027-01-04',
                    '/study/day/?d=2027-01-04'):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertContains(r, 'Anatomy', msg_prefix=url)
            self.assertContains(r, '09:00', msg_prefix=url)
        self.assertContains(self.client.get('/study/month/?d=2027-01-21'),
                            'sp-mdeadline')
        self.assertEqual(self.client.get('/study/today/').status_code, 200)
        self.assertRedirects(self.client.get('/study/'), '/study/month/')

    def test_new_york_shows_new_york(self):
        p = self.u.study_profile
        p.time_zone = 'America/New_York'
        p.save()
        r = self.client.get('/study/day/?d=2027-01-04')
        self.assertContains(r, '04:00')      # 09:00 London

    def test_add_from_slot_prefills(self):
        r = self.client.get('/study/add/?d=2027-01-12&t=14:30&back=week')
        self.assertContains(r, 'value="2027-01-12"')
        self.assertContains(r, 'value="14:30"')

    def _post(self, **kw):
        data = {'type': _t(self.u, 'seminar').pk, 'title': 'Histology',
                'date': '2027-01-05', 'time': '14:00', 'duration': '90',
                'repeat': 'weekly', 'repeat_days': ['1'], 'ends': 'on',
                'until': '2027-03-30', 'back': 'week'}
        data.update(kw)
        return self.client.post('/study/add/', data)

    def test_add_repeating(self):
        r = self._post()
        self.assertEqual(r.status_code, 302)
        a = Activity.objects.get(title='Histology')
        self.assertEqual((a.repeat, a.repeat_days, a.duration_min),
                         ('weekly', '1', 90))
        self.assertEqual(a.start.astimezone(LON).strftime('%H:%M'), '14:00')

    def test_plannable_refused_for_now(self):
        self._post(type=_t(self.u, 'assignment').pk, title='Essay')
        self.assertFalse(Activity.objects.filter(title='Essay').exists())

    def test_end_before_start_refused(self):
        self._post(until='2026-12-01', title='Backwards')
        self.assertFalse(Activity.objects.filter(title='Backwards').exists())

    def test_edit_just_this_one_through_the_page(self):
        key = C.aware(dt.date(2027, 1, 6), dt.time(9),
                      LON).astimezone(dt.timezone.utc)
        o = key.strftime('%Y%m%dT%H%M%SZ')
        r = self.client.get('/study/item/%d/?o=%s' % (self.a.pk, o))
        self.assertContains(r, 'Just this one')
        self.client.post('/study/item/%d/' % self.a.pk, {
            'o': o, 'scope': 'one', 'type': self.a.type_id,
            'title': 'Anatomy (room change)', 'date': '2027-01-06',
            'time': '09:00', 'duration': '60', 'repeat': 'none',
            'location': 'Room 1.01'})
        occ = {x.start.date(): x.title for x in C.occurrences(
            self.u, dt.date(2027, 1, 4), dt.date(2027, 1, 10), LON)}
        self.assertEqual(occ[dt.date(2027, 1, 6)], 'Anatomy (room change)')
        self.assertEqual(occ[dt.date(2027, 1, 4)], 'Anatomy')

    def test_delete_following_through_the_page(self):
        key = C.aware(dt.date(2027, 1, 13), dt.time(9),
                      LON).astimezone(dt.timezone.utc)
        self.client.post('/study/item/%d/delete/' % self.a.pk, {
            'o': key.strftime('%Y%m%dT%H%M%SZ'), 'scope': 'following'})
        got = [x.start.date() for x in C.occurrences(
            self.u, dt.date(2027, 1, 1), dt.date(2027, 1, 31), LON)
            if x.title == 'Anatomy']
        self.assertEqual(got, [dt.date(2027, 1, 4), dt.date(2027, 1, 6),
                               dt.date(2027, 1, 11)])

    def test_course_filter(self):
        c = Course.objects.create(user=self.u, name='Oncology')
        _mk(self.u, 'seminar', dt.date(2027, 1, 5), 14, course=c,
            title='Onc seminar')
        r = self.client.get('/study/week/?d=2027-01-04&course=%d' % c.pk)
        self.assertContains(r, 'Onc seminar')
        self.assertNotContains(r, '>Anatomy<')


class TimeOff(TestCase):
    """A run of days off, e.g. Christmas (Demetri, 19 Dec)."""

    def setUp(self):
        self.u = _user('erene')
        self.client.login(username='erene', password='pw-x-123')

    def test_range_added_and_shown(self):
        self.client.post('/study/settings/day-off/add/', {
            'date': '2027-12-23', 'end_date': '2028-01-02',
            'note': 'Christmas at home'})
        from study.models import DayOff, days_off
        off = DayOff.objects.get(profile=self.u.study_profile)
        self.assertEqual((off.days, off.note), (11, 'Christmas at home'))
        got = days_off(self.u.study_profile, dt.date(2027, 12, 20),
                       dt.date(2027, 12, 31))
        self.assertEqual(sorted(got)[0], dt.date(2027, 12, 23))
        self.assertEqual(len(got), 9)
        self.assertContains(self.client.get('/study/month/?d=2027-12-01'),
                            'Christmas at home')
        self.assertContains(self.client.get('/study/day/?d=2027-12-25'),
                            'no study planned')
        r = self.client.get('/study/days-off/')       # RA86: own page
        self.assertContains(r, '11 days')

    def test_backwards_range_refused(self):
        self.client.post('/study/settings/day-off/add/', {
            'date': '2027-12-23', 'end_date': '2027-12-20'})
        from study.models import DayOff
        self.assertFalse(DayOff.objects.exists())

    def test_single_day_still_works(self):
        self.client.post('/study/settings/day-off/add/', {
            'date': '2027-02-01', 'end_date': ''})
        from study.models import DayOff
        self.assertIsNone(DayOff.objects.get().end_date)


class Isolation(TestCase):
    def test_someone_elses_item_is_404(self):
        a = _user('alexandra')
        act = _mk(a, 'lecture', dt.date(2027, 1, 4), 9, title='Secret')
        _user('boss', superuser=True)
        self.client.login(username='boss', password='pw-x-123')
        self.assertEqual(self.client.get('/study/item/%d/' % act.pk)
                         .status_code, 404)
        self.assertEqual(self.client.post('/study/item/%d/delete/' % act.pk)
                         .status_code, 404)
        r = self.client.get('/study/month/?d=2027-01-04')
        self.assertNotContains(r, 'Secret')
        self.assertTrue(Activity.objects.filter(pk=act.pk).exists())


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
