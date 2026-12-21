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
from django.utils import timezone

from .models import FxRate, Instrument, PriceBar

log = logging.getLogger(__name__)

CACHE_MINUTES = 5            # a price younger than this is not asked for again
FX_CHECK_MINUTES = 60        # the ECB publishes once a day, around 16:00 CET
TIMEOUT = 12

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
        for r in yf.Search(q, max_results=12, news_count=0).quotes:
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
            h = t.history(start=start.isoformat(), interval='1d', auto_adjust=False, actions=False)
        else:
            h = t.history(period='7d', interval='1d', auto_adjust=False, actions=False)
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

    def ecb(self, currencies, start):
        """{(currency, date): units per euro} from the ECB since `start`."""
        import requests
        url = ('https://data-api.ecb.europa.eu/service/data/EXR/D.%s.EUR.SP00.A'
               % '+'.join(sorted(currencies)))
        r = requests.get(url, params={'startPeriod': start.isoformat(), 'format': 'csvdata'},
                         timeout=TIMEOUT, headers={'Accept': 'text/csv'})
        r.raise_for_status()
        out = {}
        for row in csv.DictReader(io.StringIO(r.text)):
            v = D(row.get('OBS_VALUE'))
            if v:
                out[(row['CURRENCY'], dt.date.fromisoformat(row['TIME_PERIOD']))] = v
        return out


PROVIDER = Yahoo()


# ---- instruments -----------------------------------------------------------
def search(q):
    """Listings for a ticker or a company name - for the Add a trade search."""
    q = (q or '').strip()
    if len(q) < 1:
        return []
    key = 'inv_search:' + q.lower()[:60]
    hit = cache.get(key)
    if hit is not None:
        return hit
    try:
        rows = PROVIDER.search(q)
    except Exception as e:                       # the network, Yahoo changing
        log.warning('investments search %r failed: %s', q, e)
        raise LookupError('The share search is not answering just now. Try again in a minute.')
    for r in rows:
        ccy, country = EXCH.get(r.pop('exchange_code', ''), ('', ''))
        r['currency'] = ccy
        r['country'] = country
        r['known'] = Instrument.objects.filter(symbol=r['symbol']).exists()
    cache.set(key, rows, 600)
    return rows


def _apply(inst, data, since=None):
    """Store what the provider returned on the instrument and its bars."""
    raw = data.get('currency') or ''
    ccy, scale = MINOR.get(raw, (raw.upper(), Decimal('1')))
    if ccy:
        inst.currency = ccy
    if data.get('exchange'):
        inst.exchange = data['exchange'][:60]
    bars = [(d, c * scale) for d, c in data.get('bars') or []]
    for d, c in bars:
        PriceBar.objects.update_or_create(instrument=inst, date=d, defaults={'close': c})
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
    data = PROVIDER.quote(symbol)
    kind = picked.get('kind') or data.get('kind') or 'share'
    inst = Instrument(symbol=symbol[:32], name=(picked.get('name') or data.get('name') or symbol)[:160],
                      kind=kind, sector=(picked.get('sector') or ('Fund' if kind in ('etf', 'fund') else ''))[:60],
                      country=(picked.get('country') or '')[:60])
    inst.save()
    _apply(inst, data)
    return inst


def refresh(instruments, force=False):
    """Bring the prices of these instruments up to date - those not asked
    for in the last few minutes - several at once. Never raises: a failed
    one keeps its last price. Returns how many could not be fetched."""
    cut = timezone.now() - dt.timedelta(minutes=CACHE_MINUTES)
    todo = [i for i in instruments if force or not i.checked_at or i.checked_at < cut]
    if not todo:
        return 0

    # The database is read here, in this thread; the threads only talk to
    # the provider (a thread would open a connection of its own and keep it).
    jobs = []
    for inst in todo:
        last = PriceBar.objects.filter(instrument=inst).order_by('-date').values_list('date', flat=True).first()
        jobs.append((inst, (last - dt.timedelta(days=5)) if last else None))

    def get(job):
        inst, start = job
        try:
            return inst, PROVIDER.quote(inst.symbol, start=start), None
        except Exception as e:
            return inst, None, e

    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(get, jobs))
    failed = 0
    for inst, data, err in results:
        if err or not data:
            failed += 1
            log.warning('investments price %s failed: %s', inst.symbol, err)
            continue
        _apply(inst, data)
    return failed


def ensure_history(inst, since):
    """Daily closes from `since` - fetched once, then topped up by refresh()."""
    if inst.history_from and inst.history_from <= since:
        return True
    try:
        _apply(inst, PROVIDER.quote(inst.symbol, start=since), since=since)
        return True
    except Exception as e:
        log.warning('investments history %s failed: %s', inst.symbol, e)
        return False


# ---- exchange rates ---------------------------------------------------------
def ensure_fx(currencies, since):
    """ECB rates for these currencies from `since`, stored; topped up at
    most once an hour. Never raises."""
    want = sorted({c for c in currencies if c and c != 'EUR'})
    if not want:
        return True
    have = {c: FxRate.objects.filter(currency=c).order_by('date').values_list('date', flat=True)
            for c in want}
    starts = []
    for c in want:
        first = have[c].first()
        if first is None or first > since:
            starts.append(since)
    key = 'inv_fx_checked:' + ','.join(want)
    if not starts and cache.get(key):
        return True
    start = min(starts) if starts else min(
        (FxRate.objects.filter(currency=c).order_by('-date').values_list('date', flat=True).first() or since)
        for c in want) - dt.timedelta(days=3)
    try:
        rows = PROVIDER.ecb(want, start)
    except Exception as e:
        log.warning('investments ECB rates failed: %s', e)
        cache.set(key, 1, 600)             # not asked again for ten minutes
        return False
    for (c, d), v in rows.items():
        FxRate.objects.update_or_create(currency=c, date=d, defaults={'per_eur': v})
    cache.set(key, 1, FX_CHECK_MINUTES * 60)
    return True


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
