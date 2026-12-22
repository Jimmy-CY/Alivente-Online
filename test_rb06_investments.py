"""test_rb06_investments.py - RB06, 21 Dec 2026.

Investments, the Share Tracker: the Compliance page's INVESTMENTS tab, the
arithmetic (average cost, realised, splits, dividends, two currencies,
today), adding a trade, import of opening balances, reports and export,
the phone pages, and that it all hides without its permission. A fake
price service stands in for Yahoo and the ECB - no test reaches the net.

    python test_rb06_investments.py
"""
import datetime as dt
import os
import sys
from decimal import Decimal

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.core.cache import cache  # noqa: E402
from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402
from django.utils import timezone  # noqa: E402

from investments import engine, market  # noqa: E402
from investments.models import Account, FxRate, Instrument, Trade  # noqa: E402

D = Decimal
TODAY = timezone.localdate()


class Fake:
    """Yahoo and the ECB, by hand. USD 1.10 and GBP 0.85 per euro, flat."""
    fail = False
    calls = 0
    QUOTES = {
        'AAPL': {'name': 'Apple Inc.', 'exchange': 'NasdaqGS', 'currency': 'USD', 'kind': 'share',
                 'price': D('110'), 'prev': D('100')},
        'SHEL.L': {'name': 'Shell plc', 'exchange': 'LSE', 'currency': 'GBp', 'kind': 'share',
                   'price': D('2500'), 'prev': D('2450')},
        'VWCE.DE': {'name': 'Vanguard FTSE All-World', 'exchange': 'XETRA', 'currency': 'EUR', 'kind': 'etf',
                    'price': D('130'), 'prev': D('129')},
    }

    def profile(self, symbol):
        return {'sector': 'Technology', 'country': 'United States'}

    def search(self, q):
        return [{'symbol': 'SHEL.L', 'name': 'Shell plc', 'exchange_code': 'LSE', 'exchange': 'London',
                 'kind': 'share', 'sector': 'Energy', 'industry': ''},
                {'symbol': 'SHEL', 'name': 'Shell plc ADR', 'exchange_code': 'NYQ', 'exchange': 'NYSE',
                 'kind': 'share', 'sector': 'Energy', 'industry': ''}]

    def quote(self, symbol, start=None):
        Fake.calls += 1
        if Fake.fail:
            raise ConnectionError('no network')
        q = self.QUOTES[symbol]
        start = start or TODAY - dt.timedelta(days=7)
        bars, d = [], start
        while d < TODAY:
            bars.append((d, q['prev']))
            d += dt.timedelta(days=1)
        bars.append((TODAY, q['price']))
        return {'name': q['name'], 'exchange': q['exchange'], 'currency': q['currency'], 'kind': q['kind'],
                'price': q['price'], 'time': timezone.now(), 'open': True, 'bars': bars}

    def ecb(self, currencies, start):
        out, d = {}, start
        while d <= TODAY:
            for c in currencies:
                out[(c, d)] = {'USD': D('1.10'), 'GBP': D('0.85'), 'CHF': D('0.95')}[c]
            d += dt.timedelta(days=1)
        return out


class Base(TestCase):
    def setUp(self):
        cache.clear()
        Fake.fail = False
        market.PROVIDER = Fake()
        self.u = User.objects.create_user('papa', 'p@example.com', 'pw-x-123')
        for c in ('can_access_investments', 'can_edit_investments'):
            self.u.user_permissions.add(Permission.objects.get(codename=c))
        self.client.force_login(self.u)
        self.acc = Account.objects.create(owner=self.u, name='Interactive Brokers')

    def open(self, url):
        """RB06.2 - as the browser does: the page at once, then its
        background fetch, then the one reload."""
        r = self.client.get(url)
        later = r.context['later'] if r.context and 'later' in r.context else ''
        if not later:
            return r
        j = self.client.get(later).json()
        sep = '&' if '?' in url else '?'
        return self.client.get(url + sep + 'fresh=1' + ('&failed=%d' % j['failed'] if j['failed'] else ''))

    def buy(self, sym, q, p, days_ago=100, fees=0, fx=None, kind=Trade.BUY):
        inst = market.add_instrument(sym)
        return Trade.objects.create(owner=self.u, account=self.acc, instrument=inst, kind=kind,
                                    date=TODAY - dt.timedelta(days=days_ago), quantity=D(q), price=D(p),
                                    fees=D(fees), currency=inst.currency,
                                    fx_rate=fx if fx is not None else (D(1) / D('1.10') if inst.currency == 'USD' else D(1)))


