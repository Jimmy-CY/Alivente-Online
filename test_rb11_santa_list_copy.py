"""test_rb11_santa_list_copy.py - RB10 and RB11, 26 Dec 2026.

RB10 - the big reveal email: no Spend, When or Where, and no second line
saying who your Santa was (Demetri: "this line duplicates with the other").
RB11 - Secret Santa opens on a table of every Secret Santa, his own and the
household's ("a page the shows a table with all the Secret Santa's,
historical and current"); Who drew whom, by year, only for what has been
revealed; and Copy ("copy an old secret santa, with it's people and
exclusions in order to create a new one"). No email leaves: Django's test
mail box only.

    python test_rb11_santa_list_copy.py
"""
import datetime as dt
import importlib
import os
import sys

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.core import mail  # noqa: E402
from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402
from django.utils import timezone  # noqa: E402

from pages import santa as SS  # noqa: E402
from pages.models import (SantaExchange, SantaExclusion, SantaPair, SantaPerson,  # noqa: E402
                          UserProfile)
from pages.workspace import ensure_workspace  # noqa: E402

URL = '/celebrations/secret-santa/'
SAVE = URL + 'save/'
HIST = URL + 'history/'


def _user(name, email=None):
    u = User.objects.create_user(name, email or '%s@example.com' % name, 'pw-x-123', first_name=name.title())
    u.user_permissions.add(Permission.objects.get(codename='can_access_celebrations'))
    return User.objects.get(pk=u.pk)


class Base(TestCase):
    def setUp(self):
        self.u = _user('papa', 'demetri@example.com')
        self.ws = ensure_workspace(self.u)
        self.angy = _user('angy')
        UserProfile.objects.update_or_create(user=self.angy, defaults={'workspace': self.ws})
        self.stranger = _user('bob')
        ensure_workspace(self.stranger)
        self.client.force_login(self.u)

    def event(self, owner, title, year, when=None, names=('Demetri', 'Angy', 'Alexandra', 'Erene'),
              **kw):
        e = SantaExchange.objects.create(owner=owner, year=year, title=title, budget=30, rules='Wrap it',
                                         event_date=when, event_time=dt.time(19, 30) if when else None,
                                         place='Home' if when else '', details_later=when is None, **kw)
        for n in names:
            SantaPerson.objects.create(exchange=e, first_name=n, surname='Manias',
                                       email='%s@example.com' % n.lower())
        return e

    def draw(self, e, shift=1):
        ps = list(e.people.order_by('first_name'))
        for i, p in enumerate(ps):
            SantaPair.objects.create(exchange=e, giver=p, receiver=ps[(i + shift) % len(ps)])
        e.drawn_at = timezone.now()
        e.save()
        return ps


class RevealEmail(Base):
    def test_no_details_and_no_second_line(self):
        e = self.event(self.u, 'Christmas 2026', 2026, dt.date(2026, 12, 24))
        p = e.people.first()
        _s, text, html = SS.message(e, 'reveal', p, 'Angy')
        for word in ('Spend', 'When', 'Where', 'your Secret Santa was'):
            self.assertNotIn(word + ':', text)
        self.assertNotIn('€30', html)
        self.assertIn('Angy', html)
        _s, text, html = SS.message(e, 'draw', p, 'Angy')     # the draw email keeps them
        self.assertIn('€30', html)


