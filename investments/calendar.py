"""RB07, 21 Dec 2026 - the dividend calendar.

COMING UP (the next 12 months), for every share held now:
  - ANNOUNCED: the next ex-dividend date the company has published (Yahoo's
    calendar), with the payment date when it is known. The amount is the
    company's last dividend unless Yahoo already has this one.
  - ESTIMATED: last year's dividends, one year on - same month, same amount
    per share - unless an announced one falls within six weeks of it.
  Amounts are gross (before tax), for the shares held today, in the share's
  currency and in the base currency at today's rate.

THE LAST 12 MONTHS (RB07.2 - in place of "Paid? Record it"): every
dividend that went ex in the last year on a share held the day before, for
the shares held then, gross. PAID when its payment date is known and has
passed (or a dividend is recorded for it); ASSUMED PAID otherwise - Yahoo
does not publish past payment dates.
"""
import calendar as _cal
import datetime as dt
from decimal import Decimal

from django.utils import timezone

from . import engine
from .market import Rates
from .models import Dividend, Settings, Trade

NEAR = dt.timedelta(days=45)        # an estimate this close to an announced one is the same dividend


def _plus_year(d):
    try:
        return d.replace(year=d.year + 1)
    except ValueError:                     # 29 February
        return d.replace(year=d.year + 1, day=28)


class Event:
    def __init__(self, p, ex, per_share, announced, pay=None, rate=None, paid=None):
        self.inst = p.inst
        self.ex = ex
        self.pay = pay
        self.per_share = per_share
        self.announced = announced
        self.shares = p.qty
        self.gross = per_share * p.qty
        self.gross_base = (self.gross * rate) if rate else None
        self.paid = paid                    # past ones: True paid, False assumed paid

    @property
    def when(self):
        return self.pay or self.ex


def received(user, start, end, today=None):
    """RB07.2 - the dividends received from `start` to `end` (by ex-date),
    newest first: every dividend Yahoo lists for a share held the day before
    its ex-date, for the shares held then, gross, in the base currency at
    that day's rate. Paid when its payment date is known and has passed (or
    a dividend is recorded for it); otherwise assumed paid."""
    today = today or timezone.localdate()
    rates = Rates(Settings.for_user(user).base_currency)
    ids = set(Trade.objects.filter(owner=user).values_list('instrument_id', flat=True))
    out, held_on = [], {}
    for inst_id, ex, amt in (Dividend.objects.filter(instrument_id__in=ids, ex_date__gte=start, ex_date__lte=end)
                             .order_by('ex_date').values_list('instrument_id', 'ex_date', 'amount')):
        day = ex - dt.timedelta(days=1)
        if day not in held_on:
            held_on[day] = engine.positions(user, until=day)
        before = held_on[day].get(inst_id)
        if not (before and before.qty > 0):
            continue
        inst = before.inst
        pay = inst.next_pay_date if inst.next_ex_date == ex else None
        paid = bool(pay and pay <= today) or Trade.objects.filter(
            owner=user, instrument=inst, kind=Trade.DIVIDEND,
            date__gte=ex - dt.timedelta(days=7), date__lte=ex + dt.timedelta(days=90)).exists()
        out.append(Event(before, ex, amt, True, pay, rates.rate(inst.currency, ex) if inst.currency else None,
                         paid=paid))
    out.sort(key=lambda e: e.ex, reverse=True)
    return out


