"""test_ra95_celebrations_more.py - RA95, 20 Dec 2026.

Celebrations on the phone, part two: the greeting (Greek and English from
Claude), gift ideas from Claude, adding a person with the name day from the
built-in list (Demetri: "Built-in list"), Secret Santa with wish lists, and
My gifts grouped by person (Demetri: "Should the gifts not be grouped by
Contact within the various sections?"). Claude is always a fake here.

    python test_ra95_celebrations_more.py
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

from hub import celebrations as CS  # noqa: E402
from hub import namedays as ND  # noqa: E402
from hub.models import SantaWish  # noqa: E402
from pages.models import (CelebrationEvent, Contact, Gift, HouseholdMember,  # noqa: E402
                          SantaExchange, SantaPair, SantaPerson)
from pages.workspace import ensure_workspace  # noqa: E402

TODAY = timezone.localdate()


def _user(name, *perms, email=None):
    u = User.objects.create_user(name, email if email is not None else '%s@example.com' % name, 'pw-x-123')
    for p in perms:
        u.user_permissions.add(Permission.objects.get(codename=p))
    return User.objects.get(pk=u.pk)


class Base(TestCase):
    def setUp(self):
        self.u = _user('papa', 'can_access_celebrations', 'can_edit_celebrations')
        self.ws = ensure_workspace(self.u)
        self.me = HouseholdMember.objects.create(workspace=self.ws, name='Demetri', user=self.u)
        self.client.force_login(self.u)

    def person(self, name, days=5, kind='nameday', phone='99123456', email=''):
        c = Contact.objects.create(workspace=self.ws, name=name, relationship='family',
                                   phone=phone, email=email, created_by=self.u)
        e = CelebrationEvent.objects.create(contact=c, event_type=kind, created_by=self.u,
                                            event_date=(TODAY + dt.timedelta(days=days)).replace(year=1900))
        e.relevant_to.set([self.me])
        return c, e


class NameDays(TestCase):
    def test_orthodox_easter(self):
        self.assertEqual([ND.easter(y) for y in (2024, 2025, 2026, 2027)],
                         [dt.date(2024, 5, 5), dt.date(2025, 4, 20), dt.date(2026, 4, 12), dt.date(2027, 5, 2)])

    def test_names_in_greek_and_latin(self):
        for name, md in [('Demetri Manias', (10, 26)), ('Δημήτρης', (10, 26)), ('Erene', (5, 5)),
                         ('Αλεξάνδρα', (8, 30)), ('ΝΙΚΟΣ', (12, 6)), ('Στέλλα', (11, 26)),
                         ('Kostas & Maria', (5, 21)), ('Angy', (11, 8))]:
            d = ND.for_name(name)
            self.assertEqual((d.month, d.day), md, name)
        self.assertIsNone(ND.for_name('Bob'))
        self.assertIsNone(ND.for_name(''))

    def test_george_moves_after_easter(self):
        g = ND.for_name('Giorgos')
        self.assertEqual(ND.on(g, 2026), dt.date(2026, 4, 23))      # Easter 12 Apr
        self.assertEqual(ND.on(g, 2024), dt.date(2024, 5, 6))       # Easter 5 May -> Monday
        self.assertEqual(ND.on(ND.for_name('Thomas'), 2027), dt.date(2027, 5, 9))


class AddPerson(Base):
    def test_the_form_and_the_lookup(self):
        r = self.client.get('/app/celebrations/add/')
        self.assertContains(r, 'Choose from my contacts')
        j = self.client.get('/app/celebrations/nameday/', {'name': 'Γιάννης'}).json()
        self.assertEqual((j['saint'], j['words']), ('Ιωάννης', '7 January'))
        self.assertEqual(self.client.get('/app/celebrations/nameday/', {'name': 'Bob'}).json(), {})

    def test_add_with_name_day_and_birthday_without_year(self):
        r = self.client.post('/app/celebrations/add/', {
            'name': 'Stella Georgiou', 'relationship': 'friend', 'phone': '99 111222',
            'has_nameday': '1', 'nameday': '2026-11-26', 'birthday': '1990-03-04', 'no_year': '1',
            'who': [str(self.me.pk)], 'notes': 'Likes lilies'})
        c = Contact.objects.get(name='Stella Georgiou')
        self.assertRedirects(r, '/app/celebrations/%d/' % c.pk, fetch_redirect_response=False)
        evs = {e.event_type: e for e in c.celebration_events.all()}
        self.assertEqual(evs['nameday'].event_date, dt.date(1900, 11, 26))
        self.assertEqual(evs['birthday'].event_date, dt.date(1900, 3, 4))
        self.assertEqual(list(evs['nameday'].relevant_to.all()), [self.me])
        self.assertEqual(c.workspace, self.ws)

    def test_an_easter_name_day_says_so(self):
        self.client.post('/app/celebrations/add/', {'name': 'Thomas', 'has_nameday': '1',
                                                    'nameday': '2027-05-09', 'who': []})
        e = CelebrationEvent.objects.get(contact__name='Thomas')
        self.assertIn('Easter', e.notes)

    def test_mistakes(self):
        self.person('Christina')
        r = self.client.post('/app/celebrations/add/', {'name': 'christina', 'has_nameday': '1', 'nameday': ''})
        self.assertContains(r, 'already in Celebrations', status_code=400)
        self.assertContains(r, 'Add a birthday or a name day.', status_code=400)

    def test_needs_edit_rights(self):
        self.client.force_login(_user('viewer', 'can_access_celebrations'))
        self.assertEqual(self.client.get('/app/celebrations/add/').status_code, 403)
        self.assertNotContains(self.client.get('/app/celebrations/people/'), '/app/celebrations/add/')


class Greeting(Base):
    def test_the_page(self):
        c, e = self.person('Christina', email='c@x.com')
        r = self.client.get('/app/celebrations/%d/greeting/' % c.pk)
        self.assertContains(r, 'Χρόνια πολλά!')
        self.assertContains(r, "WA = '35799123456'")
        self.assertContains(r, 'c@x.com')
        self.assertContains(self.client.get('/app/celebrations/%d/' % c.pk), '/greeting/')

    def test_write_in_greek(self):
        c, e = self.person('Christina')
        seen = []
        with mock.patch('pages.views.celebration_gifts.ask_greeting',
                        lambda p, client=None: seen.append(p) or 'Χρόνια πολλά Χριστίνα!'):
            r = self.client.post('/app/celebrations/day/%d/write/' % e.pk, {'lang': 'el'})
        self.assertEqual(r.json()['text'], 'Χρόνια πολλά Χριστίνα!')
        self.assertIn('Language: Greek', seen[0])
        self.assertEqual(r['Cache-Control'], 'no-store, private')

    def test_failure_and_other_workspaces(self):
        c, e = self.person('Christina')
        with mock.patch('pages.views.celebration_gifts.ask_greeting', lambda p, client=None: None):
            self.assertEqual(self.client.post('/app/celebrations/day/%d/write/' % e.pk).status_code, 503)
        self.client.force_login(_user('x', 'can_access_celebrations'))
        self.assertEqual(self.client.post('/app/celebrations/day/%d/write/' % e.pk).status_code, 404)


class Ideas(Base):
    def test_ideas_avoid_past_gifts(self):
        c, e = self.person('Christina')
        Gift.objects.create(owner=self.u, contact=c, contact_name='Christina', year=2025, gift='Candle set')
        sent = {}

        class Fake:
            def __init__(self):
                self.messages = self

            def create(self, **kw):
                sent.update(kw)
                b = mock.Mock(type='tool_use', input={'ideas': [
                    {'idea': 'Silk scarf in deep blue', 'price': 40}, {'idea': '<b>x</b>', 'price': 5}]})
                return mock.Mock(content=[b])
        with mock.patch.object(CS, '_ideas_client', lambda client=None: Fake()):
            r = self.client.post('/app/celebrations/%d/ideas/' % c.pk)
        j = r.json()
        self.assertEqual(j['ideas'], [{'idea': 'Silk scarf in deep blue', 'price': 40}])
        self.assertEqual(j['occasion'], 'nameday')
        self.assertIn('Candle set', sent['messages'][0]['content'])

    def test_no_real_call_from_a_test(self):
        c, e = self.person('Christina')
        self.assertEqual(self.client.post('/app/celebrations/%d/ideas/' % c.pk).status_code, 503)


class Santa(Base):
    def setUp(self):
        super().setUp()
        org = _user('org', 'can_access_celebrations')
        self.ex = SantaExchange.objects.create(owner=org, year=TODAY.year, title='Family',
                                               event_date=TODAY + dt.timedelta(days=5),
                                               budget=30, drawn_at=timezone.now())
        names = [('Papa', 'PAPA@example.com'), ('Erene', 'e@x.com'), ('Angy', 'g@x.com')]
        self.p = [SantaPerson.objects.create(exchange=self.ex, first_name=n, email=m) for n, m in names]
        for i, x in enumerate(self.p):
            SantaPair.objects.create(exchange=self.ex, giver=x, receiver=self.p[(i + 1) % 3])
        SantaWish.objects.create(person=self.p[1], text='Umbrella')
        SantaWish.objects.create(person=self.p[2], text='SECRET-ANGY')

    def test_who_i_buy_for_and_their_list_only(self):
        r = self.client.get('/app/celebrations/santa/')
        self.assertContains(r, 'You are buying for')
        self.assertContains(r, '>Erene<')
        self.assertContains(r, 'Umbrella')
        self.assertNotContains(r, 'SECRET-ANGY')
        self.assertContains(r, '2 of 3 wish lists written')

    def test_save_my_wish_list_only(self):
        self.client.post('/app/celebrations/santa/%d/wish/' % self.p[0].pk, {'text': 'Padel balls'})
        self.assertEqual(SantaWish.objects.get(person=self.p[0]).text, 'Padel balls')
        self.assertEqual(self.client.post('/app/celebrations/santa/%d/wish/' % self.p[1].pk,
                                          {'text': 'hack'}).status_code, 404)
        self.assertEqual(SantaWish.objects.get(person=self.p[1]).text, 'Umbrella')

    def test_not_drawn_not_shown(self):
        self.ex.drawn_at = None
        self.ex.save()
        self.assertContains(self.client.get('/app/celebrations/santa/'), 'No Secret Santa has been drawn for you yet')


class GiftsByPerson(Base):
    def test_grouped_by_person(self):
        c, e = self.person('Christina')
        b, _ = self.person('Anna')
        y = e.get_next_occurrence().year
        for what in ('Scarf', 'Candle'):
            Gift.objects.create(owner=self.u, contact=c, contact_name='Christina', year=y, occasion='nameday', idea=what)
        Gift.objects.create(owner=self.u, contact=b, contact_name='Anna', year=y, occasion='nameday', idea='Book')
        r = self.client.get('/app/celebrations/gifts/')
        html = r.content.decode()
        self.assertEqual(html.count('<strong>Christina</strong>'), 1)
        self.assertContains(r, '2 gifts')
        self.assertLess(html.index('<strong>Anna</strong>'), html.index('<strong>Christina</strong>'))
        self.assertContains(r, '3 to buy soon')


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
