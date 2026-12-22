"""RB06, 21 Dec 2026 - where prices and exchange rates come from.

PRICES: Yahoo Finance, through the yfinance library (no key, no cost).
Unofficial - Yahoo changes things now and then and it can stop working for a
day or two until the library catches up. Nothing here depends on it to keep
the books: a failed fetch leaves the last price (and its time) in place and
the pages say how old it is. Prices on Yahoo are about 15 minutes late.

EXCHANGE RATES: the European Central Bank's daily reference rates (official,
free, no key), units of a currency for one euro, back to 1999.

THE PROVIDER IS ONE OBJECT, `PROVIDER`, so another source (EODHD, say) is a
new class here and nothing else; the tests put a fake one in its place, so
no test ever reaches the network.
"""
import csv
import datetime as dt
import io
import logging
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation

from django.core.cache import cache
from django.db.models import Min
from django.utils import timezone

from .models import Dividend, FxRate, Instrument, PriceBar, Trade

log = logging.getLogger(__name__)

CACHE_MINUTES = 5            # a price younger than this is not asked for again
FX_CHECK_MINUTES = 60        # the ECB publishes once a day, around 16:00 CET
TIMEOUT = 6
PAGE_SECONDS = 10           # a page waits for prices this long at most
HISTORY_PER_MINUTE = 6    # long price histories fetched per minute, at most

# Yahoo quotes some markets in the minor unit: London in pence (GBp), etc.
MINOR = {'GBp': ('GBP', Decimal('0.01')), 'GBX': ('GBP', Decimal('0.01')),
         'ZAc': ('ZAR', Decimal('0.01')), 'ILA': ('ILS', Decimal('0.01'))}
KIND = {'EQUITY': 'share', 'ETF': 'etf', 'MUTUALFUND': 'fund', 'INDEX': 'index'}
# Yahoo exchange code -> (currency, country) - a first guess for the search
# list and the instrument's country; the real currency comes with the price.
EXCH = {
    'NMS': ('USD', 'United States'), 'NYQ': ('USD', 'United States'), 'NGM': ('USD', 'United States'),
    'NCM': ('USD', 'United States'), 'ASE': ('USD', 'United States'), 'PCX': ('USD', 'United States'),
    'BTS': ('USD', 'United States'), 'NAS': ('USD', 'United States'), 'NYS': ('USD', 'United States'),
    'LSE': ('GBP', 'United Kingdom'), 'IOB': ('USD', 'United Kingdom'),
    'GER': ('EUR', 'Germany'), 'FRA': ('EUR', 'Germany'), 'STU': ('EUR', 'Germany'), 'MUN': ('EUR', 'Germany'),
    'BER': ('EUR', 'Germany'), 'DUS': ('EUR', 'Germany'), 'HAM': ('EUR', 'Germany'), 'HAN': ('EUR', 'Germany'),
    'AMS': ('EUR', 'Netherlands'), 'PAR': ('EUR', 'France'), 'BRU': ('EUR', 'Belgium'), 'LIS': ('EUR', 'Portugal'),
    'MIL': ('EUR', 'Italy'), 'MCE': ('EUR', 'Spain'), 'VIE': ('EUR', 'Austria'), 'HEL': ('EUR', 'Finland'),
    'ISE': ('EUR', 'Ireland'), 'ATH': ('EUR', 'Greece'),
    'EBS': ('CHF', 'Switzerland'), 'SWX': ('CHF', 'Switzerland'), 'STO': ('SEK', 'Sweden'),
    'OSL': ('NOK', 'Norway'), 'CPH': ('DKK', 'Denmark'), 'TOR': ('CAD', 'Canada'), 'ASX': ('AUD', 'Australia'),
    'HKG': ('HKD', 'Hong Kong'), 'JPX': ('JPY', 'Japan'),
}


def D(x):
    try:
        return Decimal(str(x))
    except (InvalidOperation, TypeError, ValueError):
        return None


