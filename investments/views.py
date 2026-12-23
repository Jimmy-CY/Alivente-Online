"""RB06, 21 Dec 2026 - the Share Tracker on the computer.

/investments/                       the portfolio (prices refreshed on open)
/investments/holding/<id>/          one holding: chart, figures, trades
/investments/trade/add/             find the share, then the trade
/investments/trade/<id>/            change or delete a trade
/investments/search/?q=             the live search (JSON) - the phone uses it too
/investments/rate/?c=GBP&d=...      the ECB rate into the base currency (JSON)
/investments/instrument/<id>/       a listing's name, sector and country
/investments/accounts/              brokers and banks
/investments/settings/              the base currency
/investments/reports/               the allocation: by holding, sector, country, currency (RB07.2)

View with can_access_investments, change with can_edit_investments. Every
row is the login's own.
"""
import datetime as dt
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import charts, engine, market
from .models import CURRENCIES, Account, Instrument, Settings, Trade

import logging
log = logging.getLogger(__name__)

VIEW = 'auth.can_access_investments'
EDIT = 'auth.can_edit_investments'
RANGES = [('1M', 30), ('3M', 91), ('6M', 182), ('1Y', 365), ('5Y', 1826), ('All', None)]


def _can_edit(user):
    return user.has_perm(EDIT)


def _num(s, field, errors, required=True, positive=True):
    s = (s or '').strip().replace(',', '')
    if not s:
        if required:
            errors[field] = 'Required.'
        return Decimal('0')
    try:
        v = Decimal(s)
    except InvalidOperation:
        errors[field] = 'Not a number.'
        return Decimal('0')
    if positive and v < 0:
        errors[field] = 'Must not be negative.'
    return v


def _range(code, first):
    today = timezone.localdate()
    days = dict(RANGES).get(code, 365)
    start = (today - dt.timedelta(days=days)) if days else (first or today - dt.timedelta(days=365))
    return start, today


def refresh_for(user, force=False, since=None, only=None, extra=()):
    """Prices for what is held, and today's ECB rates. Returns the number of
    prices that could not be fetched. RB06.1: never raises - a page always
    opens with the prices it has."""
    try:
        return _refresh_for(user, force, since, only, extra)
    except Exception:
        log.exception('investments: refreshing prices failed')
        return 1


def _refresh_for(user, force=False, since=None, only=None, extra=()):
    """Prices and exchange rates at the same time, not one after the other
    (RB06.1): the page waits for the slower of the two, about PAGE_SECONDS
    at most. The threads only fetch; everything is saved here."""
    from concurrent.futures import ThreadPoolExecutor
    p = engine.positions(user)
    insts = list(only) if only else [x.inst for x in p.values() if x.open]
    insts += [i for i in extra if i not in insts]
    base = Settings.for_user(user).base_currency
    ccys = {i.currency for i in insts} | {base}
    plan = market.fx_plan(ccys, (since or timezone.localdate()) - dt.timedelta(days=10), force)
    ex, f = None, None
    if plan:
        ex = ThreadPoolExecutor(max_workers=1)
        f = ex.submit(market.fx_fetch, plan)
    failed = market.refresh(insts, force=force, since=since)
    if f is not None:
        try:     # RB07.2: it ran beside the prices - a few seconds more at most
            market.fx_save(plan, f.result(timeout=4))
        except Exception:
            log.warning('investments: exchange rates were too slow this time')
            market.fx_save(plan, {})
        ex.shutdown(wait=False, cancel_futures=True)
    return failed


