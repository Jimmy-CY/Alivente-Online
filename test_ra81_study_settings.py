"""test_ra81_study_settings.py - RA81, 19 Dec 2026.

Study Planner, stage 1 (the module, its permission, the Personal tile and
Settings), and User Administration's Last Used column.

    python test_ra81_study_settings.py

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
from django.utils import timezone  # noqa: E402

from pages.models import ActivityHit  # noqa: E402
from pages.permissions import MODULE_PERMISSIONS  # noqa: E402
from study.models import (ActivityType, Course, DayAllowance,  # noqa: E402
                          DayOff, StudyProfile, Task)
from study import views as V  # noqa: E402


def _user(name, perm=True, superuser=False):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123',
                                 first_name=name.title())
    if superuser:
        u.is_superuser = True
        u.is_staff = True
        u.save()
    if perm:
        u.user_permissions.add(
            Permission.objects.get(codename='can_access_study_planner'))
    return u


class Access(TestCase):
    def test_permission_listed_once(self):
        codes = [m['codename'] for m in MODULE_PERMISSIONS]
        self.assertEqual(codes.count('can_access_study_planner'), 1)
        self.assertTrue(Permission.objects.filter(
            codename='can_access_study_planner').exists())

    def test_without_permission_refused(self):
        _user('nope', perm=False)
        self.client.login(username='nope', password='pw-x-123')
        r = self.client.get('/study/settings/')
        self.assertIn(r.status_code, (302, 403))
        self.assertFalse(StudyProfile.objects.exists())

    def test_with_permission_opens(self):
        _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        r = self.client.get('/study/', follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'When can study be planned?')

    def test_personal_tile(self):
        _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        r = self.client.get('/personal/')
        self.assertContains(r, '<h6>Study Planner</h6>')
        self.assertContains(r, 'href="/study/"')

    def test_personal_tile_hidden_without_permission(self):
        u = _user('nope', perm=False)
        u.user_permissions.add(
            Permission.objects.get(codename='can_access_wellness'))
        self.client.login(username='nope', password='pw-x-123')
        r = self.client.get('/personal/')
        self.assertNotContains(r, '<h6>Study Planner</h6>')


class FirstVisit(TestCase):
    def test_defaults_made(self):
        u = _user('erene')
        p = StudyProfile.for_user(u)
        self.assertEqual(p.days.count(), 7)
        self.assertEqual(p.break_between_min, 15)
        self.assertEqual(p.long_break_min, 30)
        self.assertEqual(p.long_break_every_min, 60)
        self.assertEqual(p.shortest_session_min, 30)
        self.assertEqual(p.finish_early_days, 1)
        self.assertFalse(p.sunday_email_on)
        kinds = dict(ActivityType.objects.filter(user=u)
                     .values_list('builtin_code', 'kind'))
        self.assertEqual(kinds['lecture'], 'fixed')
        self.assertEqual(kinds['assignment'], 'plan')
        self.assertEqual(kinds['exam'], 'fixed')
        self.assertEqual(len(kinds), 7)
        # Asked again: nothing doubled.
        StudyProfile.for_user(u)
        self.assertEqual(ActivityType.objects.filter(user=u).count(), 7)
        self.assertEqual(p.days.count(), 7)

    def test_four_hours_take_five_thirty(self):
        u = _user('erene')
        p = StudyProfile.for_user(u)
        self.assertEqual(V.with_breaks(240, p), 330)
        p.long_break_every_min = 120
        self.assertEqual(V.with_breaks(240, p), 270)
        p.long_break_min = 0
        self.assertEqual(V.with_breaks(240, p), 240)
        self.assertEqual(V.hm(330), '5 h 30')


class SaveWeek(TestCase):
    def setUp(self):
        self.u = _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        self.p = StudyProfile.for_user(self.u)

    def _post(self, **extra):
        data = {'time_zone': 'Europe/London', 'break_between': '15',
                'long_break': '30', 'long_every': '60', 'shortest': '30',
                'early': '1', 'remind': '15', 'sound': '1',
                'sunday_email': '0'}
        for d in range(7):
            data.update({'on_%d' % d: '1', 'start_%d' % d: '09:00',
                         'end_%d' % d: '18:00', 'cap_%d' % d: 'whole'})
        data.update(extra)
        return self.client.post('/study/settings/save/', data)

    def test_window_and_study_time_per_day(self):
        # Demetri's example: Monday 16-20, Tuesday 15-22 with 4 h.
        self._post(start_0='16:00', end_0='20:00', start_1='15:00',
                   end_1='22:00', cap_1='240', on_6='0')
        mon = DayAllowance.objects.get(profile=self.p, weekday=0)
        tue = DayAllowance.objects.get(profile=self.p, weekday=1)
        sun = DayAllowance.objects.get(profile=self.p, weekday=6)
        self.assertEqual((mon.window_start, mon.window_end),
                         (dt.time(16), dt.time(20)))
        self.assertIsNone(mon.study_minutes)
        self.assertEqual(mon.usable_minutes, 240)
        self.assertEqual(tue.study_minutes, 240)
        self.assertEqual(tue.usable_minutes, 240)       # 7 h window, 4 h cap
        self.assertFalse(sun.is_on)
        self.assertEqual(sun.usable_minutes, 0)

    def test_backwards_window_refused(self):
        self._post(start_2='18:00', end_2='09:00')
        wed = DayAllowance.objects.get(profile=self.p, weekday=2)
        self.assertEqual(wed.window_start, dt.time(9))
        r = self.client.get('/study/settings/')
        self.assertContains(r, 'Wednesday: the window must end after')

    def test_planner_settings_and_zone(self):
        self._post(break_between='10', shortest='45', early='2',
                   time_zone='America/New_York', sound='0')
        self.p.refresh_from_db()
        self.assertEqual(self.p.break_between_min, 10)
        self.assertEqual(self.p.shortest_session_min, 45)
        self.assertEqual(self.p.finish_early_days, 2)
        self.assertEqual(self.p.time_zone, 'America/New_York')
        self.assertFalse(self.p.sound_on)

    def test_nonsense_kept_out(self):
        self._post(break_between='999', time_zone='Not/AZone', cap_0='17')
        self.p.refresh_from_db()
        self.assertEqual(self.p.break_between_min, 15)
        self.assertEqual(self.p.time_zone, 'Europe/London')
        self.assertIsNone(DayAllowance.objects.get(
            profile=self.p, weekday=0).study_minutes)


def _settings_post(client, **extra):
    """Save settings as the page sends it: the week and the planner
    settings, plus (RA82) any type or course rows given in extra."""
    data = {'time_zone': 'Europe/London', 'break_between': '15',
            'long_break': '30', 'long_every': '60', 'shortest': '30',
            'early': '1', 'remind': '15', 'sound': '1', 'sunday_email': '0'}
    for d in range(7):
        data.update({'on_%d' % d: '1', 'start_%d' % d: '09:00',
                     'end_%d' % d: '18:00', 'cap_%d' % d: 'whole'})
    data.update(extra)
    return client.post('/study/settings/save/', data, follow=True)


def _type_row(t, **kw):
    row = {'present': '1', 'name': t.name, 'kind': t.kind,
           'colour': str(t.colour), 'icon': t.icon,
           'has_deadline': '1' if t.has_deadline else '0', 'shown': '1'}
    row.update(kw)
    return {'t%d_%s' % (t.pk, k): v for k, v in row.items()
            if v is not None}


class TypesAndCourses(TestCase):
    def setUp(self):
        self.u = _user('erene')
        self.client.login(username='erene', password='pw-x-123')
        StudyProfile.for_user(self.u)

    def test_kind_switch_on_a_starting_type(self):
        # RA82 - saved by Save settings, as Demetri pressed it.
        t = ActivityType.objects.get(user=self.u, builtin_code='assessment')
        _settings_post(self.client, **_type_row(
            t, name='In-class test', kind='fixed', colour='7'))
        t.refresh_from_db()
        self.assertEqual((t.name, t.kind, t.colour), ('In-class test',
                                                      'fixed', 7))

    def test_kind_switch_leaves_tasks_alone(self):
        t = ActivityType.objects.get(user=self.u, builtin_code='assignment')
        task = Task.objects.create(user=self.u, type=t, title='Essay',
                                   minutes_needed=120,
                                   complete_by=dt.date(2027, 1, 15))
        r = _settings_post(self.client, **_type_row(t, kind='fixed'))
        self.assertContains(r, 'stay as they are')
        self.assertTrue(Task.objects.filter(pk=task.pk).exists())

    def test_starting_type_deleted_when_unused(self):
        # RA82 - Demetri: starting types can be deleted too.
        t = ActivityType.objects.get(user=self.u, builtin_code='lecture')
        self.client.post('/study/settings/type/%d/delete/' % t.pk)
        self.assertFalse(ActivityType.objects.filter(pk=t.pk).exists())

    def test_type_in_use_not_deleted(self):
        t = ActivityType.objects.get(user=self.u, builtin_code='assignment')
        Task.objects.create(user=self.u, type=t, title='Essay',
                            minutes_needed=60,
                            complete_by=dt.date(2027, 1, 15))
        self.client.post('/study/settings/type/%d/delete/' % t.pk)
        self.assertTrue(ActivityType.objects.filter(pk=t.pk).exists())

    def test_last_type_kept(self):
        types = list(ActivityType.objects.filter(user=self.u))
        for t in types:
            self.client.post('/study/settings/type/%d/delete/' % t.pk)
        self.assertEqual(ActivityType.objects.filter(user=self.u).count(), 1)

    def test_own_type_added_and_deleted(self):
        self.client.post('/study/settings/type/add/', {
            'name': 'Lab', 'kind': 'fixed', 'colour': '5', 'icon': 'fa-flask'})
        t = ActivityType.objects.get(user=self.u, name='Lab')
        self.assertFalse(t.is_builtin)
        self.client.post('/study/settings/type/%d/delete/' % t.pk)
        self.assertFalse(ActivityType.objects.filter(pk=t.pk).exists())

    def test_hide(self):
        t = ActivityType.objects.get(user=self.u, builtin_code='exercise')
        _settings_post(self.client, **_type_row(t, shown=None))
        t.refresh_from_db()
        self.assertTrue(t.hidden)

    def test_page_names_every_type_field_for_save_settings(self):
        # RA82 - every field of a type row belongs to the Save settings
        # form under its own name; one left unnamed would be saved as
        # unticked and hide every type.
        r = self.client.get('/study/settings/')
        html = r.content.decode()
        for t in ActivityType.objects.filter(user=self.u):
            for f in ('present', 'name', 'kind', 'colour', 'icon',
                      'has_deadline', 'shown'):
                self.assertIn('name="t%d_%s"' % (t.pk, f), html,
                              '%s %s' % (t.name, f))
        self.assertNotIn('name="shown" value="1" form="sp-settings-form"',
                         html)

    def test_course_renamed_by_save_settings(self):
        c = Course.objects.create(user=self.u, name='Onc', colour=1)
        _settings_post(self.client, **{'c%d_present' % c.pk: '1',
                                       'c%d_name' % c.pk: 'Oncology 201',
                                       'c%d_colour' % c.pk: '4'})
        c.refresh_from_db()
        self.assertEqual((c.name, c.colour), ('Oncology 201', 4))

    def test_courses_and_days_off(self):
        self.client.post('/study/settings/course/add/',
                         {'name': 'Oncology 201', 'colour': '4'})
        self.client.post('/study/settings/course/add/',
                         {'name': 'oncology 201', 'colour': '4'})
        self.assertEqual(Course.objects.filter(user=self.u).count(), 1)
        day = (timezone.localdate() + dt.timedelta(days=10)).isoformat()
        self.client.post('/study/settings/day-off/add/',
                         {'date': day, 'note': 'Home'})
        r = self.client.get('/study/settings/')
        self.assertContains(r, 'Oncology 201')
        # RA86 - days off have their own page.
        self.assertContains(self.client.get('/study/days-off/'), 'Home')


class Isolation(TestCase):
    """R16 - nobody reaches anyone else's rows, a superuser included."""

    def test_other_persons_rows_are_404(self):
        a = _user('alexandra')
        StudyProfile.for_user(a)
        c = Course.objects.create(user=a, name='Anatomy')
        t = ActivityType.objects.filter(user=a).first()
        off = DayOff.objects.create(profile=a.study_profile,
                                    date=dt.date(2027, 2, 1))
        _user('boss', superuser=True)
        self.client.login(username='boss', password='pw-x-123')
        self.assertEqual(self.client.post(
            '/study/settings/course/%d/delete/' % c.pk).status_code, 404)
        _settings_post(self.client, **_type_row(t, name='Hacked'))
        t.refresh_from_db()
        self.assertNotEqual(t.name, 'Hacked')
        self.assertEqual(self.client.post(
            '/study/settings/day-off/%d/delete/' % off.pk).status_code, 404)
        r = self.client.get('/study/settings/')
        self.assertNotContains(r, 'Anatomy')
        self.assertTrue(Course.objects.filter(pk=c.pk).exists())


