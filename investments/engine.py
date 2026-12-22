"""RB06, 21 Dec 2026 - the Share Tracker's arithmetic.

AVERAGE COST. A buy adds its shares and its cost (price x quantity + fees);
a sell takes shares out at the average cost of what is held, and the
difference from what the sale brought in (less its fees) is the realised
profit. A split changes the number of shares, never the cost. A dividend is
income: gross, tax withheld and net, kept apart from the shares.

TWO CURRENCIES, KEPT TOGETHER. Every cost is held in the share's own
currency and in the base currency, the latter at the rate of the trade's
own day (Trade.fx_rate) - so what you paid never changes afterwards. Today's
value is the latest price at the latest ECB rate. The profit then splits
into what the share price did and what the currency did.
"""
import bisect
import datetime as dt
from collections import defaultdict
from decimal import Decimal

from django.utils import timezone

from .market import Rates
from .models import PriceBar, Settings, Trade

Z = Decimal('0')
ONE = Decimal('1')


class Position:
    def __init__(self, inst):
        self.inst = inst
        self.qty = Z
        self.cost_ccy = Z            # what is held cost, in the share's currency
        self.cost_base = Z           # ... and in the base currency, at each trade's own rate
        self.realised = Z            # base
        self.div_gross = Z           # base
        self.div_tax = Z
        self.fees = Z                # base, every buy and sell
        self.bought = Z              # base, every buy's cost (for the reports)
        self.trades = []
        self.accounts = set()
        # filled by value():
        self.price = self.value = self.unrealised = self.pct = None
        self.today = self.today_pct = self.price_effect = self.currency_effect = None
        self.fx_now = None

    @property
    def open(self):
        return self.qty > Z

    @property
    def avg_cost(self):
        return (self.cost_ccy / self.qty) if self.qty else None

    @property
    def div_net(self):
        return self.div_gross - self.div_tax

    def apply(self, t):
        self.trades.append(t)
        self.accounts.add(t.account_id)
        fx = t.fx_rate or ONE
        if t.kind == Trade.BUY:
            c = t.quantity * t.price + t.fees
            self.qty += t.quantity
            self.cost_ccy += c
            self.cost_base += c * fx
            self.fees += t.fees * fx
            self.bought += c * fx
        elif t.kind == Trade.SELL:
            q = min(t.quantity, self.qty) if self.qty else t.quantity
            share = (q / self.qty) if self.qty else ONE
            out_ccy, out_base = self.cost_ccy * share, self.cost_base * share
            proceeds = (t.quantity * t.price - t.fees) * fx
            self.realised += proceeds - out_base
            self.fees += t.fees * fx
            self.qty -= q
            self.cost_ccy -= out_ccy
            self.cost_base -= out_base
            if self.qty <= Z:
                self.qty, self.cost_ccy, self.cost_base = Z, Z, Z
        elif t.kind == Trade.SPLIT:
            if t.ratio_from:
                self.qty = self.qty * Decimal(t.ratio_to) / Decimal(t.ratio_from)
        elif t.kind == Trade.DIVIDEND:
            self.div_gross += t.amount * fx
            self.div_tax += t.tax * fx

    def value_at(self, rates):
        """Today's value from the latest price and rate."""
        inst = self.inst
        self.price = inst.last_price
        self.fx_now = rates.rate(inst.currency) if inst.currency else None
        if self.price is None or self.fx_now is None or not self.open:
            return
        self.value = self.qty * self.price * self.fx_now
        self.unrealised = self.value - self.cost_base
        self.pct = (self.unrealised / self.cost_base * 100) if self.cost_base else None
        # price effect at the rate paid on average; the rest is currency
        paid_fx = (self.cost_base / self.cost_ccy) if self.cost_ccy else self.fx_now
        self.price_effect = (self.qty * self.price - self.cost_ccy) * paid_fx
        self.currency_effect = self.unrealised - self.price_effect
        # RB07.5 - "Today" is today's trading only: until the market opens
        # (the latest price is from an earlier day) it is nil, and the price
        # shown is the last close.
        if inst.price_at and timezone.localtime(inst.price_at).date() < timezone.localdate():
            self.today, self.today_pct = Z, Z
        elif inst.prev_close:
            self.today = self.qty * (self.price - inst.prev_close) * self.fx_now
            self.today_pct = (self.price / inst.prev_close - 1) * 100