class Arithmetic(Base):
    def test_average_cost_sell_realised_split(self):
        self.buy('VWCE.DE', 10, 100, days_ago=200, fees=10)      # cost 1010
        self.buy('VWCE.DE', 10, 120, days_ago=150, fees=10)      # cost 1210 -> 20 @ 111
        self.buy('VWCE.DE', 5, 125, days_ago=100, kind=Trade.SELL, fees=5)   # proceeds 620, out 555
        p = engine.positions(self.u)[Instrument.objects.get(symbol='VWCE.DE').id]
        self.assertEqual(p.qty, D(15))
        self.assertEqual(p.cost_base, D('1665'))
        self.assertEqual(p.realised, D('65'))
        inst = p.inst
        Trade.objects.create(owner=self.u, account=self.acc, instrument=inst, kind=Trade.SPLIT,
                             date=TODAY - dt.timedelta(days=50), ratio_from=1, ratio_to=3, currency='EUR')
        p = engine.positions(self.u)[inst.id]
        self.assertEqual(p.qty, D(45))
        self.assertEqual(p.cost_base, D('1665'))                 # a split never changes the cost

    def test_two_currencies_and_today(self):
        self.buy('AAPL', 10, 100, fx=D('0.90'))                  # paid $1000 = EUR 900
        market.ensure_fx({'USD'}, TODAY - dt.timedelta(days=5))
        pf = engine.Portfolio(self.u)
        p = pf.holdings[0]
        self.assertEqual(p.cost_base, D('900.00'))
        rate = D(1) / D('1.10')                                  # today's ECB
        self.assertAlmostEqual(float(p.value), float(10 * 110 * rate), places=6)
        self.assertAlmostEqual(float(p.today), float(10 * 10 * rate), places=6)
        self.assertAlmostEqual(float(p.today_pct), 10.0, places=6)
        # price effect at the rate paid; the rest is currency
        self.assertAlmostEqual(float(p.price_effect), 100 * 0.90, places=6)
        self.assertAlmostEqual(float(p.currency_effect + p.price_effect), float(p.unrealised), places=6)

    def test_london_pence_become_pounds(self):
        inst = market.add_instrument('SHEL.L')
        self.assertEqual(inst.currency, 'GBP')
        self.assertEqual(inst.last_price, D('25.00'))
        self.assertEqual(inst.prev_close, D('24.50'))

    def test_dividend_net_of_tax(self):
        t = self.buy('VWCE.DE', 10, 100)
        Trade.objects.create(owner=self.u, account=self.acc, instrument=t.instrument, kind=Trade.DIVIDEND,
                             date=TODAY - dt.timedelta(days=10), amount=D('20'), tax=D('3'), currency='EUR')
        pf = engine.Portfolio(self.u)
        self.assertEqual(pf.dividends, D('17'))
        rep = engine.period_report(self.u, dt.date(TODAY.year, 1, 1), TODAY)
        if (TODAY - dt.timedelta(days=10)).year == TODAY.year:
            self.assertEqual(rep['div_gross'], D('20'))

    def test_series_value_and_invested(self):
        self.buy('VWCE.DE', 10, 100, days_ago=30)
        market.ensure_history(Instrument.objects.get(symbol='VWCE.DE'), TODAY - dt.timedelta(days=40))
        s = engine.series(self.u, TODAY - dt.timedelta(days=30), TODAY, points=5)
        self.assertEqual(s[0][2], D('1000'))
        self.assertEqual(s[-1][1], D('1300'))