class Yahoo:
    """Yahoo Finance through yfinance."""

    def search(self, q):
        import yfinance as yf
        out = []
        for r in yf.Search(q, max_results=12, news_count=0, timeout=TIMEOUT).quotes:
            qt = r.get('quoteType')
            if qt not in KIND or not r.get('symbol'):
                continue
            out.append({'symbol': r['symbol'], 'name': r.get('longname') or r.get('shortname') or r['symbol'],
                        'exchange_code': r.get('exchange', ''), 'exchange': r.get('exchDisp') or r.get('exchange', ''),
                        'kind': KIND[qt], 'sector': r.get('sector') or '', 'industry': r.get('industry') or ''})
        return out

    def quote(self, symbol, start=None):
        """The latest price and the daily closes from `start` (or the last
        week). Returns {'name', 'exchange', 'currency', 'kind', 'price',
        'time', 'open', 'bars': [(date, close), ...], 'scale'}; the prices
        are as Yahoo gives them (pence for London) - the caller scales."""
        import yfinance as yf
        t = yf.Ticker(symbol)
        if start:
            h = t.history(start=start.isoformat(), interval='1d', auto_adjust=False, actions=False, timeout=TIMEOUT)
        else:
            h = t.history(period='7d', interval='1d', auto_adjust=False, actions=False, timeout=TIMEOUT)
        m = t.history_metadata or {}
        bars = []
        for idx, row in h.iterrows():
            c = D(row.get('Close'))
            if c is not None and c == c:            # not NaN
                bars.append((idx.date(), c))
        reg = (m.get('currentTradingPeriod') or {}).get('regular') or {}
        now = timezone.now().timestamp()
        ts = m.get('regularMarketTime')
        return {'name': m.get('longName') or m.get('shortName') or symbol,
                'exchange': m.get('fullExchangeName') or m.get('exchangeName') or '',
                'currency': m.get('currency') or '',
                'kind': KIND.get(m.get('instrumentType'), 'other'),
                'price': D(m.get('regularMarketPrice')),
                'time': dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc) if ts else None,
                'open': bool(reg and reg.get('start', 0) <= now <= reg.get('end', 0)),
                'bars': bars}

    def dividends(self, symbol, start=None):
        """RB07 - dividends per share (by ex-date) - the last three years, or
        from `start` (RB07.2: back to the first purchase, for the Value page)
        - and the next one the company has announced. Amounts as Yahoo gives
        them (pence for London) with 'currency' to scale by."""
        import yfinance as yf
        t = yf.Ticker(symbol)
        if start:
            h = t.history(start=start.isoformat(), interval='1d', auto_adjust=False, actions=True, timeout=TIMEOUT)
        else:
            h = t.history(period='3y', interval='1d', auto_adjust=False, actions=True, timeout=TIMEOUT)
        raw = (t.history_metadata or {}).get('currency') or ''
        hist = []
        if 'Dividends' in h:
            for idx, v in h['Dividends'].items():
                a = D(v)
                if a and a == a and a > 0:
                    hist.append((idx.date(), a))
        nxt = {}
        try:
            cal = t.calendar or {}
            nxt = {'ex': cal.get('Ex-Dividend Date'), 'pay': cal.get('Dividend Date')}
        except Exception:
            pass                         # the calendar is extra; history is enough
        return {'history': hist, 'next_ex': nxt.get('ex'), 'next_pay': nxt.get('pay'), 'currency': raw}

    def profile(self, symbol):
        """A company's sector and country (RB06.1 - the reports split by them)."""
        import yfinance as yf
        i = yf.Ticker(symbol).info or {}
        return {'sector': i.get('sector') or '', 'country': i.get('country') or ''}

    def ecb(self, currencies, start):
        """{(currency, date): units per euro} from the ECB since `start`."""
        import requests
        url = ('https://data-api.ecb.europa.eu/service/data/EXR/D.%s.EUR.SP00.A'
               % '+'.join(sorted(currencies)))
        r = requests.get(url, params={'startPeriod': start.isoformat(), 'format': 'csvdata'},
                         timeout=TIMEOUT)
        r.raise_for_status()
        out = {}
        for row in csv.DictReader(io.StringIO(r.text)):
            v = D(row.get('OBS_VALUE'))
            if v:
                out[(row['CURRENCY'], dt.date.fromisoformat(row['TIME_PERIOD']))] = v
        return out


    def fx(self, currencies, start):
        """{(currency, date): units per euro} from Yahoo (EURUSD=X etc.) -
        the fallback when the ECB does not answer."""
        from concurrent.futures import wait
        ex = ThreadPoolExecutor(max_workers=6)
        futs = {ex.submit(self.quote, 'EUR%s=X' % c, start): c for c in currencies}
        done, _late = wait(futs, timeout=PAGE_SECONDS)
        ex.shutdown(wait=False, cancel_futures=True)
        out = {}
        for f, c in futs.items():
            if f not in done or f.exception() is not None:
                note(f.exception() if f in done else None)
                continue
            q = f.result()
            for d, v in q.get('bars') or []:
                out[(c, d)] = v
            if q.get('price') and q.get('time'):
                out[(c, q['time'].date())] = q['price']
        return out


