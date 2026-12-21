"""RB06 - money, percentages and quantities as the Share Tracker shows them."""
from decimal import Decimal, ROUND_HALF_UP

from django import template
from django.utils.html import format_html

register = template.Library()
SYM = {'EUR': '\u20ac', 'USD': '$', 'GBP': '\u00a3', 'JPY': '\u00a5'}
MINUS = '\u2212'


def _sym(c):
    return SYM.get(c, (c + ' ') if c else '')


def _fmt(v, places):
    q = Decimal(1).scaleb(-places)
    v = Decimal(v).quantize(q, rounding=ROUND_HALF_UP)
    return '{:,.{p}f}'.format(abs(v), p=places), v


@register.filter
def money(v, ccy='EUR'):
    """\u20ac9,412 - whole units."""
    if v is None or v == '':
        return '\u2013'
    s, q = _fmt(v, 0)
    return ('%s%s%s' % (MINUS if q < 0 else '', _sym(ccy), s))


@register.filter
def money2(v, ccy='EUR'):
    """\u20ac9,412.50."""
    if v is None or v == '':
        return '\u2013'
    s, q = _fmt(v, 2)
    return ('%s%s%s' % (MINUS if q < 0 else '', _sym(ccy), s))


@register.filter
def price(v, ccy=''):
    """A share price: two places, four below 1."""
    if v is None:
        return '\u2013'
    v = Decimal(v)
    s, _q = _fmt(v, 4 if abs(v) < 1 else 2)
    return '%s%s' % (_sym(ccy), s)


@register.filter
def signed(v, ccy='EUR'):
    """+\u20ac2,318 / \u2212\u20ac410."""
    if v is None:
        return '\u2013'
    s, q = _fmt(v, 0)
    return '%s%s%s' % ('+' if q > 0 else (MINUS if q < 0 else ''), _sym(ccy), s)


@register.filter
def pct(v):
    """+32.7% / \u22125.9%."""
    if v is None:
        return '\u2013'
    s, q = _fmt(v, 1)
    return '%s%s%%' % ('+' if q > 0 else (MINUS if q < 0 else ''), s)


@register.filter
def tone(v):
    """good / bad / '' - the class for a gain, a loss or nothing."""
    if v is None:
        return ''
    return 'good' if v > 0 else ('bad' if v < 0 else '')


@register.filter
def qty(v):
    if v is None:
        return ''
    v = Decimal(v).normalize()
    s = format(v, 'f')
    if '.' in s:
        whole, frac = s.split('.')
        return '{:,}'.format(int(whole)) + '.' + frac
    return '{:,}'.format(int(s))


@register.filter
def rate(v):
    if v is None:
        return ''
    return format(Decimal(v).quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP), 'f')


@register.filter
def trade_base(t):
    """What a trade came to in the base currency: a buy's cost, a sale's
    proceeds, a dividend's net."""
    fx = t.fx_rate or Decimal('1')
    if t.kind == 'buy':
        return (t.quantity * t.price + t.fees) * fx
    if t.kind == 'sell':
        return (t.quantity * t.price - t.fees) * fx
    if t.kind == 'dividend':
        return (t.amount - t.tax) * fx
    return None


@register.filter
def add_money(a, b):
    """a + b for two amounts (None counts as 0)."""
    return (a or Decimal('0')) + (b or Decimal('0'))


@register.filter
def record_url(e):
    """RB07 - the Dividend form filled in for a calendar event."""
    from investments.calendar import record_url as _r
    return _r(e)


@register.filter
def div12(v):
    return (v or Decimal('0')) / 12


@register.filter
def record_url_phone(e):
    from investments.calendar import record_url as _r
    return _r(e, phone=True)
