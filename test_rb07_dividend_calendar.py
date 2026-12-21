"""test_rb07_dividend_calendar.py - RB07, 21 Dec 2026.

The dividend calendar: announced dividends, estimates from last year's, gross
for the shares held today; "Paid? Record it" for a dividend that went ex and
is not recorded, filling in the Dividend form; once a day from Yahoo, in the
background. The fake price service of test_rb06 stands in for Yahoo.

    python test_rb07_dividend_calendar.py
"""
import datetime as dt
import sys
from decimal import Decimal as D

from test_rb06_investments import TODAY, Base, Fake  # noqa: E402  (sets Django up)

import django  # noqa: E402
from django.test.utils import get_runner  # noqa: E402

from investments import calendar as C  # noqa: E402
from investments import market  # noqa: E402
from investments.models import Dividend, Instrument, Trade  # noqa: E402


def fake_dividends(self, symbol):
    return {'history': [(TODAY - dt.timedelta(days=300), D('0.50')), (TODAY - dt.timedelta(days=30), D('0.60'))],
            'next_ex': TODAY + dt.timedelta(days=20), 'next_pay': TODAY + dt.timedelta(days=35), 'currency': 'EUR'}


Fake.dividends = fake_dividends


class Calendar(Base):
    def setUp(self):
        super().setUp()
        self.buy('VWCE.DE', 10, 100, days_ago=400)
        self.inst = Instrument.objects.get(symbol='VWCE.DE')

    def test_fetched_once_a_day_in_the_background(self):
        r = self.client.get('/investments/dividends/')
        self.assertIn('div=1', r.context['later'])
        r = self.open('/investments/dividends/')
        self.assertEqual(Dividend.objects.filter(instrument=self.inst).count(), 2)
        self.inst.refresh_from_db()
        self.assertEqual(self.inst.next_ex_date, TODAY + dt.timedelta(days=20))
        self.assertFalse(market.needs_dividends([self.inst]))

    def test_announced_estimated_and_record_it(self):
        market.refresh_dividends([self.inst])
        cal = C.build(self.u)
        ev = [(e.ex, e.per_share, e.announced) for m in cal['months'] for e in m['events']]
        self.assertIn((TODAY + dt.timedelta(days=20), D('0.60'), True), ev)         # announced, last amount
        self.assertIn((C._plus_year(TODAY - dt.timedelta(days=300)), D('0.50'), False), ev)   # estimate
        self.assertIn((C._plus_year(TODAY - dt.timedelta(days=30)), D('0.60'), False), ev)
        self.assertEqual(cal['total'], D('0.60') * 10 + D('0.50') * 10 + D('0.60') * 10)
        self.assertEqual([e.ex for e in cal['to_record']], [TODAY - dt.timedelta(days=30)])
        r = self.client.get('/investments/dividends/?fresh=1')
        self.assertContains(r, 'Announced')
        self.assertContains(r, 'Estimate')
        self.assertContains(r, 'Paid? Record it')
        url = C.record_url(cal['to_record'][0])
        r = self.client.get(url)
        self.assertContains(r, 'value="6.00"')                                      # 0.60 x 10
        self.assertContains(r, 'Dividend 0.6 x 10 shares')
        Trade.objects.create(owner=self.u, account=self.acc, instrument=self.inst, kind=Trade.DIVIDEND,
                             date=TODAY - dt.timedelta(days=25), amount=D('6'), currency='EUR')
        self.assertEqual(C.build(self.u)['to_record'], [])

    def test_not_held_on_the_ex_date_nothing_to_record(self):
        Trade.objects.filter(owner=self.u).update(date=TODAY - dt.timedelta(days=10))
        market.refresh_dividends([self.inst])
        self.assertEqual(C.build(self.u)['to_record'], [])

    def test_phone(self):
        market.refresh_dividends([self.inst])
        r = self.client.get('/app/investments/dividends/?fresh=1')
        self.assertContains(r, 'Coming up')
        self.assertContains(r, 'Paid? Record it')
        r = self.client.get(C.record_url(C.build(self.u)['to_record'][0], phone=True))
        self.assertContains(r, 'value="6.00"')


class Sorting(Base):
    def test_az_first_then_any_column_both_ways_remembered(self):
        self.buy('VWCE.DE', 10, 100, days_ago=50)                 # +30% total, +0.8% today
        self.buy('AAPL', 10, 100, days_ago=50, fx=D('0.90'))      # +10% today
        market.ensure_fx({'USD'}, TODAY - dt.timedelta(days=60))
        names = lambda r: [p.inst.symbol for p in r.context['rows']]  # noqa: E731
        r = self.client.get('/investments/?fresh=1')
        self.assertEqual(names(r), ['AAPL', 'VWCE.DE'])           # Apple, Vanguard: A-Z
        r = self.client.get('/investments/?fresh=1&sort=today_pct&dir=desc')
        self.assertEqual(names(r), ['AAPL', 'VWCE.DE'])
        r = self.client.get('/investments/?fresh=1&sort=gain_pct&dir=desc')
        self.assertEqual(names(r), ['VWCE.DE', 'AAPL'])
        r = self.client.get('/investments/?fresh=1&sort=gain_pct&dir=asc')
        self.assertEqual(names(r), ['AAPL', 'VWCE.DE'])
        r = self.client.get('/investments/?fresh=1')               # remembered
        self.assertEqual(names(r), ['AAPL', 'VWCE.DE'])
        self.assertTrue(r.context['sorts']['gain_pct']['on'])
        r = self.client.get('/app/investments/?fresh=1&sort=value&dir=desc')
        self.assertEqual(names(r)[0], 'VWCE.DE')


class ReportPeriods(Base):
    def test_one_year_a_range_and_all(self):
        self.buy('VWCE.DE', 10, 100, days_ago=800)
        y = TODAY.year
        r = self.client.get('/investments/reports/?fresh=1&from=%d&to=%d' % (y - 2, y))
        self.assertContains(r, '%d\u2013%d for the tax return' % (y - 2, y))
        self.assertContains(r, 'Dividends by year')
        r = self.client.get('/investments/reports/?fresh=1&all=1')
        self.assertContains(r, 'All (%d\u2013%d)' % ((TODAY - __import__('datetime').timedelta(days=800)).year, y))
        r = self.client.get('/investments/reports/export/?from=%d&to=%d' % (y - 2, y))
        self.assertIn('investments_%d-%d.xlsx' % (y - 2, y), r['Content-Disposition'])
        r = self.client.get('/investments/reports/?fresh=1&year=%d' % y)
        self.assertContains(r, 'Dividends by month')


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