def later(request, insts, since=None, extra=None, dividends=False):
    """RB06.2 - pages no longer wait for Yahoo. They answer at once from the
    stored prices; when those are old (or the history is short, or Refresh
    was pressed), the page fetches in the background through refresh_json
    and reloads itself once. Returns the address to fetch, or ''."""
    from urllib.parse import urlencode
    if request.GET.get('fresh') == '1':
        return ''                                  # just reloaded: never loop
    force = request.GET.get('refresh') == '1'
    allins = list(insts) + list(extra or [])
    need_div = dividends and (force or market.needs_dividends(insts))
    if not force and not need_div and not market.needs_refresh(allins, since):
        base = Settings.for_user(request.user).base_currency
        plan = market.fx_plan({i.currency for i in allins} | {base},
                              (since or timezone.localdate()) - dt.timedelta(days=10))
        if not plan:
            return ''
    q = {'only': ','.join(str(i.pk) for i in insts)}
    if extra:
        q['extra'] = ','.join(str(i.pk) for i in extra)
    if since:
        q['since'] = since.isoformat()
    if force:
        q['force'] = '1'
    if dividends:
        q['div'] = '1'
    # RB07.7 - from the phone app through its own address: the app's 30-day
    # login covers /app/, the main site's one hour does not reach it (the
    # phone got the sign-in page back and said "could not be updated").
    name = 'hub:investment_refresh' if request.path.startswith('/app/') else 'investments:refresh'
    return reverse(name) + '?' + urlencode(q)


@login_required
@permission_required(VIEW, raise_exception=True)
def refresh_json(request):
    """The background fetch behind later(): prices, history and rates."""
    def ids(k):
        return [int(x) for x in (request.GET.get(k) or '').split(',') if x.isdigit()][:60]
    only = list(Instrument.objects.filter(pk__in=ids('only')))
    extra = list(Instrument.objects.filter(pk__in=ids('extra')))
    try:
        since = dt.date.fromisoformat(request.GET.get('since', ''))
    except ValueError:
        since = None
    # RB07.2 - one time budget for the whole fetch: the web server stops any
    # request after 30 seconds, and then the page only said "could not be
    # updated". Prices and rates first; dividends with what time is left, or
    # on the next open.
    import time
    t0 = time.monotonic()
    log.info('investments: background fetch start, %d shares', len(only) + len(extra))
    try:        # RB07.5: always an answer the page can read
        failed = refresh_for(request.user, force=request.GET.get('force') == '1', since=since,
                             only=only or None, extra=extra)
        left = BUDGET_SECONDS - (time.monotonic() - t0)
        if request.GET.get('div') == '1' and left >= 3:
            market.refresh_dividends(only, force=request.GET.get('force') == '1', seconds=min(left, market.PAGE_SECONDS))
    except Exception as e:
        log.exception('investments: background fetch broke')
        return JsonResponse({'failed': len(only) + len(extra), 'error': type(e).__name__})
    log.info('investments: background fetch %.1fs, %s failed', time.monotonic() - t0, failed)
    return JsonResponse({'failed': failed})


BUDGET_SECONDS = 18     # well inside the web server's 30


# ---- sorting the holdings (RB07) ------------------------------------------------------
SORTS = {                       # key: (label, value of a holding, largest first?)
    'name': ('A\u2013Z', lambda p: (p.inst.ticker or p.inst.symbol).upper(), False),   # RB07.2: by ticker
    'value': ('Value', lambda p: p.value, True),
    'gain': ('Total gain', lambda p: p.unrealised, True),
    'gain_pct': ('Total gain %', lambda p: p.pct, True),
    'today': ('Today', lambda p: p.today, True),
    'today_pct': ('Today %', lambda p: p.today_pct, True),
}


