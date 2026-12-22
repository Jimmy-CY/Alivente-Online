"""test_rb07_dividend_calendar.py - RB07, 21 Dec 2026.

The dividend calendar: announced dividends, estimates from last year's, gross
for the shares held today; "Paid? Record it" for a dividend that went ex and
is not recorded, filling in the Dividend form; once a day from Yahoo, in the
background. The fake price service of test_rb06 stands in for Yahoo.

    python test_rb07_dividend_calendar.py
"""
import datetime as dt
from unittest import mock
import sys
from decimal import Decimal as D

from test_rb06_investments import TODAY, Base, Fake  # noqa: E402  (sets Django up)

import django  # noqa: E402
from django.test.utils import get_runner  # noqa: E402

from investments import calendar as C  # noqa: E402
from investments import market  # noqa: E402
from investments.models import Dividend, Instrument, Trade  # noqa: E402


def fake_dividends(self, symbol, start=None):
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

    def test_announced_estimated_and_the_last_12_months(self):
        market.refresh_dividends([self.inst])
        cal = C.build(self.u)
        ev = [(e.ex, e.per_share, e.announced) for m in cal['months'] for e in m['events']]
        self.assertIn((TODAY + dt.timedelta(days=20), D('0.60'), True), ev)         # announced, last amount
        self.assertIn((C._plus_year(TODAY - dt.timedelta(days=300)), D('0.50'), False), ev)   # estimate
        self.assertIn((C._plus_year(TODAY - dt.timedelta(days=30)), D('0.60'), False), ev)
        self.assertEqual(cal['total'], D('0.60') * 10 + D('0.50') * 10 + D('0.60') * 10)
        self.assertEqual(cal['announced'], D('6.00'))
        self.assertEqual(cal['estimated'], D('11.00'))
        self.assertEqual([e.ex for e in cal['past']], [TODAY - dt.timedelta(days=30), TODAY - dt.timedelta(days=300)])
        self.assertEqual(cal['past_total'], D('11.00'))
        self.assertEqual([e.paid for e in cal['past']], [False, False])            # no payment dates: assumed
        c = cal['compare'][0]
        self.assertEqual((c['past'], c['next'], c['change']), (D('11.00'), D('17.00'), D('6.00')))
        self.assertEqual(cal['change'], D('6.00'))
        self.assertAlmostEqual(float(c['yield']), float(c['next'] / c['value'] * 100), places=6)
        r = self.client.get('/investments/dividends/?fresh=1')
        self.assertContains(r, 'By share')
        self.assertContains(r, 'Change %')
        self.assertContains(r, '<th>Yield</th>')
        self.assertContains(r, 'data-bar-tip')                       # RB07.3: the chart, with its companies
        self.assertContains(r, 'data-tip="%s' % cal['next_tips'][0].split('\n')[0][:6])
        self.assertTrue(any(self.inst.name in t for t in cal['next_tips']))
        self.assertNotContains(r, 'Record it')
        self.assertNotContains(r, 'Assumed paid')
        Trade.objects.create(owner=self.u, account=self.acc, instrument=self.inst, kind=Trade.DIVIDEND,
                             date=TODAY - dt.timedelta(days=25), amount=D('6'), currency='EUR')
        self.assertEqual([e.paid for e in C.build(self.u)['past']], [True, False])

    def test_not_held_on_the_ex_date_not_counted(self):
        Trade.objects.filter(owner=self.u).update(date=TODAY - dt.timedelta(days=10))
        market.refresh_dividends([self.inst])
        self.assertEqual(C.build(self.u)['past'], [])

    def test_value_counts_the_dividends(self):
        """RB07.2 - the Value page: dividends received count in the return;
        from the first purchase it is the total gain plus dividends."""
        from investments import engine
        market.refresh_dividends([self.inst])
        f = engine.period_figures(self.u, TODAY - dt.timedelta(days=365), TODAY)
        self.assertEqual(f['dividends'], D('11.00'))
        f = engine.period_figures(self.u, TODAY - dt.timedelta(days=3000), TODAY)
        pf = engine.Portfolio(self.u)
        self.assertEqual(round(f['change'], 2), round(pf.value - pf.invested, 2))
        self.assertEqual(round(f['pct'], 4), round((f['change'] + f['dividends']) / pf.invested * 100, 4))
        r = self.client.get('/app/investments/allocation/?fresh=1')      # RB07.3: in place of Value
        for h in ('By holding', 'By sector', 'By country', 'By currency', 'Allocation'):
            self.assertContains(r, h)
        self.assertNotContains(r, 'Value over time')
        self.assertRedirects(self.client.get('/app/investments/value/'), '/app/investments/allocation/',
                             fetch_redirect_response=False)

    def test_share_tracker_has_no_chart_or_currencies(self):
        r = self.client.get('/investments/?fresh=1')
        self.assertNotContains(r, 'Value over the last year')
        self.assertNotContains(r, 'By currency')
        self.assertNotContains(r, 'Realised + dividends')

    def test_back_to_the_calendar(self):
        """RB07.3 - a share opened from the calendar goes back to it."""
        market.refresh_dividends([self.inst])
        self.assertContains(self.client.get('/investments/dividends/?fresh=1'), '?from=dividends')
        r = self.client.get('/investments/holding/%d/?fresh=1&from=dividends' % self.inst.pk)
        self.assertContains(r, 'Back to the dividend calendar')
        self.assertContains(r, '?r=5Y&amp;from=dividends')              # the chart's ranges keep it
        r = self.client.get('/investments/holding/%d/?fresh=1' % self.inst.pk)
        self.assertContains(r, 'Back to the Share Tracker')
        r = self.client.get('/app/investments/%d/?fresh=1&from=dividends' % self.inst.pk)
        self.assertContains(r, 'href="/app/investments/dividends/" aria-label="Back"')
        self.assertNotContains(r, 'Dividends, net')

    def test_phone(self):
        market.refresh_dividends([self.inst])
        r = self.client.get('/app/investments/dividends/?fresh=1')
        self.assertContains(r, 'last 12 &rarr; next 12')
        self.assertContains(r, 'inv-bars')
        self.assertEqual(len(C.build(self.u)['next_months']), 12)