PROVIDER = Yahoo()


# ---- instruments -----------------------------------------------------------
# ---- RB07.5: when Yahoo asks us to slow down, or does not answer -----------------------
# Yahoo limits how often a server may ask ("Too Many Requests"), and at times
# just does not answer. Asking again on every open (the phone's search asks
# on every letter) keeps a block going and ties up the web server's three
# workers, so then every Yahoo request - prices, search, dividends, rates -
# waits a while: PAUSE_MINUTES when limited, QUIET_MINUTES when silent. The
# pages show the last known prices and say why. And nothing asks Yahoo in
# the page's own time without a firm limit (ask()).
PAUSE_KEY, PAUSE_MINUTES, QUIET_MINUTES = 'inv_yahoo_pause', 15, 5


def _limited(e):
    t = '%s %s' % (type(e).__name__, e)
    return 'RateLimit' in t or 'Too Many Requests' in t or ' 429' in t


def pause(minutes, why):
    if not cache.get(PAUSE_KEY):
        until = timezone.now() + dt.timedelta(minutes=minutes)
        cache.set(PAUSE_KEY, {'until': until, 'why': why}, minutes * 60)
        log.warning('investments: Yahoo %s - pausing until %s', why, until)


def note(e):
    """Pause Yahoo if this failure was it limiting us."""
    if e is not None and _limited(e):
        pause(PAUSE_MINUTES, 'is limiting requests (%s)' % e)


def paused():
    """{'until', 'why'} while Yahoo requests wait, or None."""
    return cache.get(PAUSE_KEY)


def pause_text():
    """For the pages: why the prices are the last known."""
    p = paused()
    if not p:
        return ''
    t = timezone.localtime(p['until']).strftime('%H:%M')
    if 'limiting' in p['why']:
        return 'Yahoo has asked us to slow down \u2013 prices resume after %s' % t
    return 'Yahoo is not answering \u2013 trying again after %s' % t


def ask(fn, *args, seconds=8):
    """RB07.5 - a Yahoo call made while someone waits, cut off after
    `seconds` (the web server stops a request at 30). Raises TimeoutError."""
    from concurrent.futures import ThreadPoolExecutor, TimeoutError as Late
    ex = ThreadPoolExecutor(max_workers=1)
    f = ex.submit(fn, *args)
    try:
        return f.result(timeout=seconds)
    except Late:
        pause(QUIET_MINUTES, 'is not answering')
        raise TimeoutError('Yahoo did not answer in %s seconds' % seconds)
    finally:
        ex.shutdown(wait=False, cancel_futures=True)


def search(q):
    """Listings for a ticker or a company name - for the Add a trade search."""
    q = (q or '').strip()
    if len(q) < 1:
        return []
    key = 'inv_search:' + q.lower()[:60]
    hit = cache.get(key)
    if hit is not None:
        return hit
    if paused():
        raise LookupError(pause_text().replace('prices resume', 'the search is back') + '.')
    try:
        rows = ask(PROVIDER.search, q)
    except Exception as e:                       # the network, Yahoo changing
        note(e)
        log.warning('investments search %r failed: %s', q, e)
        raise LookupError('The share search is not answering just now. Try again in a minute.')
    for r in rows:
        ccy, country = EXCH.get(r.pop('exchange_code', ''), ('', ''))
        r['currency'] = ccy
        r['country'] = country
        r['known'] = Instrument.objects.filter(symbol=r['symbol']).exists()
    cache.set(key, rows, 600)
    return rows


def _save_bars(inst, bars):
    """Daily closes in a few queries, not one per day (RB06.1: a year for
    eleven shares was 5,000 queries on the first open after the import).
    New days are added together; days already held are updated only when
    the close changed - in practice the last day or two."""
    if not bars:
        return
    have = dict(PriceBar.objects.filter(instrument=inst, date__gte=min(d for d, _ in bars))
                .values_list('date', 'close'))
    new = [PriceBar(instrument=inst, date=d, close=c) for d, c in bars if d not in have]
    if new:
        PriceBar.objects.bulk_create(new, batch_size=500, ignore_conflicts=True)
    for d, c in bars:
        if d in have and have[d] != c:
            PriceBar.objects.filter(instrument=inst, date=d).update(close=c)