def sort_holdings(request, holdings):
    """A\u2013Z to begin with; ?sort=value (and the other keys) sorts by that,
    largest first; the same again (?sort=value&dir=asc) reverses it. The
    choice is remembered for the next visit. A holding without the figure
    (no price yet) always goes last."""
    key = request.GET.get('sort') or request.session.get('inv_sort') or 'name'
    if key not in SORTS:
        key = 'name'
    _label, f, big_first = SORTS[key]
    d = request.GET.get('dir') if 'sort' in request.GET else request.session.get('inv_sort_dir')
    desc = big_first if d not in ('asc', 'desc') else d == 'desc'
    request.session['inv_sort'], request.session['inv_sort_dir'] = key, ('desc' if desc else 'asc')
    have = [p for p in holdings if f(p) is not None]
    none = [p for p in holdings if f(p) is None]
    have.sort(key=f, reverse=desc)
    links = {}
    for k, (label, _f, bf) in SORTS.items():
        nxt = ('asc' if desc else 'desc') if k == key else ('desc' if bf else 'asc')
        links[k] = {'q': 'sort=%s&dir=%s' % (k, nxt), 'label': label, 'on': k == key,
                    'arrow': ('\u25bc' if desc else '\u25b2') if k == key else ''}
    return have + none, links


# ---- the portfolio ----------------------------------------------------------
@login_required
@permission_required(VIEW, raise_exception=True)
def portfolio(request):
    failed = int(request.GET.get('failed', '0')) if request.GET.get('failed', '').isdigit() else 0
    accounts = Account.objects.filter(owner=request.user)
    account = None
    if request.GET.get('account', '').isdigit():
        account = accounts.filter(pk=request.GET['account']).first()
    pf = engine.Portfolio(request.user, account)
    # RB07.2: the value chart and the currency split are gone from here
    # (the phone's Value tab and Allocation have them) - and so is the year of
    # history they needed on every open.
    rows, sorts = sort_holdings(request, pf.holdings)
    return render(request, 'investments/portfolio.html', {
        'pf': pf, 'rows': rows, 'sorts': sorts,
        'accounts': accounts, 'account': account, 'failed': failed,
        'later': later(request, [p.inst for p in pf.holdings]),
        'can_edit': _can_edit(request.user),
        'now_ymd': timezone.localdate().strftime('%Y%m%d')})


@login_required
@permission_required(VIEW, raise_exception=True)
def holding(request, pk):
    inst = get_object_or_404(Instrument, pk=pk)
    pos = engine.positions(request.user).get(inst.id)
    if pos is None:
        messages.info(request, 'You have no trades in %s.' % inst.name)
        return redirect('investments:portfolio')
    code = request.GET.get('r', '1Y')
    start, end = _range(code, pos.trades[0].date)
    base = Settings.for_user(request.user).base_currency
    pos.value_at(market.Rates(base))
    bars = list(inst.bars.filter(date__gte=start, date__lte=end).values_list('date', 'close'))
    marks = [(t.date, t.kind) for t in pos.trades if t.kind in (Trade.BUY, Trade.SELL)]
    chart = charts.line(bars, marks=marks, width=700, height=280,
                        label='%s price' % inst.name, unit=inst.currency)
    return render(request, 'investments/holding.html', {
        'inst': inst, 'p': pos, 'base': base, 'chart': chart, 'ranges': ['1M', '6M', '1Y', '5Y', 'All'],
        'r': code, 'trades': list(reversed(pos.trades)), 'can_edit': _can_edit(request.user),
        'later': later(request, [inst], since=start)})


# ---- search and rates (JSON) ---------------------------------------------------
@login_required
@permission_required(VIEW, raise_exception=True)
def search(request):
    try:
        rows = market.search(request.GET.get('q', ''))
    except LookupError as e:
        return JsonResponse({'items': [], 'error': str(e)}, status=503)
    return JsonResponse({'items': rows})


@login_required
@permission_required(VIEW, raise_exception=True)
def rate(request):
    c = (request.GET.get('c') or '').upper()[:3]
    try:
        d = dt.date.fromisoformat(request.GET.get('d', ''))
    except ValueError:
        d = timezone.localdate()
    base = Settings.for_user(request.user).base_currency
    market.ensure_fx({c, base}, d - dt.timedelta(days=7))
    r = market.Rates(base).rate(c, d) if c else None
    return JsonResponse({'base': base, 'currency': c, 'rate': str(r.quantize(Decimal('0.000001'))) if r else None})


