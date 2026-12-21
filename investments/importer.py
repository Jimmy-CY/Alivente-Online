"""RB06, 21 Dec 2026 - Import holdings: opening balances from a file.

For holdings bought before the Share Tracker (Demetri's 11 from his old app).
Each row becomes one Buy: the shares at their average cost, on the date it
was bought. A cost in the base currency, when given, sets the rate so the
cost comes out exactly as the old app had it; without one, the ECB rate of
the day is used.

Two steps, as with every change to live data: the file is read and checked
and shown (nothing saved), and only "Import these" saves. A row already
imported (same share, date and quantity) is skipped, so a second run does
not double anything.

Columns (a header row; comma or semicolon; dates as 2025-03-14 or 14/03/2025):
    symbol, quantity, avg_price, currency, date, account, cost_base, name
symbol is Yahoo's (SHEL.L, AAPL, NESN.SW); avg_price in the share's own
currency - pounds for London, not pence; cost_base and name optional.
"""
import csv
import datetime as dt
import io
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from . import market
from .models import CURRENCIES, Account, Instrument, Settings, Trade

COLUMNS = ['symbol', 'quantity', 'avg_price', 'currency', 'date', 'account', 'cost_base', 'name']


def _dec(s):
    s = (s or '').strip().replace(' ', '').replace(',', '')
    if not s:
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return False


def _date(s):
    s = (s or '').strip()
    for f in ('%Y-%m-%d', '%d/%m/%Y', '%d.%m.%Y', '%d-%m-%Y'):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def read(text, user):
    """[{row, symbol, ..., problems: [..]}] - checks only, saves nothing."""
    text = (text or '').lstrip('\ufeff')
    if not text.strip():
        return [], ['The file is empty.']
    try:
        dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=',;\t')
    except csv.Error:
        dialect = csv.excel
    rd = csv.DictReader(io.StringIO(text), dialect=dialect)
    head = [h.strip().lower() for h in (rd.fieldnames or [])]
    missing = [c for c in ('symbol', 'quantity', 'avg_price', 'currency', 'date') if c not in head]
    if missing:
        return [], ['The header row needs: %s.' % ', '.join(missing)]
    base = Settings.for_user(user).base_currency
    today = timezone.localdate()
    rows = []
    for n, raw in enumerate(rd, start=2):
        r = {k.strip().lower(): (v or '').strip() for k, v in raw.items() if k}
        if not any(r.values()):
            continue
        p = []
        sym = r.get('symbol', '').upper()
        q, a, cb = _dec(r.get('quantity')), _dec(r.get('avg_price')), _dec(r.get('cost_base'))
        c = r.get('currency', '').upper()
        d = _date(r.get('date'))
        if not sym:
            p.append('No symbol.')
        if not q or q <= 0:
            p.append('The quantity is not a number above 0.')
        if not a or a <= 0:
            p.append('The average price is not a number above 0.')
        if c not in CURRENCIES:
            p.append('Currency %r is not one the tracker knows.' % c)
        if not d:
            p.append('The date is missing or not a date (2025-03-14 or 14/03/2025).')
        elif d > today:
            p.append('The date is in the future.')
        if cb is False:
            p.append('cost_base is not a number.')
        acct = (r.get('account') or 'Main account')[:80]
        inst = Instrument.objects.filter(symbol=sym).first()
        dup = False
        if inst and d and q:
            dup = Trade.objects.filter(owner=user, instrument=inst, kind=Trade.BUY, date=d, quantity=q).exists()
        rate = None
        if q and a and cb:
            rate = cb / (q * a)
        elif c == base:
            rate = Decimal('1')
        rows.append({'line': n, 'symbol': sym, 'name': r.get('name', ''), 'quantity': q, 'avg_price': a,
                     'currency': c, 'date': d, 'account': acct, 'cost_base': cb or (q * a * rate if (q and a and rate) else None),
                     'rate': rate, 'duplicate': dup, 'problems': p})
    if not rows:
        return [], ['No rows under the header.']
    return rows, []


def save(rows, user):
    """Import the rows without problems or duplicates. Returns (made, notes)."""
    base = Settings.for_user(user).base_currency
    made, notes = 0, []
    for r in rows:
        if r['problems'] or r['duplicate']:
            continue
        try:
            inst = market.add_instrument(r['symbol'], {'name': r['name']} if r['name'] else None)
        except Exception:
            notes.append('Line %d, %s: the price service could not find it just now - not imported.' % (r['line'], r['symbol']))
            continue
        if inst.currency and inst.currency != r['currency']:
            notes.append('Line %d, %s: Yahoo prices it in %s, the file says %s - not imported.'
                         % (r['line'], r['symbol'], inst.currency, r['currency']))
            continue
        acct, _ = Account.objects.get_or_create(owner=user, name=r['account'])
        rate = r['rate']
        if rate is None:
            market.ensure_fx({r['currency'], base}, r['date'] - dt.timedelta(days=7))
            rate = market.Rates(base).rate(r['currency'], r['date'])
            if rate is None:
                notes.append('Line %d, %s: no ECB rate for %s - not imported.' % (r['line'], r['symbol'], r['date']))
                continue
        Trade.objects.create(owner=user, account=acct, instrument=inst, kind=Trade.BUY, date=r['date'],
                             quantity=r['quantity'], price=r['avg_price'], fees=Decimal('0'),
                             currency=r['currency'], fx_rate=rate, note='Opening balance (imported)')
        made += 1
    return made, notes