def _apply(inst, data, since=None):
    """Store what the provider returned on the instrument and its bars."""
    raw = data.get('currency') or ''
    ccy, scale = MINOR.get(raw, (raw.upper(), Decimal('1')))
    if ccy:
        inst.currency = ccy
    if data.get('exchange'):
        inst.exchange = data['exchange'][:60]
    bars = [(d, (c * scale).quantize(Decimal('0.000001'))) for d, c in data.get('bars') or []]
    _save_bars(inst, bars)
    if since and (inst.history_from is None or since < inst.history_from):
        inst.history_from = since
    price = data.get('price')
    if price is not None:
        inst.last_price = price * scale
        inst.price_at = data.get('time') or timezone.now()
        today = timezone.localtime(inst.price_at).date() if inst.price_at else None
        before = PriceBar.objects.filter(instrument=inst)
        if today:
            before = before.filter(date__lt=today)
        prev = before.order_by('-date').first()
        inst.prev_close = prev.close if prev else None
    inst.market_open = bool(data.get('open'))
    inst.checked_at = timezone.now()
    inst.save()


def add_instrument(symbol, picked=None):
    """The instrument for a symbol, made from the provider the first time."""
    inst = Instrument.objects.filter(symbol=symbol).first()
    if inst:
        return inst
    picked = picked or {}
    if paused():
        raise LookupError(pause_text() + '.')
    data = ask(PROVIDER.quote, symbol, seconds=10)
    kind = picked.get('kind') or data.get('kind') or 'share'
    inst = Instrument(symbol=symbol[:32], name=(picked.get('name') or data.get('name') or symbol)[:160],
                      kind=kind, sector=(picked.get('sector') or ('Fund' if kind in ('etf', 'fund') else ''))[:60],
                      country=(picked.get('country') or '')[:60])
    inst.save()
    _apply(inst, data)
    return inst


INDEX_CCY = {'^GSPC': 'USD', '^STOXX': 'EUR', '^STOXX50E': 'EUR', '^FTSE': 'GBP', '^GDAXI': 'EUR'}


def index(symbol, name):
    """An index for comparison - made without asking the network; its
    prices come with the next refresh."""
    inst, _ = Instrument.objects.get_or_create(
        symbol=symbol, defaults={'name': name, 'kind': 'index', 'currency': INDEX_CCY.get(symbol, 'USD')})
    return inst


def needs_refresh(instruments, since=None):
    """RB06.2: would refresh() ask the network? Pages answer at once from
    what is stored and, when this is true, fetch afterwards."""
    if paused():
        return False             # RB07.5: nothing to fetch while Yahoo asks us to wait
    cut = timezone.now() - dt.timedelta(minutes=CACHE_MINUTES)
    for i in instruments:
        if not i.checked_at or i.checked_at < cut:
            return True
        if since and (i.history_from is None or i.history_from > since):
            return True
    return False


def refresh(instruments, force=False, since=None):
    """RB06.1: never raises - see _refresh."""
    try:
        return _refresh(instruments, force, since)
    except Exception:
        log.exception('investments: refresh failed')
        return len(instruments)


def _refresh(instruments, force=False, since=None):
    """Bring the prices of these instruments up to date - those not asked
    for in the last few minutes - and, with `since`, their daily closes from
    then (one request per share does both). All at once, and for
    PAGE_SECONDS at most (RB06.1: the first open after the import waited
    on eleven shares one by one): what has not answered by then is left for
    the next open, the page shows the last known price. Returns how many
    could not be fetched."""
    from concurrent.futures import wait
    if paused():
        return 0                 # RB07.5: Yahoo asked us to wait - the last known prices stand
    cut = timezone.now() - dt.timedelta(minutes=CACHE_MINUTES)
    jobs = []
    for inst in instruments:
        need_hist = bool(since) and (inst.history_from is None or inst.history_from > since)
        stale = force or not inst.checked_at or inst.checked_at < cut
        if not (need_hist or stale):
            continue
        if need_hist:
            start = since
        else:
            last = PriceBar.objects.filter(instrument=inst).order_by('-date').values_list('date', flat=True).first()
            start = (last - dt.timedelta(days=5)) if last else None
        jobs.append((inst, start, need_hist))
    def get(job):
        inst, start, _h = job
        return PROVIDER.quote(inst.symbol, start=start)

    # RB06.1: a share with no sector or country gets them from Yahoo, once a
    # day at most until it has them (typed ones are never replaced).
    prof = [i for i in instruments if i.kind == 'share' and not (i.sector and i.country)
            and not cache.get('inv_prof:' + i.symbol)]
    ex = ThreadPoolExecutor(max_workers=8)
    futs = {ex.submit(get, j): j for j in jobs}
    pfuts = {ex.submit(PROVIDER.profile, i.symbol): i for i in prof}
    done, _late = wait(list(futs) + list(pfuts), timeout=PAGE_SECONDS)
    ex.shutdown(wait=False, cancel_futures=True)
    for f, inst in pfuts.items():
        cache.set('inv_prof:' + inst.symbol, 1, 86400)
        if f in done and f.exception() is not None:
            note(f.exception())
        if f in done and f.exception() is None:
            got = f.result()
            changed = []
            for k in ('sector', 'country'):
                if not getattr(inst, k) and got.get(k):
                    setattr(inst, k, got[k][:60])
                    changed.append(k)
            if changed:
                inst.save(update_fields=changed)
    failed = 0
    for f, (inst, start, need_hist) in futs.items():
        if f not in done or f.exception() is not None:
            failed += 1
            note(f.exception() if f in done else None)
            log.warning('investments price %s failed: %s', inst.symbol,
                        f.exception() if f in done else 'too slow')
            continue
        _apply(inst, f.result(), since=start if need_hist else None)
    if futs and failed == len(futs):
        pause(QUIET_MINUTES, 'is not answering (no price came back)')
    return failed