# ---- a trade ---------------------------------------------------------------------
def _trade_from_post(request, trade, inst):
    """Fill `trade` from the form; returns {field: message}."""
    P, errors = request.POST, {}
    t = trade
    t.kind = P.get('kind') if P.get('kind') in dict(Trade.KINDS) else Trade.BUY
    try:
        t.date = dt.date.fromisoformat(P.get('date', ''))
        if t.date > timezone.localdate():
            errors['date'] = 'The date is in the future.'
    except ValueError:
        errors['date'] = 'Pick the date.'
    acc = Account.objects.filter(owner=request.user, pk=P.get('account') or 0).first()
    if not acc:
        errors['account'] = 'Pick the account.'
    t.account = acc
    t.instrument = inst
    t.note = (P.get('note') or '')[:200]
    t.currency = inst.currency or 'EUR'
    t.quantity = t.price = t.fees = t.amount = t.tax = Decimal('0')
    t.ratio_from = t.ratio_to = 1
    if t.kind in (Trade.BUY, Trade.SELL):
        t.quantity = _num(P.get('quantity'), 'quantity', errors)
        t.price = _num(P.get('price'), 'price', errors)
        t.fees = _num(P.get('fees'), 'fees', errors, required=False)
        if not errors.get('quantity') and t.quantity <= 0:
            errors['quantity'] = 'More than nothing, please.'
    elif t.kind == Trade.DIVIDEND:
        t.amount = _num(P.get('amount'), 'amount', errors)
        t.tax = _num(P.get('tax'), 'tax', errors, required=False)
        c = (P.get('currency') or t.currency).upper()
        t.currency = c if c in CURRENCIES else t.currency
        if t.tax > t.amount:
            errors['tax'] = 'More tax than the dividend.'
    else:
        try:
            t.ratio_to, t.ratio_from = int(P.get('ratio_to') or 0), int(P.get('ratio_from') or 0)
            if t.ratio_to < 1 or t.ratio_from < 1:
                raise ValueError
        except ValueError:
            errors['ratio'] = 'Two whole numbers: e.g. 4 for 1.'
    # the rate: typed, or the ECB's for that day
    typed = (P.get('fx_rate') or '').strip()
    base = Settings.for_user(request.user).base_currency
    if t.currency == base:
        t.fx_rate = Decimal('1')
    elif typed:
        t.fx_rate = _num(typed, 'fx_rate', errors)
        if not errors.get('fx_rate') and t.fx_rate <= 0:
            errors['fx_rate'] = 'Must be more than 0.'
    elif not errors.get('date'):
        market.ensure_fx({t.currency, base}, t.date - dt.timedelta(days=7))
        r = market.Rates(base).rate(t.currency, t.date)
        if r is None:
            errors['fx_rate'] = ('The ECB rate for that day could not be fetched - type the rate '
                                 '(%s for 1 %s).' % (base, t.currency))
        else:
            t.fx_rate = r
    if t.kind == Trade.SELL and not errors and t.account:
        held = engine.positions(request.user, until=t.date).get(inst.id)
        have = held.qty if held else Decimal('0')
        if trade.pk and trade.kind == Trade.SELL and held:
            have += trade.quantity
        if t.quantity > have:
            errors['quantity'] = 'You held %s on that day.' % _q(have)
    return errors


def _q(x):
    s = format(x.normalize(), 'f') if isinstance(x, Decimal) else str(x)
    return s


def _form_ctx(request, inst, trade, errors=None):
    base = Settings.for_user(request.user).base_currency
    return {'inst': inst, 't': trade, 'errors': errors or {}, 'base': base,
            'accounts': Account.objects.filter(owner=request.user, active=True),
            'kinds': Trade.KINDS, 'currencies': CURRENCIES, 'today': timezone.localdate(),
            'P': request.POST if request.method == 'POST' else None}