class Pages(Base):
    def test_compliance_tabs_by_right(self):
        r = self.client.get('/compliance/')
        self.assertContains(r, 'INVESTMENTS')
        self.assertContains(r, 'Share Tracker')
        self.assertNotContains(r, 'CRS Reporting')               # no Compliance right
        other = User.objects.create_user('x', 'x@example.com', 'pw-x-123')
        self.client.force_login(other)
        self.assertEqual(self.client.get('/compliance/').status_code, 403)
        self.assertEqual(self.client.get('/investments/').status_code, 403)
        self.assertEqual(self.client.get('/app/investments/').status_code, 403)
        from hub import parts
        self.assertNotIn('investments', [t['key'] for t in parts.tiles(other)])

    def test_portfolio_and_holding(self):
        self.buy('AAPL', 10, 100, fx=D('0.90'))
        r = self.client.get('/investments/')
        self.assertTrue(r.context['later'])                       # answered at once, fetches after
        r = self.open('/investments/')
        self.assertContains(r, 'SHARE TRACKER')
        self.assertContains(r, 'Apple Inc.')
        self.assertContains(r, '+10.0%')                          # today
        inst = Instrument.objects.get(symbol='AAPL')
        self.assertEqual((inst.sector, inst.country), ('Technology', 'United States'))   # filled from Yahoo
        r = self.client.get('/investments/holding/%d/' % inst.pk)
        self.assertContains(r, 'From the currency')
        self.assertContains(r, 'mk-buy')

    def test_prices_failing_keep_the_last(self):
        self.buy('AAPL', 10, 100, fx=D('0.90'))
        Fake.fail = True
        Instrument.objects.update(checked_at=None)
        r = self.open('/investments/')
        self.assertContains(r, 'could not be fetched just now')
        self.assertContains(r, 'Apple Inc.')

    def test_add_a_trade_with_the_ecb_rate(self):
        r = self.client.get('/investments/search/?q=shell')
        self.assertEqual(r.json()['items'][0]['currency'], 'GBP')
        r = self.client.post('/investments/trade/add/?symbol=SHEL.L', {
            'symbol': 'SHEL.L', 'kind': 'buy', 'date': (TODAY - dt.timedelta(days=5)).isoformat(),
            'account': self.acc.pk, 'quantity': '100', 'price': '24', 'fees': '3'})
        self.assertEqual(r.status_code, 302)
        t = Trade.objects.get()
        self.assertAlmostEqual(float(t.fx_rate), 1 / 0.85, places=6)
        r = self.client.post('/investments/trade/add/?symbol=SHEL.L', {
            'symbol': 'SHEL.L', 'kind': 'sell', 'date': TODAY.isoformat(),
            'account': self.acc.pk, 'quantity': '101', 'price': '25'})
        self.assertContains(r, 'You held 100 on that day.')

    def test_import_checks_then_saves_once(self):
        csv = ('symbol,name,quantity,avg_price,currency,cost_base,date,account\n'
               'AAPL,Apple,360,28.665,USD,9209,14/03/2020,Main account\n'
               'VWCE.DE,All-World,10,100,EUR,,2021-01-05,Main account\n'
               'SHEL.L,Shell,5,20,GBP,,,Main account\n')
        r = self.client.post('/investments/import/', {'text': csv})
        self.assertContains(r, '2 of 3 ready')
        self.assertContains(r, 'The date is missing')
        self.assertEqual(Trade.objects.count(), 0)                # checking saves nothing
        r = self.client.post('/investments/import/', {'text': csv, 'confirm': '1'})
        self.assertEqual(Trade.objects.count(), 2)
        t = Trade.objects.get(instrument__symbol='AAPL')
        self.assertAlmostEqual(float(t.quantity * t.price * t.fx_rate), 9209, places=4)
        self.assertEqual(Account.objects.filter(owner=self.u, name='Main account').count(), 1)
        r = self.client.post('/investments/import/', {'text': csv, 'confirm': '1'})
        self.assertEqual(Trade.objects.count(), 2)                # a second run doubles nothing

    def test_pie_groups_beyond_eight(self):
        from investments import charts
        rows = [('S%d' % i, D(100 - i), D(10) - D(i) / 2) for i in range(11)]
        g = charts.pie_groups(rows)
        self.assertEqual(len(g), 8)
        self.assertEqual(g[-1][0], 'Other (4)')
        self.assertEqual(g[-1][4], ['S7', 'S8', 'S9', 'S10'])
        self.assertIn('Other (4)', charts.pie(g, str))

    def test_reports_are_the_allocation(self):
        """RB07.2 - Reports is the allocation only; no export any more."""
        self.buy('VWCE.DE', 10, 100, days_ago=40)
        r = self.client.get('/investments/reports/?fresh=1')
        for h in ('By holding', 'By sector', 'By country', 'By currency'):
            self.assertContains(r, h)
        self.assertNotContains(r, 'for the tax return')
        self.assertContains(r, 'data-view="pie"')                  # RB07.6: Bars | Pie
        self.assertContains(r, 'inv-pie')
        self.assertContains(r, 'var(--alv-series-1)')
        self.assertNotContains(r, 'Export')
        self.assertEqual(self.client.get('/investments/reports/export/').status_code, 404)

    def test_phone(self):
        self.buy('AAPL', 10, 100, fx=D('0.90'))
        from hub import parts
        tile = [t for t in parts.tiles(self.u) if t['key'] == 'investments'][0]
        self.assertEqual(tile['line'], '1 holding')                # no rate yet: no false total
        market.ensure_fx({'USD'}, TODAY - dt.timedelta(days=5))
        tile = [t for t in parts.tiles(self.u) if t['key'] == 'investments'][0]
        self.assertIn('today', tile['line'])
        r = self.client.get('/app/investments/')
        self.assertContains(r, 'Total')
        self.assertContains(r, 'Today')
        inst = Instrument.objects.get(symbol='AAPL')
        for url in ('/app/investments/%d/' % inst.pk, '/app/investments/allocation/', '/app/investments/dividends/',
                    '/app/investments/add/', '/app/investments/add/?symbol=AAPL'):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_ecb_down_yahoo_rates_and_a_warning(self):
        # RB06.1 - the ECB failing must not leave a share out of the totals quietly
        self.buy('AAPL', 10, 100, fx=D('0.90'))
        real = Fake.ecb
        Fake.ecb = lambda self, c, s: (_ for _ in ()).throw(ConnectionError('ECB down'))
        Fake.fx = lambda self, c, s: {(x, TODAY): D('1.10') for x in c}
        try:
            r = self.open('/investments/')
        finally:
            Fake.ecb = real
        self.assertNotContains(r, 'Not in the totals yet')
        self.assertEqual(FxRate.objects.filter(currency='USD').count(), 1)
        FxRate.objects.all().delete()
        cache.clear()
        Fake.fx = lambda self, c, s: {}
        Fake.ecb = lambda self, c, s: {}
        try:
            r = self.open('/investments/')
        finally:
            Fake.ecb = real
        self.assertContains(r, 'Not in the totals yet')
        self.assertContains(r, 'no USD exchange rate')

    def test_base_currency_change_converts_again(self):
        self.buy('AAPL', 10, 100, fx=D('0.90'))
        self.client.post('/investments/settings/', {'base_currency': 'USD'})
        t = Trade.objects.get()
        self.assertEqual(t.fx_rate, D('1'))
        r = self.client.get('/investments/')
        self.assertContains(r, 'all in USD')


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