def ensure_history(inst, since):
    """Daily closes from `since` - fetched once, then topped up by refresh()."""
    if inst.history_from and inst.history_from <= since:
        return True
    # RB06.1: never more than a few long fetches in one page; the rest
    # follow on the next open (a chart drawn from what is there meanwhile).
    budget = cache.get('inv_hist_budget', 0)
    if budget >= HISTORY_PER_MINUTE:
        return False
    cache.set('inv_hist_budget', budget + 1, 60)
    if paused():
        return False
    try:
        _apply(inst, PROVIDER.quote(inst.symbol, start=since), since=since)
        return True
    except Exception as e:
        note(e)
        log.warning('investments history %s failed: %s', inst.symbol, e)
        return False


# ---- exchange rates ---------------------------------------------------------
def ensure_fx(currencies, since, force=False):
    """ECB rates for these currencies from `since`, stored. RB06.1: never
    raises; after a failure not tried again for ten minutes (unless forced -
    the Refresh button), so a service that is down never holds every page."""
    try:
        plan = fx_plan(currencies, since, force)
        if plan is None:
            return True
        if plan is False:
            return False
        return fx_save(plan, fx_fetch(plan))
    except Exception:
        log.exception('investments: exchange rates failed')
        return False


def fx_plan(currencies, since, force=False):
    """What to ask for - reads the database only. None: nothing needed;
    False: not now (failed lately); else (currencies, start)."""
    want = sorted({c for c in currencies if c and c != 'EUR'})
    if not want:
        return None
    if cache.get('inv_fx_fail') and not force:
        return False
    starts = []
    for c in want:
        first = FxRate.objects.filter(currency=c).order_by('date').values_list('date', flat=True).first()
        if first is None or first > since:
            starts.append(since)
    key = 'inv_fx_checked:' + ','.join(want)
    if not starts and cache.get(key):
        return None
    start = min(starts) if starts else min(
        (FxRate.objects.filter(currency=c).order_by('-date').values_list('date', flat=True).first() or since)
        for c in want) - dt.timedelta(days=3)
    return (want, start)


def fx_fetch(plan):
    """The network only - safe in a thread. The ECB, and Yahoo's rates when
    the ECB does not answer. {} when neither does."""
    want, start = plan
    try:
        rows = PROVIDER.ecb(want, start)
        if rows:
            return rows
        raise ValueError('the ECB returned no rates')
    except Exception as e:
        log.warning('investments ECB rates failed: %s - trying Yahoo', e)
    try:
        return PROVIDER.fx(want, start) or {}
    except Exception as e:
        note(e)
        log.warning('investments Yahoo rates failed too: %s', e)
        return {}


def fx_save(plan, rows):
    """Store what came back - in the request's own thread."""
    want, start = plan
    if not rows:
        cache.set('inv_fx_fail', 1, 600)       # not asked again for ten minutes
        return False
    have = set(FxRate.objects.filter(currency__in=want, date__gte=start).values_list('currency', 'date'))
    FxRate.objects.bulk_create([FxRate(currency=c, date=d, per_eur=Decimal(v).quantize(Decimal('0.00000001')))
                                for (c, d), v in rows.items() if (c, d) not in have],
                               batch_size=500, ignore_conflicts=True)
    cache.set('inv_fx_checked:' + ','.join(want), 1, FX_CHECK_MINUTES * 60)
    return True