@login_required
@permission_required(EDIT, raise_exception=True)
def trade_add(request):
    sym = (request.GET.get('symbol') or request.POST.get('symbol') or '').strip()
    inst = None
    if sym:
        try:
            inst = market.add_instrument(sym, {k: request.GET.get(k, '') for k in ('name', 'kind', 'sector', 'country')})
        except Exception:
            messages.error(request, 'Could not read %s from the price service just now. Try again in a minute.' % sym)
            return redirect('investments:trade_add')
    if not Account.objects.filter(owner=request.user, active=True).exists():
        messages.info(request, 'First add the broker or bank that holds your shares.')
        return redirect(reverse('investments:accounts') + '?next=add')
    if inst is None:
        held = [p.inst for p in engine.Portfolio(request.user).holdings]
        return render(request, 'investments/trade_find.html', {'held': held})
    trade = Trade(owner=request.user, kind=request.GET.get('kind') or Trade.BUY,
                  date=timezone.localdate(), currency=inst.currency or 'EUR')
    if request.method == 'POST':
        errors = _trade_from_post(request, trade, inst)
        if not errors:
            trade.save()
            messages.success(request, '%s saved: %s.' % (trade.get_kind_display(), inst.name))
            return redirect(request.POST.get('next') or reverse('investments:holding', args=[inst.pk]))
        return render(request, 'investments/trade_form.html', _form_ctx(request, inst, trade, errors))
    return render(request, 'investments/trade_form.html', _form_ctx(request, inst, trade))


@login_required
@permission_required(EDIT, raise_exception=True)
def trade_edit(request, pk):
    trade = get_object_or_404(Trade, pk=pk, owner=request.user)
    inst = trade.instrument
    if request.method == 'POST':
        if request.POST.get('delete') == '1':
            trade.delete()
            messages.success(request, 'Trade deleted.')
            return redirect('investments:holding', pk=inst.pk)
        errors = _trade_from_post(request, trade, inst)
        if not errors:
            trade.save()
            messages.success(request, 'Trade saved.')
            return redirect('investments:holding', pk=inst.pk)
        return render(request, 'investments/trade_form.html', _form_ctx(request, inst, trade, errors))
    return render(request, 'investments/trade_form.html', _form_ctx(request, inst, trade))


# ---- the listing, accounts, settings ------------------------------------------------
@login_required
@permission_required(EDIT, raise_exception=True)
def instrument(request, pk):
    inst = get_object_or_404(Instrument, pk=pk)
    if request.method == 'POST':
        inst.name = (request.POST.get('name') or inst.name).strip()[:160]
        inst.sector = (request.POST.get('sector') or '').strip()[:60]
        inst.country = (request.POST.get('country') or '').strip()[:60]
        inst.save(update_fields=['name', 'sector', 'country'])
        messages.success(request, 'Saved.')
        return redirect('investments:holding', pk=inst.pk)
    return render(request, 'investments/instrument.html', {'inst': inst})


@login_required
@permission_required(VIEW, raise_exception=True)
def accounts(request):
    mine = Account.objects.filter(owner=request.user)
    if request.method == 'POST':
        if not _can_edit(request.user):
            return HttpResponse(status=403)
        name = (request.POST.get('name') or '').strip()[:80]
        pk = request.POST.get('pk')
        if pk:
            a = get_object_or_404(Account, pk=pk, owner=request.user)
            if request.POST.get('toggle') == '1':
                a.active = not a.active
                a.save(update_fields=['active'])
            elif name and not mine.filter(name__iexact=name).exclude(pk=a.pk).exists():
                a.name = name
                a.note = (request.POST.get('note') or '')[:200]
                a.save(update_fields=['name', 'note'])
        elif name:
            if mine.filter(name__iexact=name).exists():
                messages.error(request, 'You already have %s.' % name)
            else:
                Account.objects.create(owner=request.user, name=name, note=(request.POST.get('note') or '')[:200])
                messages.success(request, '%s added.' % name)
                if request.GET.get('next') == 'add':
                    return redirect('investments:trade_add')
        return redirect(request.get_full_path())
    counts = {a.pk: a.trades.count() for a in mine}
    return render(request, 'investments/accounts.html', {
        'accounts': [(a, counts.get(a.pk, 0)) for a in mine], 'can_edit': _can_edit(request.user)})