def build(user, today=None):
    today = today or timezone.localdate()
    base = Settings.for_user(user).base_currency
    rates = Rates(base)
    held = [p for p in engine.positions(user).values() if p.open]
    end = today + dt.timedelta(days=365)
    coming = []
    for p in held:
        inst = p.inst
        rate = rates.rate(inst.currency) if inst.currency else None
        hist = list(Dividend.objects.filter(instrument=inst, ex_date__gte=today - dt.timedelta(days=400))
                    .order_by('ex_date').values_list('ex_date', 'amount'))
        last_amount = hist[-1][1] if hist else None
        announced = []
        if inst.next_ex_date and today <= inst.next_ex_date <= end and last_amount:
            amt = dict(hist).get(inst.next_ex_date, last_amount)
            announced.append(Event(p, inst.next_ex_date, amt, True, inst.next_pay_date, rate))
        coming += announced
        for ex, amt in hist:
            if ex >= today:                 # Yahoo already lists it: a fixed date
                if not any(abs(a.ex - ex) < NEAR for a in announced):
                    coming.append(Event(p, ex, amt, True, None, rate))
                continue
            nxt = _plus_year(ex)
            if today <= nxt <= end and not any(abs(a.ex - nxt) < NEAR for a in announced):
                coming.append(Event(p, nxt, amt, False, None, rate))
    past = received(user, today - dt.timedelta(days=365), today - dt.timedelta(days=1), today=today)
    coming.sort(key=lambda e: (e.ex, e.inst.name))
    months = []
    for e in coming:
        key = (e.ex.year, e.ex.month)
        if not months or months[-1]['key'] != key:
            months.append({'key': key, 'label': '%s %d' % (_cal.month_name[e.ex.month], e.ex.year),
                           'events': [], 'total': Decimal('0')})
        months[-1]['events'].append(e)
        months[-1]['total'] += e.gross_base or Decimal('0')
    total = sum((m['total'] for m in months), Decimal('0'))
    z = Decimal('0')
    # RB07.2 - the last 12 months by month, for the phone's bar chart (oldest first)
    keys = []
    y, m = today.year, today.month
    for _ in range(12):
        keys.insert(0, (y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    by = {k: z for k in keys}
    for e in past:
        if (e.ex.year, e.ex.month) in by:
            by[(e.ex.year, e.ex.month)] += e.gross_base or z
    past_months = [(dt.date(k[0], k[1], 1).strftime('%B'), by[k]) for k in keys]
    # RB07.2 - the forecast against the last 12 months, per share
    per = {}
    for e in past + coming:
        r = per.setdefault(e.inst.id, {'inst': e.inst, 'past': z, 'next': z, 'n_past': 0, 'n_next': 0})
        if e.ex < today:
            r['past'] += e.gross_base or z
            r['n_past'] += 1
        else:
            r['next'] += e.gross_base or z
            r['n_next'] += 1
    compare = sorted(per.values(), key=lambda r: (-r['next'], r['inst'].name))
    past_total = sum((e.gross_base or z for e in past), z)
    # RB07.3 - the yield: the next 12 months' dividends over what the holding is worth today
    pf = engine.Portfolio(user)
    worth = {h.inst.id: h.value for h in pf.holdings if h.value}
    cost = {h.inst.id: h.cost_base for h in pf.holdings if h.cost_base}
    # RB09 - received since bought (every dividend while held, gross) and
    # what every purchase of it cost: for "paid back" and the years' bars.
    from investments.performance import tracking_start
    first = tracking_start(user) or today              # RB09: from the start of tracking
    since = received(user, first + dt.timedelta(days=1), today - dt.timedelta(days=1), today=today)
    got = {}
    for e in since:
        got[e.inst.id] = got.get(e.inst.id, z) + (e.gross_base or z)
    spent = dict(cost)                     # paid back: on what the shares you hold cost
    for r in compare:
        iid = r['inst'].id
        w = worth.get(iid)
        r['value'] = w
        r['yield'] = (r['next'] / w * 100) if w else None
        c = cost.get(iid)
        r['on_cost'] = (r['next'] / c * 100) if c else None          # on what you paid for what you hold
        r['received'] = got.get(iid, z)
        r['paid_back'] = (r['received'] / spent[iid] * 100) if spent.get(iid) else None
    years = {}
    for e in since:
        years.setdefault(e.ex.year, []).append(e)
    received_years, received_tips = [], []
    from investments.templatetags.invest import money as _m
    for yr in range(first.year, today.year + 1):
        evs = years.get(yr, [])
        tot = sum((e.gross_base or z for e in evs), z)
        received_years.append((str(yr), tot))
        by = {}
        for e in evs:
            by[e.inst.name] = by.get(e.inst.name, z) + (e.gross_base or z)
        lines = ['%d \u00b7 %s' % (yr, _m(tot, base))]
        lines += ['%s %s' % (n, _m(v, base)) for n, v in sorted(by.items(), key=lambda kv: -kv[1])]
        if not by:
            lines.append('No dividends')
        received_tips.append('\n'.join(lines))
    for r in compare:
        r['change'] = r['next'] - r['past']
        r['pct'] = (r['change'] / r['past'] * 100) if r['past'] else None
    next_months, next_tips = [], []
    from investments.templatetags.invest import money
    y, m = today.year, today.month
    for _ in range(12):
        evs = [e for e in coming if (e.ex.year, e.ex.month) == (y, m)]
        tot = sum((e.gross_base or z for e in evs), z)
        label = dt.date(y, m, 1).strftime('%B')
        next_months.append((label, tot))
        # RB07.3 - what the bar is made of, for the hover / tap
        by = {}
        for e in evs:
            by[e.inst.name] = by.get(e.inst.name, z) + (e.gross_base or z)
        lines = ['%s %d \u00b7 %s' % (label, y, money(tot, base))]
        lines += ['%s %s' % (n, money(v, base)) for n, v in sorted(by.items(), key=lambda kv: -kv[1])]
        if not by:
            lines.append('No dividends expected')
        next_tips.append('\n'.join(lines))
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    return {'base': base, 'months': months, 'total': total, 'compare': compare, 'next_months': next_months, 'next_tips': next_tips,
            'change': total - past_total, 'value': pf.value,
            'yield': (total / pf.value * 100) if pf.value else None,
            'on_cost': (total / pf.invested * 100) if pf.invested else None,
            'received_total': sum((e.gross_base or z for e in since), z), 'received_from': first,
            'received_years': received_years, 'received_tips': received_tips, 'change_pct': ((total - past_total) / past_total * 100) if past_total else None,
            'announced': sum((e.gross_base or z for e in coming if e.announced), z),
            'estimated': sum((e.gross_base or z for e in coming if not e.announced), z),
            'past': past, 'past_months': past_months, 'past_total': past_total,
            'next': coming[0] if coming else None, 'count': len(coming),
            'held': [p.inst for p in held]}