# ---- dividends (RB07) ---------------------------------------------------------------
DIV_HOURS = 24          # a share's dividends are asked for once a day at most


def needs_dividends(instruments):
    if paused():
        return False
    cut = timezone.now() - dt.timedelta(hours=DIV_HOURS)
    return any(i.kind in ('share', 'etf', 'fund') and (not i.div_checked_at or i.div_checked_at < cut)
               for i in instruments)


def refresh_dividends(instruments, force=False, seconds=None):
    """Dividend history and the next announced date for these shares - all
    at once, PAGE_SECONDS at most; the threads only fetch, saving is here.
    Never raises. Returns how many could not be fetched."""
    try:
        from concurrent.futures import wait
        cut = timezone.now() - dt.timedelta(hours=DIV_HOURS)
        todo = [i for i in instruments if i.kind in ('share', 'etf', 'fund')
                and (force or not i.div_checked_at or i.div_checked_at < cut)]
        if not todo or paused():
            return 0
        # RB07.2: from the first purchase (or three years), so the Value page
        # can count the dividends of any period
        first = dict(Trade.objects.filter(instrument__in=todo).values('instrument')
                     .annotate(d=Min('date')).values_list('instrument', 'd'))
        three = timezone.localdate() - dt.timedelta(days=3 * 365)
        ex = ThreadPoolExecutor(max_workers=8)
        futs = {ex.submit(PROVIDER.dividends, i.symbol,
                          min(first.get(i.id) or three, three) - dt.timedelta(days=30)): i for i in todo}
        done, _late = wait(futs, timeout=seconds or PAGE_SECONDS)
        ex.shutdown(wait=False, cancel_futures=True)
        failed = 0
        for f, inst in futs.items():
            if f not in done or f.exception() is not None:
                failed += 1
                note(f.exception() if f in done else None)
                log.warning('investments dividends %s failed: %s', inst.symbol,
                            f.exception() if f in done else 'too slow')
                # RB07.5: try it again in an hour, not on every open
                inst.div_checked_at = timezone.now() - dt.timedelta(hours=DIV_HOURS - 1)
                inst.save(update_fields=['div_checked_at'])
                continue
            data = f.result()
            raw = data.get('currency') or ''
            _ccy, scale = MINOR.get(raw, (raw, Decimal('1')))
            have = dict(Dividend.objects.filter(instrument=inst).values_list('ex_date', 'amount'))
            new = []
            for d, a in data.get('history') or []:
                a = (a * scale).quantize(Decimal('0.000001'))
                if d not in have:
                    new.append(Dividend(instrument=inst, ex_date=d, amount=a))
                elif have[d] != a:
                    Dividend.objects.filter(instrument=inst, ex_date=d).update(amount=a)
            if new:
                Dividend.objects.bulk_create(new, ignore_conflicts=True)
            inst.next_ex_date = data.get('next_ex') or None
            inst.next_pay_date = data.get('next_pay') or None
            inst.div_checked_at = timezone.now()
            inst.save(update_fields=['next_ex_date', 'next_pay_date', 'div_checked_at'])
        return failed
    except Exception:
        log.exception('investments: dividends failed')
        return len(instruments)


class Rates:
    """Exchange rates looked up in memory: base per one unit of a currency
    on (or before) a date. Loads what it needs once."""

    def __init__(self, base):
        self.base = base
        self._s = {}

    def _series(self, c):
        if c not in self._s:
            rows = list(FxRate.objects.filter(currency=c).order_by('date').values_list('date', 'per_eur'))
            self._s[c] = ([r[0] for r in rows], [r[1] for r in rows])
        return self._s[c]

    def per_eur(self, c, d=None):
        if c == 'EUR':
            return Decimal('1')
        dates, vals = self._series(c)
        if not vals:
            return None
        if d is None:
            return vals[-1]
        import bisect
        i = bisect.bisect_right(dates, d) - 1
        return vals[i] if i >= 0 else vals[0]

    def rate(self, c, d=None):
        """Units of the base currency for one unit of `c`."""
        if c == self.base:
            return Decimal('1')
        a, b = self.per_eur(c, d), self.per_eur(self.base, d)
        if not a or not b:
            return None
        return b / a

    def latest_date(self, c):
        dates, _v = self._series(c)
        return dates[-1] if dates else None