class List(Base):
    def test_every_one_newest_first(self):
        old = self.event(self.u, 'Christmas 2025 - Family', 2025, dt.date(2025, 12, 24))
        self.draw(old)
        old.reveal_sent_at = timezone.now()
        old.save()
        new = self.event(self.u, 'Christmas 2026 - Family', 2026, dt.date(2026, 12, 24))
        hers = self.event(self.angy, 'Easter 2027', 2027, None, occasion='other', occasion_name='Easter')
        self.event(self.stranger, 'Not ours', 2026, dt.date(2026, 12, 1))
        r = self.client.get(URL + '?from=dashboard')
        self.assertTemplateUsed(r, 'secret_santa_list.html')
        html = r.content.decode()
        self.assertNotIn('Not ours', html)
        self.assertLess(html.index('Easter 2027'), html.index('Christmas 2026 - Family'))
        self.assertLess(html.index('Christmas 2026 - Family'), html.index('Christmas 2025 - Family'))
        self.assertContains(r, 'Big reveal sent')
        self.assertContains(r, 'Being set up')
        self.assertContains(r, 'Date to confirm')
        self.assertContains(r, '>Angy<')
        self.assertContains(r, 'href="?ex=%d"' % new.pk)
        self.assertContains(r, 'data-ss-copy="%d"' % hers.pk)
        self.assertContains(r, 'data-title="Christmas 2027 - Family"', count=1)
        self.assertContains(r, 'data-date="2026-12-24"')
        self.assertContains(r, '/celebrations/" class="btn action-back"')
        r = self.client.get(URL + '?show=mine')
        self.assertNotContains(r, 'Easter 2027')
        r = self.client.get(URL + '?show=household')
        self.assertNotContains(r, 'Christmas 2026 - Family')
        self.assertContains(r, 'Easter 2027')

    def test_empty(self):
        r = self.client.get(URL)
        self.assertContains(r, 'No Secret Santas yet')
        self.assertContains(r, '?new=1')

    def test_event_page(self):
        e = self.event(self.u, 'Christmas 2026', 2026, dt.date(2026, 12, 24))
        r = self.client.get(URL + '?ex=%d' % e.pk)
        self.assertTemplateUsed(r, 'secret_santa.html')
        self.assertNotContains(r, 'ss-years')
        self.assertContains(r, 'data-target="#ssCopyModal"')
        self.assertContains(r, 'href="%s" class="btn action-back"' % URL)
        r = self.client.get(URL + '?year=2026')                # the RA31 address still works
        self.assertTemplateUsed(r, 'secret_santa.html')
        r = self.client.get(URL + '?new=1')
        self.assertContains(r, 'Start this Secret Santa')


class Copy(Base):
    def test_people_and_exclusions_not_the_draw(self):
        src = self.event(self.u, 'Christmas 2026 - Family', 2026, dt.date(2026, 12, 24))
        ps = {p.first_name: p for p in src.people.all()}
        SantaExclusion.objects.create(exchange=src, giver=ps['Demetri'], receiver=ps['Angy'])
        SantaExclusion.objects.create(exchange=src, giver=ps['Angy'], receiver=ps['Demetri'])
        SantaPerson.objects.filter(pk=ps['Erene'].pk).update(nickname='Reni')
        self.draw(src)
        src.reveal_sent_at = timezone.now()
        src.save()
        r = self.client.post(SAVE, {'action': 'copy', 'src': src.pk, 'title': 'Christmas 2027 - Family',
                                    'event_date': '2027-12-24'})
        new = SantaExchange.objects.exclude(pk=src.pk).get(owner=self.u)
        self.assertRedirects(r, URL + '?ex=%d' % new.pk, fetch_redirect_response=False)
        self.assertEqual((new.title, new.year, new.event_date, new.event_time, new.place, new.budget, new.rules),
                         ('Christmas 2027 - Family', 2027, dt.date(2027, 12, 24), dt.time(19, 30), 'Home', 30,
                          'Wrap it'))
        self.assertFalse(new.details_later)
        self.assertIsNone(new.drawn_at)
        self.assertIsNone(new.reveal_sent_at)
        self.assertEqual(new.pairs.count(), 0)
        self.assertEqual(sorted(new.people.values_list('first_name', flat=True)),
                         ['Alexandra', 'Angy', 'Demetri', 'Erene'])
        self.assertEqual(new.people.get(first_name='Erene').nickname, 'Reni')
        self.assertTrue(all(p.emailed_at is None for p in new.people.all()))
        ex = {(x.giver.first_name, x.receiver.first_name) for x in new.exclusions.select_related('giver', 'receiver')}
        self.assertEqual(ex, {('Demetri', 'Angy'), ('Angy', 'Demetri')})
        self.assertEqual(src.people.count(), 4)                       # the old one is untouched
        self.assertEqual(src.pairs.count(), 4)
        self.assertEqual(len(mail.outbox), 0)
        # Christmas: last year's pairs are barred for the new draw, as always.
        _ok, banned = SS.allowed(new)
        self.assertIn('last year', banned.values())

    def test_date_to_be_confirmed(self):
        src = self.event(self.u, 'Office party 2026', 2026, dt.date(2026, 12, 19), occasion='office')
        self.client.post(SAVE, {'action': 'copy', 'src': src.pk, 'title': 'Office party 2027', 'event_date': ''})
        new = SantaExchange.objects.get(title='Office party 2027')
        self.assertTrue(new.details_later)
        self.assertIsNone(new.event_date)
        self.assertEqual((new.place, new.year, new.occasion), ('', 2027, 'office'))
        src2 = self.event(self.u, 'Friends', 2026, None)
        self.client.post(SAVE, {'action': 'copy', 'src': src2.pk, 'title': 'Friends again', 'event_date': '2027-01-05'})
        self.assertTrue(SantaExchange.objects.get(title='Friends again').details_later)

    def test_household_yes_stranger_no(self):
        hers = self.event(self.angy, 'Easter 2027', 2027, dt.date(2027, 5, 2), occasion='other', occasion_name='Easter')
        self.client.post(SAVE, {'action': 'copy', 'src': hers.pk, 'title': 'Easter 2028', 'event_date': '2028-04-16'})
        mine = SantaExchange.objects.get(title='Easter 2028')
        self.assertEqual((mine.owner, mine.occasion_name, mine.people.count()), (self.u, 'Easter', 4))
        theirs = self.event(self.stranger, 'Not ours', 2026, dt.date(2026, 12, 1))
        r = self.client.post(SAVE, {'action': 'copy', 'src': theirs.pk, 'title': 'Stolen', 'event_date': '2027-12-01'})
        self.assertFalse(SantaExchange.objects.filter(title='Stolen').exists())
        self.assertRedirects(r, URL, fetch_redirect_response=False)
        self.client.post(SAVE, {'action': 'copy', 'src': hers.pk, 'title': ''})
        self.assertEqual(SantaExchange.objects.filter(owner=self.u).count(), 1)

    def test_next_title_and_leap_day(self):
        V = importlib.import_module('pages.views.secret_santa')
        e = SantaExchange(year=2026, title='Christmas 2026 - Family', event_date=dt.date(2028, 2, 29))
        self.assertEqual(V._next_title(e), 'Christmas 2027 - Family')
        self.assertEqual(V._next_date(e.event_date), dt.date(2029, 2, 28))
        self.assertEqual(V._next_title(SantaExchange(year=2026, title='Friends')), 'Friends')


