"""RB06, 21 Dec 2026 - Investments (the Share Tracker) in the Alivente app.

/app/investments/              the portfolio - value, today, each holding's total and today
/app/investments/<id>/         one holding - chart with buys and sells, figures, trades
/app/investments/add/          add a trade: search, then the details (Edit investments)
/app/investments/value/        value over time against what was put in, and the S&P 500
/app/investments/dividends/    dividends this year, by month

The same arithmetic as the computer (investments/engine.py). Only with
can_access_investments; the pages are never kept on the phone (the service
worker's NEVER list).
"""
import datetime as dt

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from investments import charts, engine, market
from investments import views as IV
from investments.models import Account, Instrument, Settings, Trade

ACCENT, SOFT = '#24584A', '#E5F0EC'
VIEW = 'auth.can_access_investments'
EDIT = 'auth.can_edit_investments'


def _ctx(**kw):
    kw.update({'accent': ACCENT, 'accent_soft': SOFT})
    return kw


@login_required
@permission_required(VIEW, raise_exception=True)
def home(request):
    pf = engine.Portfolio(request.user)
    rows, sorts = IV.sort_holdings(request, pf.holdings)
    return render(request, 'hub/investments/home.html', _ctx(
        pf=pf, rows=rows, sorts=sorts, failed=int(request.GET['failed']) if request.GET.get('failed', '').isdigit() else 0, tab='portfolio', today=timezone.localdate(),
        later=IV.later(request, [p.inst for p in pf.holdings])))


@login_required
@permission_required(VIEW, raise_exception=True)
def holding(request, pk):
    inst = get_object_or_404(Instrument, pk=pk)
    pos = engine.positions(request.user).get(inst.id)
    if pos is None:
        return redirect('hub:investments')
    code = request.GET.get('r', '1Y')
    start, end = IV._range(code, pos.trades[0].date)
    base = Settings.for_user(request.user).base_currency
    pos.value_at(market.Rates(base))
    bars = list(inst.bars.filter(date__gte=start, date__lte=end).values_list('date', 'close'))
    marks = [(t.date, t.kind) for t in pos.trades if t.kind in (Trade.BUY, Trade.SELL)]
    accounts = sorted({t.account.name for t in pos.trades})
    return render(request, 'hub/investments/holding.html', _ctx(
        inst=inst, p=pos, base=base, r=code, ranges=[x for x, _ in IV.RANGES],
        chart=charts.line(bars, marks=marks, width=360, height=180, label='%s price' % inst.name, unit=inst.currency),
        trades=list(reversed(pos.trades)), accounts=accounts, tab='portfolio',
        later=IV.later(request, [inst], since=start)))


@login_required
@permission_required(EDIT, raise_exception=True)
def add(request):
    sym = (request.GET.get('symbol') or request.POST.get('symbol') or '').strip()
    if not Account.objects.filter(owner=request.user, active=True).exists():
        if request.method == 'POST' and request.POST.get('account_name'):
            Account.objects.create(owner=request.user, name=request.POST['account_name'].strip()[:80])
            return redirect(request.get_full_path())
        return render(request, 'hub/investments/first_account.html', _ctx(tab='add'))
    if not sym:
        held = [p.inst for p in engine.Portfolio(request.user).holdings]
        return render(request, 'hub/investments/find.html', _ctx(held=held, tab='add'))
    try:
        inst = market.add_instrument(sym, {k: request.GET.get(k, '') for k in ('name', 'kind', 'sector', 'country')})
    except Exception:
        messages.error(request, 'Could not read %s just now. Try again in a minute.' % sym)
        return redirect('hub:investment_add')
    trade = Trade(owner=request.user, kind=request.GET.get('kind') or Trade.BUY,
                  date=timezone.localdate(), currency=inst.currency or 'EUR')
    errors = {}
    if request.method == 'POST':
        errors = IV._trade_from_post(request, trade, inst)
        if not errors:
            trade.save()
            messages.success(request, '%s saved: %s.' % (trade.get_kind_display(), inst.name))
            return redirect('hub:investment', pk=inst.pk)
    ctx = IV._form_ctx(request, inst, trade, errors)
    if request.method != 'POST':
        IV._prefill(request, trade, ctx)          # RB07 - "Record it" from the calendar
    ctx['tab'] = 'add'
    return render(request, 'hub/investments/add.html', _ctx(**ctx))


@login_required
@permission_required(VIEW, raise_exception=True)
def value(request):
    user = request.user
    trades = engine.trades_for(user)
    base = Settings.for_user(user).base_currency
    code = request.GET.get('r', '1Y')
    chart, ret, sp, later_url = '', None, None, ''
    if trades:
        start, end = IV._range(code, trades[0].date)
        start = max(start, trades[0].date)
        idx = market.index('^GSPC', 'S&P 500')
        later_url = IV.later(request, [p.inst for p in engine.positions(user, until=end).values()],
                             since=start - dt.timedelta(days=7), extra=[idx])
        try:
            s = engine.series(user, start, end, points=60)
            chart = charts.line([(d, v) for d, v, _ in s], second=[(d, i) for d, _, i in s],
                                width=360, height=200, label='Value against what you put in', unit=base)
            ret = engine.period_return(user, start, end)
            sp = engine.index_return(idx, base, start, end)
        except Exception:
            IV.log.exception('investments: the phone value chart failed')
    pf = engine.Portfolio(user)
    return render(request, 'hub/investments/value.html', _ctx(
        chart=chart, ret=ret, sp=sp, pf=pf, r=code, ranges=['3M', '6M', '1Y', '5Y', 'All'], tab='value',
        later=later_url))


@login_required
@permission_required(VIEW, raise_exception=True)
def dividends(request):
    year = timezone.localdate().year
    y = request.GET.get('year', '')
    if y.isdigit() and 1990 < int(y) <= year:
        year = int(y)
    base = Settings.for_user(request.user).base_currency
    rep = engine.period_report(request.user, dt.date(year, 1, 1), dt.date(year, 12, 31))
    months = engine.dividends_by_month(request.user, year)
    labels = [dt.date(2000, m, 1).strftime('%B') for m in range(1, 13)]
    from investments import calendar as C
    cal = C.build(request.user)
    return render(request, 'hub/investments/dividends.html', _ctx(
        year=year, base=base, rep=rep, chart=charts.bars(months, labels),
        rows=list(reversed(rep['dividends'])), tab='dividends', cal=cal,
        later=IV.later(request, cal['held'], dividends=True)))