@login_required
@permission_required(VIEW, raise_exception=True)
def settings_page(request):
    s = Settings.for_user(request.user)
    if request.method == 'POST':
        if not _can_edit(request.user):
            return HttpResponse(status=403)
        c = (request.POST.get('base_currency') or '').upper()
        if c in CURRENCIES and c != s.base_currency:
            trades = list(Trade.objects.filter(owner=request.user))
            ccys = {t.currency for t in trades} | {c}
            first = min((t.date for t in trades), default=timezone.localdate())
            ok = market.ensure_fx(ccys, first - dt.timedelta(days=7))
            rates = market.Rates(c)
            todo = [(t, rates.rate(t.currency, t.date)) for t in trades]
            if any(r is None for _t, r in todo) or not ok and trades:
                messages.error(request, 'The ECB rates could not be fetched just now, so nothing was changed. Try again in a minute.')
                return redirect('investments:settings')
            for t, r in todo:
                t.fx_rate = r
                t.save(update_fields=['fx_rate'])
            s.base_currency = c
            s.save(update_fields=['base_currency'])
            messages.success(request, 'Everything is now shown in %s. Every trade was converted again at the ECB rate of its own day.' % c)
        return redirect('investments:settings')
    return render(request, 'investments/settings.html', {'s': s, 'currencies': CURRENCIES,
                                                         'can_edit': _can_edit(request.user)})


