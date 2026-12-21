"""RB06, 21 Dec 2026 - Investments: the Share Tracker.

Everything is the login's own: every query is filtered by the owner, the
superuser included (the shares are Demetri's personal ones).

Prices come from Yahoo Finance (investments/market.py) and exchange rates
from the European Central Bank; neither is needed to keep the books - the
trades, costs and the rate each trade was converted at are stored here, so
a day without prices only means today's values show the last known price.
"""
from decimal import Decimal

from django.conf import settings
from django.db import models

CURRENCIES = ['EUR', 'USD', 'GBP', 'CHF', 'SEK', 'NOK', 'DKK', 'PLN', 'CZK', 'HUF',
              'JPY', 'CAD', 'AUD', 'HKD', 'SGD', 'ZAR']


class Settings(models.Model):
    """The base currency every value is shown in."""
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                 related_name='invest_settings')
    base_currency = models.CharField(max_length=3, default='EUR')

    @classmethod
    def for_user(cls, user):
        return cls.objects.get_or_create(owner=user)[0]


class Account(models.Model):
    """The broker or bank that holds the shares."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              related_name='invest_accounts')
    name = models.CharField(max_length=80)
    note = models.CharField(max_length=200, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']
        unique_together = [('owner', 'name')]

    def __str__(self):
        return self.name


class Instrument(models.Model):
    """A listing: one symbol on one exchange in one currency. Shared by
    every user (it is public market data); holdings are per user."""
    KINDS = [('share', 'Share'), ('etf', 'ETF'), ('fund', 'Fund'), ('index', 'Index'), ('other', 'Other')]
    symbol = models.CharField(max_length=32, unique=True)          # Yahoo's: SHEL.L, AAPL, VWCE.DE
    name = models.CharField(max_length=160)
    exchange = models.CharField(max_length=60, blank=True)
    currency = models.CharField(max_length=3, blank=True)          # GBP, not Yahoo's GBp
    kind = models.CharField(max_length=8, choices=KINDS, default='share')
    sector = models.CharField(max_length=60, blank=True)
    country = models.CharField(max_length=60, blank=True)
    last_price = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    prev_close = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    price_at = models.DateTimeField(null=True, blank=True)          # the market's time of the price
    checked_at = models.DateTimeField(null=True, blank=True)        # when we last asked
    market_open = models.BooleanField(default=False)
    history_from = models.DateField(null=True, blank=True)          # daily closes held from
    # RB07 - the dividend calendar: when the dividends were last asked for,
    # and the next one the company has announced (Yahoo's calendar).
    div_checked_at = models.DateTimeField(null=True, blank=True)
    next_ex_date = models.DateField(null=True, blank=True)
    next_pay_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return '%s (%s)' % (self.name, self.symbol)

    @property
    def ticker(self):
        """AAPL, SHEL - the symbol without Yahoo's exchange suffix."""
        return self.symbol.split('.')[0] if not self.symbol.startswith('^') else self.symbol


class PriceBar(models.Model):
    """One daily close, in the instrument's currency (pence already pounds)."""
    instrument = models.ForeignKey(Instrument, on_delete=models.CASCADE, related_name='bars')
    date = models.DateField()
    close = models.DecimalField(max_digits=20, decimal_places=6)

    class Meta:
        unique_together = [('instrument', 'date')]
        ordering = ['date']


class Dividend(models.Model):
    """RB07 - a dividend the company paid (or has fixed): per share, in the
    instrument's currency (pence already pounds), by its ex-dividend date.
    Public market data, shared like the prices; what you received is a
    Trade of kind dividend."""
    instrument = models.ForeignKey(Instrument, on_delete=models.CASCADE, related_name='dividends')
    ex_date = models.DateField()
    amount = models.DecimalField(max_digits=16, decimal_places=6)

    class Meta:
        unique_together = [('instrument', 'ex_date')]
        ordering = ['ex_date']


class FxRate(models.Model):
    """The ECB reference rate: units of `currency` for one euro."""
    currency = models.CharField(max_length=3)
    date = models.DateField()
    per_eur = models.DecimalField(max_digits=20, decimal_places=8)

    class Meta:
        unique_together = [('currency', 'date')]
        ordering = ['date']


class Trade(models.Model):
    BUY, SELL, DIVIDEND, SPLIT = 'buy', 'sell', 'dividend', 'split'
    KINDS = [(BUY, 'Buy'), (SELL, 'Sell'), (DIVIDEND, 'Dividend'), (SPLIT, 'Split')]
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              related_name='invest_trades')
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name='trades')
    instrument = models.ForeignKey(Instrument, on_delete=models.PROTECT, related_name='trades')
    kind = models.CharField(max_length=8, choices=KINDS)
    date = models.DateField()
    # buy / sell: shares and the price of one, in the instrument's currency
    quantity = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal('0'))
    price = models.DecimalField(max_digits=20, decimal_places=6, default=Decimal('0'))
    fees = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal('0'))
    # dividend: the gross amount paid and the tax withheld, in `currency`
    amount = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal('0'))
    tax = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal('0'))
    # split: `ratio_to` new shares for every `ratio_from` held (4-for-1: 4 / 1)
    ratio_from = models.PositiveIntegerField(default=1)
    ratio_to = models.PositiveIntegerField(default=1)
    # the currency the money moved in (the instrument's, unless a dividend
    # was paid in another) and the rate it was turned into the base at:
    # units of base currency for one unit of `currency`, on `date`.
    currency = models.CharField(max_length=3)
    fx_rate = models.DecimalField(max_digits=20, decimal_places=8, default=Decimal('1'))
    note = models.CharField(max_length=200, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['date', 'id']

    def __str__(self):
        return '%s %s %s' % (self.get_kind_display(), self.instrument.symbol, self.date)

    @property
    def gross(self):
        """Buy/sell: quantity x price, in `currency`."""
        return self.quantity * self.price
