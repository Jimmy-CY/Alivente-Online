"""test_ra94_celebrations_phone.py - RA94, 20 Dec 2026.

Celebrations on the phone in the one Alivente app: Upcoming with where my
gift stands, People, one person (WhatsApp, call, days, my gifts, note),
my gifts (to buy, ideas, bought), the home tile, and reminders a week
before, the day before and on the day through the shared notifications.

    python test_ra94_celebrations_phone.py
"""
import datetime as dt
import os
import sys
from unittest import mock

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402
from django.utils import timezone  # noqa: E402

from hub import celebration_reminders as CR  # noqa: E402
from hub import celebrations as CS  # noqa: E402
from pages.models import CelebrationEvent, Contact, Gift, HouseholdMember  # noqa: E402
from pages.workspace import ensure_workspace  # noqa: E402

TODAY = timezone.localdate()


def _user(name, *perms):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123')
    for p in perms:
        u.user_permissions.add(Permission.objects.get(codename=p))
    return User.objects.get(pk=u.pk)


class Base(TestCase):
    def setUp(self):
        self.u = _user('papa', 'can_access_celebrations')
        self.ws = ensure_workspace(self.u)
        self.me = HouseholdMember.objects.create(workspace=self.ws, name='Demetri', user=self.u)
        self.client.force_login(self.u)

    def person(self, name, days, kind='nameday', phone='', notes='', year=1900, prio='normal',
               rel='family', relevant=True, ws=None, by=None):
        c = Contact.objects.create(workspace=ws or self.ws, name=name, relationship=rel,
                                   phone=phone, notes=notes, created_by=by or self.u)
        d = TODAY + dt.timedelta(days=days)
        e = CelebrationEvent.objects.create(contact=c, event_type=kind, priority=prio,
                                            event_date=d.replace(year=year), created_by=by or self.u)
        if relevant:
            e.relevant_to.set([self.me])
        return c, e


class Upcoming(Base):
    def test_the_next_month_soonest_first_with_my_gift(self):
        c, e = self.person('Christina', 5)
        self.person('Marios', 9, kind='birthday', year=(TODAY + dt.timedelta(days=9)).year - 50)
        self.person('Later', 60)
        nd = TODAY + dt.timedelta(days=5)
        Gift.objects.create(owner=self.u, contact=c, contact_name='Christina', year=nd.year,
                            occasion='nameday', idea='Scarf')
        r = self.client.get('/app/celebrations/')
        self.assertContains(r, '2 in the next three weeks')
        self.assertContains(r, 'This week')
        self.assertContains(r, 'Gift idea')
        self.assertContains(r, 'turns 50')
        self.assertNotContains(r, 'Later')
        html = r.content.decode()
        self.assertLess(html.index('Christina'), html.index('Marios'))

    def test_gift_states(self):
        c, e = self.person('A', 3, prio='high')
        when = e.get_next_occurrence()
        self.assertEqual(CS.gift_state([], e, when, 3), ('No gift yet', 'red'))
        self.assertEqual(CS.gift_state([], e, when, 10)[1], 'grey')
        g = Gift(owner=self.u, contact=c, year=when.year, occasion='nameday', gift='Wine', given=True)
        self.assertEqual(CS.gift_state([g], e, when, 3), ('Gift bought', 'green'))
        old = Gift(owner=self.u, contact=c, year=when.year - 1, occasion='nameday', gift='Wine')
        self.assertEqual(CS.gift_state([old], e, when, 3)[0], 'No gift yet')

    def test_someone_elses_gifts_never_show(self):
        c, e = self.person('Christina', 5)
        other = _user('angy', 'can_access_celebrations')
        Gift.objects.create(owner=other, contact=c, contact_name='Christina',
                            year=e.get_next_occurrence().year, occasion='nameday', idea='Secret')
        r = self.client.get('/app/celebrations/')
        self.assertContains(r, 'No gift yet')
        self.assertNotContains(self.client.get('/app/celebrations/%d/' % c.pk), 'Secret')

    def test_initials(self):
        self.assertEqual(CS.initials('Kostas & Maria'), 'KM')
        self.assertEqual(CS.initials('Christina'), 'CH')
        self.assertEqual(CS.initials(''), '?')

    def test_needs_access(self):
        self.client.force_login(_user('nobody'))
        self.assertEqual(self.client.get('/app/celebrations/').status_code, 403)


class Person(Base):
    def test_one_person(self):
        c, e = self.person('Christina', 5, phone='99 123456', notes='Allergic to lilies.')
        r = self.client.get('/app/celebrations/%d/' % c.pk)
        self.assertContains(r, 'https://wa.me/35799123456')
        self.assertContains(r, 'tel:99123456')
        self.assertContains(r, 'in 5 days')
        self.assertContains(r, 'relevant to Demetri')
        self.assertContains(r, 'Allergic to lilies.')

    def test_no_phone_no_buttons(self):
        c, e = self.person('Manolis', 6)
        r = self.client.get('/app/celebrations/%d/' % c.pk)
        self.assertNotContains(r, 'wa.me')
        self.assertContains(r, 'No phone number yet')

    def test_only_my_workspace(self):
        other = _user('x', 'can_access_celebrations')
        c, e = self.person('Theirs', 5, ws=ensure_workspace(other), by=other, relevant=False)
        self.assertEqual(self.client.get('/app/celebrations/%d/' % c.pk).status_code, 404)

    def test_people_list(self):
        self.person('Zoe', 200)
        self.person('Anna', 5)
        r = self.client.get('/app/celebrations/people/')
        self.assertContains(r, '2 people')
        self.assertContains(r, 'Name day in 5 days')
        html = r.content.decode()
        self.assertLess(html.index('>Anna<'), html.index('>Zoe<'))


