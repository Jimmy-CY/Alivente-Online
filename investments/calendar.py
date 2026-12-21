"""RB07, 21 Dec 2026 - the dividend calendar.

COMING UP (the next 12 months), for every share held now:
  - ANNOUNCED: the next ex-dividend date the company has published (Yahoo's
    calendar), with the payment date when it is known. The amount is the
    company's last dividend unless Yahoo already has this one.
  - ESTIMATED: last year's dividends, one year on - same month, same amount
    per share - unless an announced one falls within six weeks of it.
  Amounts are gross (before tax), for the shares held today, in the share's
  currency and in the base currency at today's rate.

PAID? RECORD IT: dividends whose ex-date has passed in the last four months
on a share held the day before, with no dividend recorded for it since - one
tap opens the Dividend form filled in (amount per share x shares).
"""
import calendar as _cal
import datetime as dt
from decimal import Decimal

from django.utils import timezone

from . import engine
from .market import Rates
from .models import Dividend, Settings, Trade

NEAR = dt.timedelta(days=45)        # an estimate this close to an announced one is the same dividend
LOOKBACK = dt.timedelta(days=120)   # how far back "Paid? Record it" looks


def _plus_year(d):
    try:
        return d.replace(year=d.year + 1)
    except ValueError:                     # 29 February
        return d.replace(year=d.year + 1, day=28)


class Event:
    def __init__(self, p, ex, per_share, announced, pay=None, rate=None):
        self.inst = p.inst
        self.ex = ex
        self.pay = pay
        self.per_share = per_share
        self.announced = announced
        self.shares = p.qty
        self.gross = per_share * p.qty
        self.gross_base = (self.gross * rate) if rate else None

    @property
    def when(self):
        return self.pay or self.ex


def build(user, today=None):
    today = today or timezone.localdate()
    base = Settings.for_user(user).base_currency
    rates = Rates(base)
    held = [p for p in engine.positions(user).values() if p.open]
    end = today + dt.timedelta(days=365)
    coming, to_record = [], []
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
            # paid lately and not recorded?
            pay = inst.next_pay_date if inst.next_ex_date == ex else None
            paid = (pay <= today) if pay else (ex <= today - dt.timedelta(days=7))
            if today - LOOKBACK <= ex < today and paid:
                before = engine.positions(user, until=ex - dt.timedelta(days=1)).get(inst.id)
                if before and before.qty > 0 and not Trade.objects.filter(
                        owner=user, instrument=inst, kind=Trade.DIVIDEND,
                        date__gte=ex - dt.timedelta(days=7), date__lte=ex + dt.timedelta(days=90)).exists():
                    ev = Event(before, ex, amt, True, pay, rate)
                    to_record.append(ev)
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
    to_record.sort(key=lambda e: e.ex)
    return {'base': base, 'months': months, 'total': total, 'to_record': to_record,
            'next': coming[0] if coming else None, 'count': len(coming),
            'held': [p.inst for p in held]}


def record_url(e, phone=False):
    """The Dividend form, filled in (the computer's, or the phone's)."""
    from urllib.parse import urlencode
    from django.urls import reverse
    when = min(e.pay or e.ex, timezone.localdate())
    return reverse('hub:investment_add' if phone else 'investments:trade_add') + '?' + urlencode({
        'symbol': e.inst.symbol, 'kind': 'dividend', 'date': when.isoformat(),
        'amount': format(e.gross.quantize(Decimal('0.01')), 'f'),
        'note': 'Dividend %s x %s shares' % (format(e.per_share.normalize(), 'f'), format(e.shares.normalize(), 'f'))})
