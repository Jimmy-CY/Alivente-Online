"""RB09, 23 Dec 2026 - Performance (% a year, against the market) and the
dividend calendar's received by year, yield on cost and paid back. No
network: prices and dividends are written straight into the tables.
Run: python test_rb09_performance.py"""
import datetime as dt
import os
import sys
from decimal import Decimal as D

import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
django.setup()
from django.conf import settings  # noqa
settings.ALLOWED_HOSTS = ['*']
from django.contrib.auth.models import Permission, User  # noqa
from django.test import TestCase  # noqa
from django.test.utils import get_runner  # noqa
from django.utils import timezone  # noqa

from investments import calendar as C, performance as P  # noqa
from investments.models import Account, Dividend, FxRate, Instrument, PriceBar, Settings, Trade  # noqa

TODAY = timezone.localdate()


class Base(TestCase):
    def setUp(self):
        self.u = User.objects.create_user('p9', password='x')
        for code in ('can_access_investments', 'can_edit_investments'):
            self.u.user_permissions.add(Permission.objects.get(codename=code, content_type__app_label='auth'))
        Settings.objects.get_or_create(owner=self.u, defaults={'base_currency': 'EUR'})
        self.client.force_login(self.u)
        self.acc = Account.objects.create(owner=self.u, name='UBS') if 'owner' in [f.name for f in Account._meta.fields] \
            else Account.objects.create(user=self.u, name='UBS')
        self.a = Instrument.objects.create(symbol='AAA.DE', name='Alpha AG', currency='EUR', kind='share',
                                           last_price=D('20'), price_at=timezone.now(), history_from=TODAY - dt.timedelta(days=4000))
        self.start = TODAY - dt.timedelta(days=round(365.25 * 3))
        # 100 shares at 10, three years ago; now 20, so doubled
        Trade.objects.create(owner=self.u, account=self.acc, instrument=self.a, kind=Trade.BUY, date=self.start,
                             quantity=D('100'), price=D('10'), currency='EUR', fx_rate=D('1'))
        d = self.start
        while d <= TODAY:                     # straight line from 10 to 20
            frac = (d - self.start).days / (TODAY - self.start).days
            PriceBar.objects.create(instrument=self.a, date=d, close=D('%.4f' % (10 + 10 * frac)))
            d += dt.timedelta(days=7)
        PriceBar.objects.get_or_create(instrument=self.a, date=TODAY, defaults={'close': D('20')})
        self.track_from(self.start)

    def track_from(self, day):
        """As if the trades had been recorded here on `day` (tracking start)."""
        when = timezone.make_aware(dt.datetime.combine(day, dt.time(9)))
        Trade.objects.filter(owner=self.u).update(created=when)


class AYear(Base):
    def test_xirr_by_hand(self):
        # -100 now, +200 in exactly three years: 2^(1/3) - 1 = 25.99%
        r = P.xirr([(dt.date(2020, 1, 1), -100), (dt.date(2023, 1, 1), 200)])
        self.assertAlmostEqual(r, 2 ** (1 / (1096 / 365.25)) - 1, places=4)
        self.assertIsNone(P.xirr([(dt.date(2020, 1, 1), 100)]))

    def test_holding_doubles_in_three_years(self):
        rows, tot = P.holdings(self.u, TODAY)
        r = rows[0]
        self.assertEqual(r.paid, D('1000'))
        self.assertEqual(r.total_pct, D('100'))
        self.assertAlmostEqual(r.annual, 26.0, delta=0.2)
        self.assertAlmostEqual(tot.annual, r.annual, places=6)

    def test_dividends_count(self):
        Dividend.objects.create(instrument=self.a, ex_date=TODAY - dt.timedelta(days=400), amount=D('1'))
        rows, tot = P.holdings(self.u, TODAY)
        self.assertEqual(rows[0].dividends, D('100'))          # 1 a share on 100 held
        self.assertGreater(rows[0].annual, 26.0)

    def test_under_a_year_is_not_annualised(self):
        b = Instrument.objects.create(symbol='BBB.DE', name='Beta AG', currency='EUR', last_price=D('11'),
                                      price_at=timezone.now())
        Trade.objects.create(owner=self.u, account=self.acc, instrument=b, kind=Trade.BUY,
                             date=TODAY - dt.timedelta(days=100), quantity=D('10'), price=D('10'), currency='EUR', fx_rate=D('1'))
        rows, tot = P.holdings(self.u, TODAY)
        beta = [r for r in rows if r.inst == b][0]
        self.assertIsNone(beta.annual)
        self.assertEqual(round(beta.total_pct), 10)