class Gifts(Base):
    def test_add_an_idea_then_bought(self):
        c, e = self.person('Christina', 5)
        nxt = '/app/celebrations/%d/' % c.pk
        r = self.client.post('/app/celebrations/gift/', {'action': 'idea', 'contact_id': c.pk,
                             'what': ' Silk  scarf ', 'occasion': 'nameday', 'amount': '40',
                             'year': str(TODAY.year), 'next': nxt})
        self.assertRedirects(r, nxt, fetch_redirect_response=False)
        g = Gift.objects.get()
        self.assertEqual((g.owner, g.idea, str(g.budget), g.given), (self.u, 'Silk scarf', '40.00', False))
        self.client.post('/app/celebrations/gift/', {'action': 'bought', 'gift_id': g.pk})
        g.refresh_from_db()
        self.assertEqual((g.gift, g.given), ('Silk scarf', True))

    def test_cannot_touch_someone_elses_gift(self):
        c, e = self.person('Christina', 5)
        other = _user('angy', 'can_access_celebrations')
        g = Gift.objects.create(owner=other, contact=c, contact_name='C', year=TODAY.year, idea='X')
        self.assertEqual(self.client.post('/app/celebrations/gift/', {'action': 'delete', 'gift_id': g.pk}).status_code, 404)
        self.assertTrue(Gift.objects.filter(pk=g.pk).exists())

    def test_next_stays_in_the_app(self):
        c, e = self.person('Christina', 5)
        r = self.client.post('/app/celebrations/gift/', {'action': 'idea', 'contact_id': c.pk,
                             'what': 'Book', 'next': 'https://evil.example/'})
        self.assertRedirects(r, '/app/celebrations/', fetch_redirect_response=False)

    def test_the_gifts_page(self):
        c, e = self.person('Christina', 5)
        far, _ = self.person('Eleni', 200)
        y = e.get_next_occurrence().year
        Gift.objects.create(owner=self.u, contact=c, contact_name='Christina', year=y, occasion='nameday', idea='Scarf')
        Gift.objects.create(owner=self.u, contact=far, contact_name='Eleni', year=TODAY.year + 1, idea='Pen')
        Gift.objects.create(owner=self.u, contact=c, contact_name='Christina', year=TODAY.year, gift='Wine', cost=20, given=True)
        r = self.client.get('/app/celebrations/gifts/')
        html = r.content.decode()
        self.assertLess(html.index('To buy soon'), html.index('Scarf'))
        self.assertLess(html.index('Ideas for later'), html.index('Pen'))
        self.assertContains(r, 'Spent in %d: &euro;20' % TODAY.year)


class HomeAndReminders(Base):
    def test_tile_and_switch(self):
        self.person('Christina', 5)
        from hub import parts
        t = [x for x in parts.tiles(self.u) if x['key'] == 'celebrations'][0]
        self.assertEqual(t['line'], 'Christina\u2019s name day in 5 days')
        r = self.client.get('/app/')                 # the only part: straight in
        self.assertRedirects(r, '/app/celebrations/', fetch_redirect_response=False)
        from hub import notify as N
        self.assertIn(('celebrations', 'Celebrations', 'auth.can_access_celebrations',
                       'A week before, the day before and on the day'), N.parts_for(self.u))

    def _run(self, day_offset=0, hour=9):
        sent = []
        when = timezone.make_aware(dt.datetime.combine(TODAY, dt.time(hour, 5)))
        with mock.patch('hub.notify.send_to_user',
                        lambda u, part, t, b, url, tag: sent.append((u.username, part, b, url)) or 1):
            CR.run(when)
        return sent

    def test_week_day_and_today_once_each(self):
        c7, _ = self.person('Week', 7)
        c1, _ = self.person('Tomorrow', 1)
        c0, _ = self.person('Today', 0)
        self.person('Other', 3)
        sent = self._run()
        bodies = ' | '.join(s[2] for s in sent)
        self.assertEqual(len(sent), 3)
        self.assertTrue(all(s[1] == 'celebrations' for s in sent))
        self.assertIn('Week\u2019s name day is in a week', bodies)
        self.assertIn('Tomorrow\u2019s name day is tomorrow. No gift yet.', bodies)
        self.assertIn('Today: Today\u2019s name day.', bodies)
        self.assertIn('/app/celebrations/%d/' % c0.pk, [s[3] for s in sent])
        self.assertEqual(self._run(), [])

    def test_respects_the_boxes_relevance_and_hours(self):
        c, e = self.person('Quiet', 1)
        e.notify_one_day = False
        e.save()
        self.person('Nobody', 0, relevant=False)
        self.assertEqual(self._run(), [])
        self.person('Later', 0)
        self.assertEqual(self._run(hour=14), [])


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
