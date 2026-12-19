"""test_ra87_study_motivation.py - RA87, 19 Dec 2026.

Celebration and motivation (R35, R36, Q43-Q46): the streak, the weekly
ring, badges, the morning line, the celebration after a tick, and the
Sunday email's streak and tasks finished.

    python test_ra87_study_motivation.py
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
from study import motivation as MOT  # noqa: E402
from study import reminders as R  # noqa: E402
from study.models import (ActivityType, Badge, DayOff, Session,  # noqa: E402
                          StudyProfile, Task)

LON = C.zone('Europe/London')


def _user(name='erene'):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123')
    u.user_permissions.add(
        Permission.objects.get(codename='can_access_study_planner'))
    p = StudyProfile.for_user(u)
    p.time_zone = 'Europe/London'
    p.save()
    for d in p.week():
        d.is_on = True
        d.window_start, d.window_end = dt.time(9), dt.time(18)
        d.save()
    return u


def _task(u, code='assignment', need=120, due=None, title='Paper'):
    return Task.objects.create(
        user=u, type=ActivityType.objects.get(user=u, builtin_code=code),
        title=title, minutes_needed=need,
        complete_by=due or (dt.date.today() + dt.timedelta(days=5)))


def _sess(t, day, status='planned', minutes=60, hour=10):
    return Session.objects.create(
        task=t, start=C.aware(day, dt.time(hour), LON), minutes=minutes,
        status=status,
        minutes_logged=minutes if status == 'done' else None)


class Streak(TestCase):
    def setUp(self):
        self.u = _user()
        self.p = self.u.study_profile
        self.t = _task(self.u)
        self.today = dt.date(2027, 1, 15)     # a Friday

    def _n(self):
        return MOT.streak(self.u, self.p, LON, self.today)

    def test_days_in_a_row(self):
        for i in (1, 2, 3):
            _sess(self.t, self.today - dt.timedelta(days=i), 'done')
        self.assertEqual(self._n(), 3)
        _sess(self.t, self.today, 'done', hour=14)
        self.assertEqual(self._n(), 4)

    def test_today_not_ticked_yet_does_not_break_it(self):
        _sess(self.t, self.today - dt.timedelta(days=1), 'done')
        _sess(self.t, self.today, 'planned')
        self.assertEqual(self._n(), 1)

    def test_a_planned_day_with_nothing_done_breaks_it(self):
        _sess(self.t, self.today - dt.timedelta(days=1), 'done')
        _sess(self.t, self.today - dt.timedelta(days=2), 'missed')
        _sess(self.t, self.today - dt.timedelta(days=3), 'done')
        self.assertEqual(self._n(), 1)

    def test_days_off_and_empty_days_are_stepped_over(self):
        _sess(self.t, self.today - dt.timedelta(days=1), 'done')
        # Two days before: a day off with a session that was not done.
        off = self.today - dt.timedelta(days=2)
        DayOff.objects.create(profile=self.p, date=off)
        _sess(self.t, off, 'planned')
        # Three days before: nothing planned at all.
        _sess(self.t, self.today - dt.timedelta(days=4), 'done')
        self.assertEqual(self._n(), 2)

    def test_weekday_switched_off_is_stepped_over(self):
        sat = self.today - dt.timedelta(days=6)       # Saturday 9 Jan
        for w in self.p.days.all():
            if w.weekday == 5:
                w.is_on = False
                w.save()
        _sess(self.t, sat, 'missed')
        for d in (sat + dt.timedelta(days=1), sat - dt.timedelta(days=1)):
            _sess(self.t, d, 'done')
        for i in range(1, 6):     # Thu back to Sun
            _sess(self.t, self.today - dt.timedelta(days=i), 'done', hour=15)
        self.assertEqual(self._n(), 6)   # Thu 14-Sun 10, Saturday skipped, Fri 8


class Ring(TestCase):
    def test_done_against_planned_this_week(self):
        u = _user()
        t = _task(u)
        fri = dt.date(2027, 1, 15)
        _sess(t, dt.date(2027, 1, 11), 'done', 60)
        _sess(t, dt.date(2027, 1, 12), 'planned', 120)
        _sess(t, dt.date(2027, 1, 13), 'short', 60).__class__  # noqa
        s = Session.objects.get(task=t, status='short')
        s.minutes_logged = 30
        s.save()
        _sess(t, dt.date(2027, 1, 18), 'planned', 600)   # next week
        r = MOT.week_ring(u, LON, fri)
        self.assertEqual(r['planned'], 60 + 120 + 30)
        self.assertEqual(r['done'], 90)
        self.assertEqual(r['pct'], 43)

    def test_nothing_planned(self):
        u = _user()
        r = MOT.week_ring(u, LON, dt.date(2027, 1, 15))
        self.assertEqual((r['planned'], r['pct']), (0, 0))


class Badges(TestCase):
    def test_first_task_early_bird_and_exam(self):
        u = _user()
        p = u.study_profile
        today = dt.date(2027, 1, 15)
        t = _task(u, code='assessment', due=today + dt.timedelta(days=3))
        t.status = 'done'
        t.done_at = C.aware(today, dt.time(12), LON)
        t.save()
        new = MOT.award(u, p, LON, today)
        self.assertEqual(set(new), {'first_task', 'early_bird', 'exam_done'})
        self.assertEqual(MOT.award(u, p, LON, today), [])   # once only
        self.assertEqual(Badge.objects.filter(user=u).count(), 3)

    def test_ten_tasks_and_a_seven_day_streak(self):
        u = _user()
        p = u.study_profile
        today = dt.date(2027, 1, 15)
        for i in range(10):
            t = _task(u, title='T%d' % i, due=today)
            t.status = 'done'
            t.done_at = C.aware(today, dt.time(12), LON)
            t.save()
            if i < 7:
                _sess(t, today - dt.timedelta(days=i), 'done')
        new = MOT.award(u, p, LON, today)
        self.assertIn('tasks_10', new)
        self.assertIn('streak_7', new)
        self.assertNotIn('early_bird', new)


class Line(TestCase):
    def test_missed_yesterday_is_a_fresh_start(self):
        u = _user()
        t = _task(u)
        today = dt.date(2027, 1, 15)
        _sess(t, today - dt.timedelta(days=1), 'missed')
        self.assertEqual(MOT.morning_line(u, u.study_profile, LON, today, 0),
                         'Fresh start today.')

    def test_streak_line_never_scolds(self):
        u = _user()
        today = dt.date(2027, 1, 15)
        self.assertIn('days in a row',
                      MOT.morning_line(u, u.study_profile, LON, today, 4))
        for n in range(0, 3):
            line = MOT.morning_line(u, u.study_profile, LON, today, n)
            for word in ('broke', 'lost', 'failed', 'missed'):
                self.assertNotIn(word, line.lower())


class Pages(TestCase):
    def setUp(self):
        self.u = _user()
        self.client.force_login(self.u)
        today = dt.datetime.now(LON).date()
        self.t = _task(self.u, need=120, due=today + dt.timedelta(days=4))
        self.ss = [_sess(self.t, today, hour=h) for h in (9, 11)]

    def _tick(self, s, how='done', ajax=True):
        h = {'HTTP_X_SP_CHEER': '1'} if ajax else {}
        return self.client.post('/study/session/%d/tick/' % s.pk,
                                {'how': how, 'next': '/study/today/'}, **h)

    def test_today_shows_line_streak_ring_and_badges(self):
        r = self.client.get('/study/today/')
        for bit in ('sp-motiv', 'sp-morning-line', 'in a row',
                    'this week', 'First task', 'Early bird', '7-day streak',
                    '10 tasks', 'Exam done'):
            self.assertContains(r, bit)

    def test_a_session_tick_answers_with_a_small_celebration(self):
        r = self._tick(self.ss[0])
        j = r.json()
        self.assertEqual(j['go'], '/study/today/')
        self.assertEqual(j['cheer']['level'], 'session')
        self.assertIn('1 h', j['cheer']['line'])
        self.assertTrue(j['cheer']['sound'])
        self.assertEqual(j['cheer']['streak'], 1)
        # Shown once: not again on the next page.
        r = self.client.get('/study/today/')
        self.assertNotContains(r, 'id="sp-cheer-data"')

    def test_the_last_tick_is_the_big_one_with_a_badge(self):
        self._tick(self.ss[0])
        j = self._tick(self.ss[1]).json()
        self.assertEqual(j['cheer']['level'], 'task')
        self.assertIn('Paper - done, 4 days early!', j['cheer']['line'])
        self.assertIn('First task', [b['name'] for b in j['cheer']['badges']])

    def test_exam_work_is_the_biggest(self):
        self.t.type = ActivityType.objects.get(user=self.u,
                                               builtin_code='assessment')
        self.t.save()
        j = self._tick(self.ss[0], 'finish').json()
        self.assertEqual(j['cheer']['level'], 'exam')

    def test_sound_off_in_settings(self):
        p = self.u.study_profile
        p.sound_on = False
        p.save()
        self.assertFalse(self._tick(self.ss[0]).json()['cheer']['sound'])

    def test_without_the_script_the_next_page_shows_it(self):
        r = self._tick(self.ss[0], ajax=False)
        self.assertEqual(r.status_code, 302)
        r = self.client.get('/study/today/')
        self.assertContains(r, 'id="sp-cheer-data"')
        r = self.client.get('/study/today/')
        self.assertNotContains(r, 'id="sp-cheer-data"')

    def test_untick_has_nothing_to_celebrate(self):
        self._tick(self.ss[0])
        j = self._tick(self.ss[0], 'untick').json()
        self.assertIsNone(j['cheer'])

    def test_the_tag_cannot_be_broken_out_of(self):
        self.t.title = '</script><b>x'
        self.t.save()
        self._tick(self.ss[0], ajax=False)
        r = self.client.get('/study/today/').content.decode()
        data = r.split('id="sp-cheer-data">')[1].split('</script>')[0]
        self.assertIn('\\u003c/script\\u003e', data)
        self.assertIn('</script><b>x', json.loads(data)['sub'])

    def test_every_page_carries_the_celebration_script(self):
        for url in ('/study/today/', '/study/week/', '/study/tasks/',
                    '/study/task/%d/' % self.t.pk, '/study/settings/'):
            self.assertContains(self.client.get(url), 'data-sp-confetti',
                                msg_prefix=url)

    def test_the_check_page_celebrates_too(self):
        y = dt.datetime.now(LON).date() - dt.timedelta(days=1)
        s = _sess(self.t, y, hour=10)
        r = self.client.post('/study/check/', {'s%d' % s.pk: 'done'},
                             HTTP_X_SP_CHEER='1')
        j = r.json()
        self.assertEqual(j['cheer']['level'], 'session')
        self.assertEqual(j['cheer']['sub'], '1 session ticked.')


class Phone(TestCase):
    """Demetri's phone feedback, 19 Dec: the view buttons, Month on the
    phone, dragging on the phone, and a task's sessions."""
    def setUp(self):
        self.u = _user()
        self.client.force_login(self.u)

    def test_month_is_called_list_on_the_phone(self):
        r = self.client.get('/study/', follow=True)
        self.assertContains(r, '<span class="sp-lbl-desk">Month</span>'
                               '<span class="sp-lbl-phone">List</span>',
                            html=False)
        self.assertContains(r, 'class="sp-v-today"')
        for v in ('day', 'week', 'month'):
            self.assertContains(r, 'class="sp-v-%s"' % v)

    def test_slim_pills_and_stacked_sessions_on_the_phone(self):
        css = self.client.get('/study/week/').content.decode()
        self.assertIn('.sp-views .sp-v-today { display: none; }', css)
        self.assertIn('.sp-sess-actions { width: 100%; justify-content: '
                      'flex-end; }', css)
        self.assertIn('-webkit-touch-callout: none', css)

    def test_a_held_press_picks_an_item_up(self):
        js = self.client.get('/study/week/').content.decode()
        self.assertIn("addEventListener('pointercancel'", js)
        self.assertIn('}, 300);', js)
        self.assertIn("addEventListener('contextmenu'", js)
        self.assertIn('{passive: false}', js)


class SundayEmail(TestCase):
    def test_streak_and_tasks_finished(self):
        u = _user()
        p = u.study_profile
        sun = C.aware(dt.date(2027, 1, 17), dt.time(19), LON)
        t = _task(u, due=dt.date(2027, 1, 20))
        t.status = 'done'
        t.done_at = C.aware(dt.date(2027, 1, 14), dt.time(12), LON)
        t.save()
        for i in range(0, 3):
            _sess(t, dt.date(2027, 1, 17) - dt.timedelta(days=i), 'done')
        subject, text, html = R.sunday_email(u, p, sun)
        self.assertIn('finished 1 task', text)
        self.assertIn('3 days in a row', text)
        self.assertIn('3 days in a row', html)


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