def trades_for(user, account=None, until=None):
    qs = Trade.objects.filter(owner=user).select_related('instrument', 'account').order_by('date', 'id')
    if account:
        qs = qs.filter(account=account)
    if until:
        qs = qs.filter(date__lte=until)
    return list(qs)


def positions(user, account=None, until=None):
    """{instrument_id: Position}, every instrument ever traded."""
    out = {}
    for t in trades_for(user, account, until):
        p = out.get(t.instrument_id)
        if p is None:
            p = out[t.instrument_id] = Position(t.instrument)
        p.apply(t)
    return out


class Portfolio:
    """The whole picture for the front pages."""

    def __init__(self, user, account=None):
        self.base = Settings.for_user(user).base_currency
        self.rates = Rates(self.base)
        self.all = positions(user, account)
        for p in self.all.values():
            p.value_at(self.rates)
        self.holdings = sorted([p for p in self.all.values() if p.open],
                               key=lambda p: -(p.value or p.cost_base))
        self.closed = sorted([p for p in self.all.values() if not p.open], key=lambda p: p.inst.name)
        h = self.holdings
        self.value = sum((p.value for p in h if p.value is not None), Z)
        self.invested = sum((p.cost_base for p in h), Z)
        self.priced = all(p.value is not None for p in h)
        # RB06.1: said on the page - never left out of the totals quietly
        self.no_price = [p for p in h if p.price is None]
        self.no_rate = [p for p in h if p.price is not None and p.fx_now is None]
        known = [p for p in h if p.value is not None]
        self.unrealised = sum((p.unrealised for p in known), Z)
        cost_known = sum((p.cost_base for p in known), Z)
        self.pct = (self.unrealised / cost_known * 100) if cost_known else None
        self.today = sum((p.today for p in h if p.today is not None), Z)
        start = self.value - self.today
        self.today_pct = (self.today / start * 100) if start else None
        self.realised = sum((p.realised for p in self.all.values()), Z)
        self.dividends = sum((p.div_net for p in self.all.values()), Z)
        for p in h:
            p.weight = (p.value / self.value * 100) if (p.value and self.value) else None
        from .market import pause_text
        self.pause = pause_text()          # RB07.5: why the prices are the last known, if Yahoo is paused
        stamps = [p.inst.price_at for p in h if p.inst.price_at]
        self.as_of = max(stamps) if stamps else None
        self.open_markets = [p.inst for p in h if p.inst.market_open]

    def split(self, attr):
        """[(label, value, %)] by instrument attribute (currency, sector,
        country) or 'holding'."""
        acc = defaultdict(lambda: Z)
        for p in self.holdings:
            if p.value is None:
                continue
            key = p.inst.name if attr == 'holding' else (getattr(p.inst, attr) or 'Not set')
            acc[key] += p.value
        tot = sum(acc.values(), Z)
        rows = sorted(acc.items(), key=lambda kv: -kv[1])
        return [(k, v, (v / tot * 100) if tot else Z) for k, v in rows]


# ---- value over time ---------------------------------------------------------
class _Closes:
    def __init__(self, inst_ids):
        self.s = defaultdict(lambda: ([], []))
        for iid, d, c in PriceBar.objects.filter(instrument_id__in=inst_ids).order_by('date').values_list(
                'instrument_id', 'date', 'close'):
            self.s[iid][0].append(d)
            self.s[iid][1].append(c)

    def on(self, iid, d):
        dates, vals = self.s[iid]
        i = bisect.bisect_right(dates, d) - 1
        return vals[i] if i >= 0 else None