class TodayBeforeTheOpen(Calendar):
    """RB07.5 - until a market trades today, Today is nil: the price is
    yesterday's close."""
    def test_nil_before_the_open(self):
        from investments import engine
        from django.utils import timezone
        self.inst.last_price, self.inst.prev_close = D('110'), D('100')
        self.inst.price_at = timezone.now() - dt.timedelta(days=1)
        self.inst.save()
        pf = engine.Portfolio(self.u)
        self.assertEqual((pf.today, pf.holdings[0].today_pct), (0, 0))
        self.inst.market_open = False
        self.inst.save()
        self.assertContains(self.client.get('/app/investments/?fresh=1'), 'markets closed &ndash; last close shown')
        self.inst.price_at = timezone.now()
        self.inst.save()
        pf = engine.Portfolio(self.u)
        self.assertGreater(pf.today, 0)

    def test_failed_dividends_wait_an_hour(self):
        from django.utils import timezone
        def broken(self_, symbol, start=None):
            raise RuntimeError('no')
        with mock.patch.object(market.PROVIDER.__class__, 'dividends', broken):
            market.refresh_dividends([self.inst])
        self.inst.refresh_from_db()
        self.assertFalse(market.needs_dividends([self.inst]))
        self.inst.div_checked_at = timezone.now() - dt.timedelta(hours=24, minutes=1)
        self.assertTrue(market.needs_dividends([self.inst]))


class YahooBacksOff(Calendar):
    """RB07.5 - limited or silent: every Yahoo request waits, pages say why."""
    def tearDown(self):
        from django.core.cache import cache
        cache.delete(market.PAUSE_KEY)
        super().tearDown()

    def test_limited_pauses_everything(self):
        class YFRateLimitError(Exception):
            pass
        market.note(YFRateLimitError('Too Many Requests. Rate limited.'))
        self.assertTrue(market.paused())
        self.assertFalse(market.needs_refresh([self.inst]))
        self.assertEqual(market.refresh([self.inst], force=True), 0)
        with self.assertRaises(LookupError):
            market.search('citigroup')
        r = self.client.get('/app/investments/?fresh=1')
        self.assertContains(r, 'Yahoo has asked us to slow down')
        r = self.client.get('/investments/search/?q=citi')
        self.assertEqual(r.status_code, 503)
        self.assertIn('slow down', r.json()['error'])

    def test_silent_search_is_cut_off(self):
        import time
        def slow(self_, q):
            time.sleep(3)
            return []
        with mock.patch.object(market.PROVIDER.__class__, 'search', slow):
            t = time.monotonic()
            with self.assertRaises(TimeoutError):
                market.ask(market.PROVIDER.search, 'x', seconds=1)
            self.assertLess(time.monotonic() - t, 2)
        self.assertIn('not answering', market.pause_text())


class PhoneLogin(Calendar):
    """RB07.7 - the phone fetches prices and searches inside the app's
    30-day login: after the main site's hour it must still get JSON."""
    def test_phone_uses_app_addresses_after_the_hour(self):
        import time
        from wellness import session as WS
        r = self.client.get('/app/investments/', HTTP_USER_AGENT='Mozilla/5.0 (Linux; Android 14) Mobile')
        self.assertNotContains(r, '/investments/refresh/?')          # not the main site's
        sess = self.client.session
        sess[WS.LONG] = True
        sess[WS.MAIN_UNTIL] = time.time() - 60                         # the main hour is over
        sess.save()
        ua = {'HTTP_USER_AGENT': 'Mozilla/5.0 (Linux; Android 14) Mobile'}
        self.assertEqual(self.client.get('/investments/refresh/', **ua).status_code, 302)   # the old way: sign-in page
        r = self.client.get('/app/investments/refresh/', **ua)
        self.assertEqual(r.status_code, 200)
        self.assertIn('failed', r.json())
        r = self.client.get('/app/investments/search/?q=x', **ua)
        self.assertIn(r.status_code, (200, 503))
        r.json()
        self.assertContains(self.client.get('/app/investments/add/', **ua), '/app/investments/search/')


class PhoneGainsView(Calendar):
    """RB08.2 - Detail | Gains on the phone, remembered."""
    def test_toggle(self):
        r = self.client.get('/app/investments/?fresh=1')
        self.assertContains(r, 'class="hrow"')
        self.assertContains(r, '?view=gains')
        r = self.client.get('/app/investments/?fresh=1&view=gains')
        self.assertContains(r, 'class="grow"')
        self.assertNotContains(r, 'class="hrow"')
        self.assertContains(self.client.get('/app/investments/?fresh=1'), 'class="grow"')   # remembered
        self.assertContains(self.client.get('/app/investments/?fresh=1&view=detail'), 'class="hrow"')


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


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
