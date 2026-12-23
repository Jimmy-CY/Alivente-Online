"""RB09, 23 Dec 2026 - Performance: % a year and against the market.

% A YEAR (annualised return, XIRR). Each holding's money in and out, dated:
what was paid for each purchase (out), what each sale brought (in), the
dividends received while it was held (in - the dividend calendar's, gross)
and what it is worth today (in). The yearly rate that turns the one into the
other is its % a year - a share bought in 2015 and one bought in 2025 are
then compared fairly. Under a year it is not annualised (a few months'
move turned into a yearly rate is meaningless): the plain return is shown.
The portfolio's is the same over every holding together, sold ones too.

AGAINST THE MARKET. The portfolio's return over a period, leaving out money
put in or taken out (a purchase is not growth): the period is cut into short
steps, each step's return is (value at the end - value at the start - money
put in + dividends) over (value at the start + half the money put in), and
the steps are chained (time-weighted, as funds report). Benchmarks are funds
that reinvest their dividends, so both sides include them: iShares Core MSCI
World (IWDA, Amsterdam, in euros) and iShares Core S&P 500 (CSPX, London, in
dollars, turned into euros at each day's rate). All lines start at 100.

FROM THE START OF TRACKING (Demetri, 23 Dec 2026). The holdings were brought
in as they stand today - each at its average cost and first purchase date -
without the shares sold before or the dividends on them (Alphabet: 1,440
bought, 1,080 sold and only the 360 left recorded). So everything here counts
from the day trades were first recorded (tracking_start): each holding enters
at what it was worth that day, and from then on every purchase, sale and
dividend counts. Longer periods appear once there is that much history.
"""
import datetime as dt
from collections import defaultdict
from decimal import Decimal

from django.utils import timezone

from . import engine, market
from .models import Instrument, Settings, Trade

Z = Decimal('0')
ONE = Decimal('1')

# symbol, name, currency - accumulating funds: their price includes the dividends
BENCHMARKS = [('IWDA.AS', 'MSCI World', 'EUR'), ('CSPX.L', 'S&P 500', 'USD')]


def tracking_start(user):
    """The day the first trade was recorded here (21 Dec 2026 for the
    import): performance and dividends received count from then."""
    from django.db.models import Min
    first = Trade.objects.filter(owner=user).aggregate(c=Min('created'))['c']
    if not first:
        return None
    return timezone.localtime(first).date()


def benchmarks():
    """The benchmark funds, made without asking the network (their prices
    come with the next refresh, like any share's)."""
    out = []
    for sym, name, ccy in BENCHMARKS:
        inst, made = Instrument.objects.get_or_create(
            symbol=sym, defaults={'name': name, 'kind': 'index', 'currency': ccy})
        if not made and (inst.kind != 'index' or inst.currency != ccy):
            inst.kind, inst.currency = 'index', ccy
            inst.save(update_fields=['kind', 'currency'])
        inst.label = name
        out.append(inst)
    return out


# ---- % a year ---------------------------------------------------------------------------
def xirr(flows):
    """[(date, amount)] - money out negative, in positive - to the yearly
    rate (a fraction: 0.25 = 25%), or None when there is none to find."""
    flows = sorted((d, float(a)) for d, a in flows if a)
    if len(flows) < 2 or not any(a < 0 for _, a in flows) or not any(a > 0 for _, a in flows):
        return None
    d0 = flows[0][0]
    yrs = [((d - d0).days / 365.25, a) for d, a in flows]

    def npv(r):
        return sum(a / (1 + r) ** t for t, a in yrs)

    lo, hi = -0.9999, 10.0                       # -99.99% .. +1000% a year
    f_lo, f_hi = npv(lo), npv(hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):                         # bisection: slow but never wanders off
        mid = (lo + hi) / 2
        f = npv(mid)
        if abs(f) < 1e-7:
            break
        if f_lo * f < 0:
            hi, f_hi = mid, f
        else:
            lo, f_lo = mid, f
    return (lo + hi) / 2


def _cash(t):
    """A trade's money in the base currency: purchases out (negative), sales
    in. Dividends come from the calendar, splits move no money."""
    fx = t.fx_rate or ONE
    if t.kind == Trade.BUY:
        return -(t.quantity * t.price + (t.fees or Z)) * fx
    if t.kind == Trade.SELL:
        return (t.quantity * t.price - (t.fees or Z)) * fx
    return Z


def _received(user, today, since=None):
    """{instrument id: [(ex date, gross in base)]} - every dividend received
    after `since` (default: the start of tracking), the calendar's rule."""
    from . import calendar as C
    since = since or tracking_start(user)
    if not since:
        return {}
    out = defaultdict(list)
    for e in C.received(user, since + dt.timedelta(days=1), today, today=today):
        out[e.inst.id].append((e.ex, e.gross_base or Z))
    return out


class Row:
    pass