def series(user, start, end, points=60, account=None):
    """[(date, value, invested)] in the base currency, about `points` days
    from start to end. Value uses each day's close and that day's ECB rate;
    invested is the cost of what was held that day."""
    base = Settings.for_user(user).base_currency
    rates = Rates(base)
    trades = trades_for(user, account, until=end)
    if not trades:
        return []
    start = max(start, trades[0].date)
    days = (end - start).days
    if days < 0:
        return []
    step = max(1, days // max(points - 1, 1))
    dates = [start + dt.timedelta(days=i) for i in range(0, days + 1, step)]
    if dates[-1] != end:
        dates.append(end)
    closes = _Closes({t.instrument_id for t in trades})
    pos, i, out = {}, 0, []
    for d in dates:
        while i < len(trades) and trades[i].date <= d:
            t = trades[i]
            pos.setdefault(t.instrument_id, Position(t.instrument)).apply(t)
            i += 1
        value = invested = Z
        for iid, p in pos.items():
            if not p.open:
                continue
            invested += p.cost_base
            c = closes.on(iid, d)
            fx = rates.rate(p.inst.currency, d) if p.inst.currency else None
            if c is not None and fx is not None:
                value += p.qty * c * fx
            else:
                value += p.cost_base               # no price yet: count it at cost
        out.append((d, value, invested))
    return out


def period_return(user, start, end, account=None):
    """The portfolio's return over a period, in %; None with nothing held.
    RB07.2: dividends are those received in the period (the dividend
    calendar's, gross) - not only recorded ones, which were none. From the
    first purchase it is the total gain with the dividends, over what was
    put in - the same as the Share Tracker's Total gain, plus dividends.
    Otherwise flows are taken out (simple Dietz): (end value - start value -
    money put in + dividends) over (start value + half the money put in)."""
    f = period_figures(user, start, end, account)
    return f['pct'] if f else None


def period_figures(user, start, end, account=None):
    """RB07.2 - {'v0','v1','flows','change','dividends','gain','pct'} for a
    period, in the base currency (see period_return)."""
    from investments import calendar as C
    s = series(user, start, end, points=2, account=account)
    if not s:
        return None
    trades = trades_for(user, account, until=end)
    whole = start <= trades[0].date
    v0, v1 = s[0][1], s[-1][1]
    flows = buys = Z
    for t in trades:
        if t.date <= start and not whole:
            continue
        fx = t.fx_rate or ONE
        if t.kind == Trade.BUY:
            flows += (t.quantity * t.price + t.fees) * fx
            buys += (t.quantity * t.price + t.fees) * fx
        elif t.kind == Trade.SELL:
            flows -= (t.quantity * t.price - t.fees) * fx
    divs = sum((e.gross_base or Z for e in C.received(user, start, end)), Z)
    if whole:
        change = v1 - flows
        pct = (change + divs) / buys * 100 if buys else None
    else:
        change = v1 - v0 - flows
        denom = v0 + flows / 2
        pct = (change + divs) / denom * 100 if denom else None
    return {'v0': v0, 'v1': v1, 'flows': flows, 'change': change, 'dividends': divs,
            'gain': change + divs, 'pct': pct}


def index_return(inst, base, start, end):
    """An index's change over the period, in the base currency, in %."""
    rates = Rates(base)
    c = _Closes([inst.id])
    a, b = c.on(inst.id, start), c.on(inst.id, end)
    fa, fb = rates.rate(inst.currency, start), rates.rate(inst.currency, end)
    if not (a and b and fa and fb):
        return None
    return ((b * fb) / (a * fa) - 1) * 100


# ---- the year (any period) for the tax return -------------------------------
def period_report(user, start, end):
    """Every sale (with its realised profit), every dividend and the fees in
    the period, in the base currency."""
    base = Settings.for_user(user).base_currency
    pos, sales, divs = {}, [], []
    fees = Z
    for t in trades_for(user, until=end):
        p = pos.setdefault(t.instrument_id, Position(t.instrument))
        before = p.realised
        p.apply(t)
        if t.date < start:
            continue
        fx = t.fx_rate or ONE
        if t.kind in (Trade.BUY, Trade.SELL):
            fees += t.fees * fx
        if t.kind == Trade.SELL:
            sales.append({'t': t, 'proceeds': (t.quantity * t.price - t.fees) * fx,
                          'profit': p.realised - before})
        elif t.kind == Trade.DIVIDEND:
            divs.append({'t': t, 'gross': t.amount * fx, 'tax': t.tax * fx,
                         'net': (t.amount - t.tax) * fx})
    return {'base': base, 'sales': sales, 'dividends': divs, 'fees': fees,
            'realised': sum((s['profit'] for s in sales), Z),
            'div_gross': sum((d['gross'] for d in divs), Z),
            'div_tax': sum((d['tax'] for d in divs), Z),
            'div_net': sum((d['net'] for d in divs), Z)}


def dividends_by_month(user, year):
    base_rows = [Z] * 12
    for t in Trade.objects.filter(owner=user, kind=Trade.DIVIDEND, date__year=year):
        base_rows[t.date.month - 1] += (t.amount - t.tax) * (t.fx_rate or ONE)
    return base_rows