class Market(Base):
    def test_time_weighted_ignores_money_put_in(self):
        # a second purchase halfway is not growth: the line still doubles
        Trade.objects.create(owner=self.u, account=self.acc, instrument=self.a, kind=Trade.BUY,
                             date=self.start + dt.timedelta(days=548), quantity=D('100'), price=D('15'), currency='EUR', fx_rate=D('1'))
        c = P.compare(self.u, self.start, TODAY, points=300)
        you = c['rows'][0]
        self.assertAlmostEqual(you['ret'], 100, delta=3)
        self.assertAlmostEqual(you['annual'], 26.0, delta=1)

    def test_benchmarks_in_euros_from_100(self):
        iwda, cspx = P.benchmarks()
        for b, p0, p1 in ((iwda, 50, 75), (cspx, 400, 400)):
            PriceBar.objects.create(instrument=b, date=self.start, close=D(p0))
            PriceBar.objects.create(instrument=b, date=TODAY, close=D(p1))
        FxRate.objects.create(currency='USD', date=self.start, per_eur=D('1.25'))   # 1 EUR = 1.25 USD
        FxRate.objects.create(currency='USD', date=TODAY, per_eur=D('1.00'))
        c = P.compare(self.u, self.start, TODAY)
        by = {r['label']: r for r in c['rows']}
        self.assertAlmostEqual(by['MSCI World']['ret'], 50, delta=0.5)
        self.assertAlmostEqual(by['S&P 500']['ret'], 25, delta=0.5)        # the dollar rose 25% against the euro
        self.assertIn('gap', by['MSCI World'])

    def test_pages(self):
        r = self.client.get('/investments/performance/?fresh=1')
        self.assertContains(r, 'PORTFOLIO PERFORMANCE')
        self.assertContains(r, '% a year by holding')
        self.assertContains(r, 'Against the market')
        self.assertContains(self.client.get('/investments/?fresh=1'), '/investments/performance/')
        r = self.client.get('/app/investments/allocation/?show=performance&fresh=1')
        self.assertContains(r, 'Against the market')
        self.assertContains(self.client.get('/app/investments/allocation/?fresh=1'), 'aria-current="true">Performance')   # remembered
        self.assertContains(self.client.get('/app/investments/allocation/?show=allocation&fresh=1'), 'By holding')
        self.assertContains(self.client.get('/app/investments/?fresh=1'), '<span>Analysis</span>')


class FromTrackingStart(Base):
    """Demetri, 23 Dec 2026: imported holdings carry no earlier sales or
    dividends, so everything counts from the day trades were first recorded."""
    def test_imported_today_counts_from_today(self):
        self.track_from(TODAY - dt.timedelta(days=200))            # brought in 200 days ago
        Dividend.objects.create(instrument=self.a, ex_date=TODAY - dt.timedelta(days=500), amount=D('5'))   # before: not counted
        Dividend.objects.create(instrument=self.a, ex_date=TODAY - dt.timedelta(days=100), amount=D('1'))   # after: counted
        rows, tot = P.holdings(self.u, TODAY)
        r = rows[0]
        price_then = PriceBar.objects.filter(instrument=self.a, date__lte=TODAY - dt.timedelta(days=200)).order_by('-date').first().close
        self.assertEqual(r.paid, D('100') * price_then)              # in at its worth that day, not the 2023 cost
        self.assertEqual(r.dividends, D('100'))
        self.assertIsNone(r.annual)                                  # under a year of tracking
        self.assertEqual(P.tracking_start(self.u), TODAY - dt.timedelta(days=200))
        c = P.compare(self.u, TODAY - dt.timedelta(days=3000), TODAY)
        self.assertEqual(c['start'], TODAY - dt.timedelta(days=200))
        cal = C.build(self.u)
        self.assertEqual(cal['received_total'], D('100'))
        r = self.client.get('/investments/performance/?fresh=1')
        self.assertNotContains(r, '?r=1Y')                          # no longer periods yet
        self.assertContains(r, 'when your holdings were brought in')

    def test_brought_in_today(self):
        self.track_from(TODAY)
        self.assertIsNone(P.compare(self.u, TODAY - dt.timedelta(days=30), TODAY))
        self.assertContains(self.client.get('/investments/performance/?fresh=1'), 'Not enough history yet')


class Received(Base):
    def test_received_yield_on_cost_paid_back(self):
        Dividend.objects.create(instrument=self.a, ex_date=TODAY - dt.timedelta(days=700), amount=D('0.5'))
        Dividend.objects.create(instrument=self.a, ex_date=TODAY - dt.timedelta(days=300), amount=D('0.6'))
        cal = C.build(self.u)
        r = [x for x in cal['compare'] if x['inst'] == self.a][0]
        self.assertEqual(r['received'], D('110'))                       # 50 + 60
        self.assertEqual(round(r['paid_back']), 11)                     # 110 of 1,000
        self.assertEqual(round(r['on_cost'], 1), D('6.0'))              # 60 next year on 1,000 paid
        years = dict(cal['received_years'])
        self.assertEqual(sum(years.values()), D('110'))
        self.assertEqual(len(cal['received_years']), TODAY.year - self.start.year + 1)
        page = self.client.get('/investments/dividends/?fresh=1')
        self.assertContains(page, 'Yield on cost')
        self.assertContains(page, 'Received by year')
        self.assertContains(page, '11% of cost paid back')
        self.assertContains(self.client.get('/app/investments/dividends/?fresh=1'), 'Received since')


if __name__ == '__main__':
    runner = get_runner(settings)(verbosity=1)
    sys.exit(bool(runner.run_tests(['__main__'])))