# ---- the dividend calendar (RB07) ----------------------------------------------------
@login_required
@permission_required(VIEW, raise_exception=True)
def dividend_calendar(request):
    from . import calendar as C
    cal = C.build(request.user)
    return render(request, 'investments/dividends.html', {
        'cal': cal, 'can_edit': _can_edit(request.user),
        # RB07.3 - the phone's chart on the computer too, with the companies on hover
        'chart': charts.bars([v for _, v in cal['next_months']], [l for l, _ in cal['next_months']],
                             height=170, width=80, tips=cal['next_tips']),
        # RB09 - every year since the first purchase
        'received_chart': charts.bars([v for _, v in cal['received_years']], [l for l, _ in cal['received_years']],
                                      height=150, width=max(40, min(80, 960 // max(len(cal['received_years']), 1))),
                                      tips=cal['received_tips']),
        'later': later(request, cal['held'], dividends=True)})


# ---- import holdings ----------------------------------------------------------------
@login_required
@permission_required(EDIT, raise_exception=True)
def import_holdings(request):
    """Opening balances from a file: read and shown first, saved only on
    "Import these" (investments/importer.py)."""
    from . import importer
    text, rows, problems = '', [], []
    if request.method == 'POST':
        f = request.FILES.get('file')
        if f:
            raw = f.read()[:500000]
            for enc in ('utf-8-sig', 'cp1252'):
                try:
                    text = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
        else:
            text = request.POST.get('text', '')[:500000]
        rows, problems = importer.read(text, request.user)
        if request.POST.get('confirm') == '1' and rows and not problems:
            made, notes = importer.save(rows, request.user)
            for n in notes:
                messages.warning(request, n)
            messages.success(request, '%d holding%s imported.' % (made, '' if made == 1 else 's'))
            return redirect('investments:portfolio')
    ok = [r for r in rows if not r['problems'] and not r['duplicate']]
    base = Settings.for_user(request.user).base_currency
    return render(request, 'investments/import.html', {
        'text': text, 'rows': rows, 'problems': problems, 'ok': len(ok), 'base': base,
        'total': sum((r['cost_base'] or 0 for r in ok), Decimal('0')), 'columns': importer.COLUMNS})


# ---- performance (RB09) ------------------------------------------------------------------
PERF_RANGES = [('1Y', 365), ('3Y', 1096), ('5Y', 1826), ('All', None)]


def perf_context(request):
    """For the computer's Performance page and the phone's: the period,
    the portfolio against the benchmarks, and % a year per holding."""
    from investments import performance as P
    trades = engine.trades_for(request.user)
    first = P.tracking_start(request.user)       # RB09: everything counts from here
    today = timezone.localdate()
    # longer periods only once there is that much history
    ranges = [c for c, d in PERF_RANGES if d is None or (first and first <= today - dt.timedelta(days=d))]
    code = request.GET.get('r') if request.GET.get('r') in ranges else 'All'
    days = dict(PERF_RANGES)[code]
    start = (today - dt.timedelta(days=days)) if days else (first or today)
    if first and start < first:
        start = first
    bench = P.benchmarks()
    cmp_ = P.compare(request.user, start, today) if trades else None
    rows, tot = P.holdings(request.user, today) if trades else ([], None)
    insts = list({t.instrument_id: t.instrument for t in trades}.values())
    return {
        'r': code, 'ranges': ranges, 'first': first, 'cmp': cmp_,
        'period': {'1Y': 'last 12 months', '3Y': 'last 3 years', '5Y': 'last 5 years'}.get(code),
        'rows': rows, 'tot': tot, 'base': Settings.for_user(request.user).base_currency,
        'later': later(request, insts, since=(start - dt.timedelta(days=7)) if trades else None,
                       extra=bench, dividends=True),
        'chart_args': cmp_,
    }


@login_required
@permission_required(VIEW, raise_exception=True)
def performance(request):
    """RB09 - % a year per holding and for the portfolio, and the portfolio
    against MSCI World and the S&P 500 (see investments/performance.py)."""
    ctx = perf_context(request)
    ctx['chart'] = charts.compare(ctx['cmp']['lines'], width=1000, height=300) if ctx['cmp'] else ''
    return render(request, 'investments/performance.html', ctx)


# ---- reports: the allocation (RB07.2) ---------------------------------------------------
@login_required
@permission_required(VIEW, raise_exception=True)
def reports(request):
    """RB07.2 - just the allocation: today's holdings at today's prices, as
    a % of the portfolio, by holding, sector, country and currency. The
    period, the value chart, the tax-return summary, the dividends by month
    and the Excel export were taken out at Demetri's request."""
    pf = engine.Portfolio(request.user)
    return render(request, 'investments/reports.html', {
        'pf': pf, 'later': later(request, [p.inst for p in pf.holdings]), 'splits': allocation(pf)})


def allocation(pf):
    """RB07.3 - the four splits, for the computer and the phone:
    [(title, icon, [(name, value, %, bar width, colour no.)], pie)]. RB07.6:
    with a pie (charts.pie - the largest seven, the rest as Other) and each
    row's slice colour, for the Bars | Pie switch."""
    from investments.templatetags.invest import money

    def split(title, icon, attr):
        r = pf.split(attr)
        top = max((x[2] for x in r), default=0) or 1
        slices = charts.pie_groups(r)
        colour = {n: s[3] for s in slices for n in s[4]}
        rows = [(n, v, p, p / top * 100, colour.get(n, charts.SLICES)) for n, v, p in r]
        return (title, icon, rows, charts.pie(slices, lambda v: money(v, pf.base)))
    return [split('By holding', 'fa-briefcase', 'holding'), split('By sector', 'fa-industry', 'sector'),
            split('By country', 'fa-globe-europe', 'country'), split('By currency', 'fa-coins', 'currency')]