class LastUsed(TestCase):
    """User Administration: Last Sign-in beside Last Used (Demetri, 19 Dec:
    Erene signed in on 4 Dec, used Wellness on the 18th)."""

    def test_last_used_shows_the_later_visit(self):
        boss = _user('boss', superuser=True)
        boss.user_permissions.add(Permission.objects.get(
            codename='can_access_administration'))
        erene = _user('erene')
        erene.last_login = timezone.make_aware(dt.datetime(2026, 12, 4, 17, 16))
        erene.save()
        at = timezone.make_aware(dt.datetime(2026, 12, 18, 13, 25))
        ActivityHit.objects.create(user=erene, at=at, day=at.date(),
                                   module='wellness')
        self.client.login(username='boss', password='pw-x-123')
        r = self.client.get('/user-administration/')
        self.assertContains(r, 'Last Sign-in')
        self.assertContains(r, 'Last Used')
        self.assertContains(r, '04 Dec 2026')
        self.assertContains(r, '18 Dec 2026')
        self.assertContains(r, 'Wellness')

    def test_no_visits(self):
        boss = _user('boss', superuser=True)
        boss.user_permissions.add(Permission.objects.get(
            codename='can_access_administration'))
        self.client.login(username='boss', password='pw-x-123')
        r = self.client.get('/user-administration/')
        self.assertContains(r, 'Not yet')


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