class History(Base):
    def test_revealed_only(self):
        a = self.event(self.u, 'Christmas 2025 - Family', 2025, dt.date(2025, 12, 24), names=('Demetri', 'Angy', 'Erene'))
        self.draw(a)
        a.revealed_at = timezone.now()
        a.save()
        b = self.event(self.u, 'Christmas 2026 - Family', 2026, dt.date(2026, 12, 24))
        self.draw(b, shift=2)
        b.reveal_sent_at = timezone.now()
        b.save()
        c = self.event(self.u, 'Christmas 2027 - Family', 2027, dt.date(2027, 12, 24))
        self.draw(c)
        r = self.client.get(HIST)
        html = r.content.decode()
        self.assertContains(r, '<th>Christmas 2026 - Family</th>')
        self.assertContains(r, '<th>Christmas 2025 - Family</th>')
        self.assertNotIn('<th>Christmas 2027 - Family</th>', html)
        self.assertContains(r, 'Christmas 2027 - Family is still secret')
        self.assertContains(r, 'not taking part')                       # Alexandra, 2025
        self.assertContains(r, 'You pressed Reveal')
        self.assertContains(r, 'Big reveal sent')
        self.assertContains(r, '(you)')
        self.assertLess(html.index('<th>Christmas 2026'), html.index('<th>Christmas 2025'))
        self.assertEqual(html.count('<th>'), 3)                          # Person + two years

    def test_household_only_after_big_reveal(self):
        h = self.event(self.angy, 'Easter 2027', 2027, dt.date(2027, 5, 2), occasion='other')
        self.draw(h)
        h.revealed_at = timezone.now()            # she looked; nobody else is told
        h.save()
        r = self.client.get(HIST)
        self.assertNotContains(r, '<th>Easter 2027</th>')
        self.assertContains(r, 'once Angy sends the <strong>Big reveal</strong>')
        h.reveal_sent_at = timezone.now()
        h.save()
        r = self.client.get(HIST)
        self.assertContains(r, '<th>Easter 2027</th>')
        self.assertContains(r, 'Angy&rsquo;s')

    def test_series_names(self):
        V = importlib.import_module('pages.views.secret_santa')
        self.assertEqual(V._series(SantaExchange(title='Christmas 2026 - Family')), 'Christmas - Family')
        self.assertEqual(V._series(SantaExchange(title='Office party 2026')), 'Office party')
        self.assertEqual(V._series(SantaExchange(title='2026', occasion='christmas')), 'Christmas')

    def test_strangers_and_empty(self):
        self.event(self.stranger, 'Not ours', 2026, dt.date(2026, 12, 1))
        r = self.client.get(HIST)
        self.assertNotContains(r, 'Not ours')
        self.assertContains(r, 'No Secret Santas yet')


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