def holdings(user, today=None):
    """Per holding and for the portfolio, from the start of tracking: since,
    years, paid (worth at the start + purchases since), worth now, sales,
    dividends received, total return and % a year (from a year on).
    Returns (rows, total)."""
    today = today or timezone.localdate()
    start = tracking_start(user)
    if not start:
        return [], None
    base = Settings.for_user(user).base_currency
    rates = market.Rates(base)
    pf = engine.Portfolio(user)
    worth = {h.inst.id: h for h in pf.holdings}
    at_start = engine.positions(user, until=start)
    by = defaultdict(list)
    for t in engine.trades_for(user):
        by[t.instrument_id].append(t)
    closes = engine._Closes(list(by))
    divs = defaultdict(list)
    for iid, lst in _received(user, today, start).items():
        divs[iid] = lst
    rows, all_flows = [], []
    t_paid = t_back = t_divs = t_value = Z
    for iid, trades in by.items():
        r = Row()
        r.inst = trades[0].instrument
        flows = []
        p0 = at_start.get(iid)
        r.start_value = Z
        if p0 and p0.open:                        # held when tracking began: in at its worth that day
            c = closes.on(iid, start)
            fx = rates.rate(r.inst.currency, start) if r.inst.currency else None
            r.start_value = (p0.qty * c * fx) if (c is not None and fx is not None) else p0.cost_base
            flows.append((start, -r.start_value))
        later = [t for t in trades if t.date > start and t.kind in (Trade.BUY, Trade.SELL)]
        flows += [(t.date, _cash(t)) for t in later]
        if not flows:
            continue                              # sold before tracking began
        r.since = start if r.start_value else later[0].date
        r.years = (today - r.since).days / 365.25
        r.paid = r.start_value - sum((a for _, a in flows[1 if r.start_value else 0:] if a < 0), Z)
        r.back = sum((a for _, a in flows if a > 0), Z)
        r.dividends = sum((g for _, g in divs.get(iid, [])), Z)
        flows += divs.get(iid, [])
        h = worth.get(iid)
        r.open = h is not None
        r.value = h.value if (h and h.value) else Z
        if r.value:
            flows.append((today, r.value))
        r.gain = r.value + r.back + r.dividends - r.paid
        r.total_pct = (r.gain / r.paid * 100) if r.paid else None
        x = xirr(flows)
        r.annual = (x * 100) if (x is not None and r.years >= 0.99) else None
        rows.append(r)
        all_flows += flows
        t_paid += r.paid
        t_back += r.back
        t_divs += r.dividends
        t_value += r.value
    tot = Row()
    tot.since = start
    tot.years = (today - start).days / 365.25
    tot.paid, tot.back, tot.dividends, tot.value = t_paid, t_back, t_divs, t_value
    tot.gain = t_value + t_back + t_divs - t_paid
    tot.total_pct = (tot.gain / t_paid * 100) if t_paid else None
    x = xirr(all_flows)
    tot.annual = (x * 100) if (x is not None and tot.years >= 0.99) else None
    rows.sort(key=lambda r: (not r.open, -(r.annual if r.annual is not None else float(r.total_pct or -1e9)), r.inst.name))
    return rows, tot


# ---- against the market -----------------------------------------------------------------
def compare(user, start, end, points=150):
    """{'lines': [(label, series no., [(date, index)])], 'rows': [...],
    'start', 'end', 'years', 'missing'} - the portfolio and each benchmark
    from 100 at the start. rows: label, return over the period (%), % a year
    (from a year on), and for benchmarks the gap to the portfolio."""
    base = Settings.for_user(user).base_currency
    rates = market.Rates(base)
    ts = tracking_start(user)
    if not ts:
        return None
    start = max(start, ts)                       # nothing before tracking counts
    if (end - start).days < 2:
        return None
    s = engine.series(user, start, end, points=points)
    if len(s) < 2:
        return None
    dates = [d for d, _, _ in s]
    start = dates[0]
    trades = [t for t in engine.trades_for(user, until=end) if t.kind in (Trade.BUY, Trade.SELL)]
    divs = []
    for lst in _received(user, end, start).values():
        divs += lst
    mine, idx = [(start, 100.0)], 100.0
    for i in range(1, len(s)):
        d0, d1 = dates[i - 1], dates[i]
        v0, v1 = float(s[i - 1][1]), float(s[i][1])
        put = -float(sum((_cash(t) for t in trades if d0 < t.date <= d1), Z))   # money in (+) or out (-)
        got = float(sum((g for d, g in divs if d0 < d <= d1), Z))
        denom = v0 + put / 2
        r = ((v1 - v0 - put + got) / denom) if denom > 0 else 0.0
        idx *= (1 + r)
        mine.append((d1, idx))
    lines = [('You', 1, mine)]
    # a holding without prices that far back is counted at cost: say so
    missing = []
    for t in trades:
        b = t.instrument.history_from
        if t.instrument.kind != 'index' and (b is None or b > max(start, t.date) + dt.timedelta(days=7)) \
                and t.instrument.name not in missing:
            missing.append(t.instrument.name)
    closes = engine._Closes([b.id for b in benchmarks()])
    for n, b in enumerate(benchmarks(), start=2):
        pts, first = [], None
        for d in dates:
            c = closes.on(b.id, d)
            fx = rates.rate(b.currency, d) if b.currency else None
            if c is None or fx is None:
                continue
            v = float(c * fx)
            if first is None:
                first = v
            pts.append((d, v / first * 100))
        if len(pts) >= 2:
            lines.append((b.label, n, pts))
    years = (dates[-1] - start).days / 365.25
    rows = []
    for label, n, pts in lines:
        ret = pts[-1][1] / pts[0][1] - 1
        yrs = (pts[-1][0] - pts[0][0]).days / 365.25
        ann = ((1 + ret) ** (1 / yrs) - 1) * 100 if yrs >= 0.99 and ret > -1 else None
        rows.append({'label': label, 'n': n, 'ret': ret * 100, 'annual': ann, 'from': pts[0][0]})
    you = rows[0]
    for r in rows[1:]:
        key = 'annual' if (you['annual'] is not None and r['annual'] is not None) else 'ret'
        r['gap'] = you[key] - r[key]
        r['gap_is'] = 'a year' if key == 'annual' else 'over the period'
    return {'lines': lines, 'rows': rows, 'start': start, 'end': dates[-1], 'years': years,
            'missing': missing}
