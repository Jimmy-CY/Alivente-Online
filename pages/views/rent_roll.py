# -*- coding: utf-8 -*-
"""Rent Roll - a Tenants report. RA75, 12 Dec 2026.

HIS IDEA, from "what reports would add value": one table of every rentable
property as at a date - who is in it, on what rent, levy and deposit, and
for how long. The page banks, valuers, buyers and the accountant ask for
first, and until now its facts were spread over Tenants, Properties and
three reports.

AS AT A DATE, not "today" only: a lease is in the roll when it has started
on or before the date and has not ended before it (no end date = open).
Read-only. No money is calculated that the tenancy does not already hold -
the figures are the tenancy's own rent, levy and deposit.

WALT is the weighted average unexpired lease term, weighted by rent - the
one-number answer to "how long is this income secured for". A lease with no
end date is left out of WALT (it has no term) and counted in a note.

THE NEXT LEASE - his rule, 12 Dec. A tenancy that starts after the date is
shown under the current one (or on a vacant row) as the next lease, and it
says whether it is a RENEWAL by the same tenant or a NEW TENANT. It counts -
no amber flag, WALT runs on to its end, less any gap - only when its lease
agreement is uploaded ("if a lease has been created and a lease agreement is
uploaded, then this is taken as a given"). Without one it is shown as "not
yet signed" and changes no figure. A completed e-signing files the signed
lease on the tenancy, so it counts the same way.

SEASONAL / SHORT-STAY - his case, Ionion: let to holiday guests with no
lease. Such a property is not "vacant" - it earns from the Revenue table,
not a tenancy - so with no lease in force it is shown as Seasonal, with the
year's revenue from the Revenue table in brackets. It is left out of
properties let, occupancy (as the property's own Include in Occupancy flag
already says), WALT and the rent totals, which are lease income.
A property is seasonal - the P&L's rule - when it has never had a tenancy and
has Revenue-table rows, or has Include in Occupancy unticked; its figure is
the P&L's own annual revenue for the year of the date.

SAME TENANT has no link to read - a renewal is a duplicated tenancy - so it
is decided by who the tenant is: the same ID / passport number, the same
company registration number, or the same name - any one is enough (RA77:
passports are renewed, people are not).
"""
from datetime import date

from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import render

from ..models import (props, tenant, revenue as Revenue,
                      lease_revenue_rows)

_MON = ('jan', 'feb', 'mar', 'apr', 'may', 'jun',
        'jul', 'aug', 'sep', 'oct', 'nov', 'dec')


def _season_months(prop, as_at, n=36):
    """[(first_day, last_day, amount)] for the n months from the date's own
    month - the property's Revenue-table budget, month by month, exactly as
    the P&L reads it for each year (lease_revenue_rows). RA78: the table
    holds one twelve-month pattern, so later years repeat it."""
    from calendar import monthrange
    by_year = {}
    out = []
    y, m = as_at.year, as_at.month
    for _ in range(n):
        if y not in by_year:
            tot = [0.0] * 12
            for r in lease_revenue_rows(prop, y):
                for i, mm in enumerate(_MON):
                    tot[i] += float(getattr(r, 'revenue_' + mm, 0) or 0)
            by_year[y] = tot
        out.append((date(y, m, 1), date(y, m, monthrange(y, m)[1]),
                    by_year[y][m - 1]))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def _season_label(months):
    """'May-Oct' from the budgeted months of one year."""
    names = [d.strftime('%b') for d, _, v in months if v]
    if not names:
        return ''
    return names[0] if len(names) == 1 else '%s&ndash;%s' % (names[0], names[-1])

__all__ = ['rent_roll']


def _norm(v):
    return ' '.join((v or '').lower().split())


def _same_tenant(a, b):
    """RA77 - any one match is enough: the same ID / passport number, the
    same company registration number, OR the same name. His Athens - Second
    Floor: "Their old passports expired. Same people." - a renewal carries
    the new passport, so a differing number must not outvote the name."""
    for f in ('tenant_id_number', 'tenant_company_reg_no'):
        x, y = _norm(getattr(a, f, '')), _norm(getattr(b, f, ''))
        if x and y and x == y:
            return True
    na, nb = _norm(a.tenant_display_name), _norm(b.tenant_display_name)
    return bool(na) and na == nb


def _signed(t):
    return bool(t.tenant_lease_agreement)


def _months_between(a, b):
    """Whole and part months from a to b, never below 0."""
    if b < a:
        return 0.0
    return round((b - a).days / 30.4375, 1)


HORIZON_MONTHS = 36


def _bar(as_at, segs):
    """Segments of the secured-term bar, as % of a 36-month window from the
    date. segs: (start, end_or_None, kind, title). RA75 - his ask for a
    cleverer way to show renewals: one bar per property, the current lease
    and the next one laid end to end, so the term that is secured is
    something you SEE rather than add up."""
    span = HORIZON_MONTHS * 30.4375
    out = []
    for start, end, kind, title in segs:
        a = max(0.0, (start - as_at).days) if start else 0.0
        b = span if end is None else min(span, (end - as_at).days + 1)
        if b <= a:
            continue
        out.append({'left': round(100 * a / span, 2),
                    'width': round(100 * (b - a) / span, 2),
                    'kind': kind, 'title': title,
                    'open': end is None or (end - as_at).days + 1 > span})
    return out


@login_required
@permission_required('auth.can_access_tenants', raise_exception=True)
def rent_roll(request):
    as_at = date.today()
    raw = request.GET.get('date', '')
    if raw:
        try:
            as_at = date.fromisoformat(raw)
        except ValueError:
            pass

    # RA76 - his catch, "I don't see Ionion": a short-stay villa is not
    # marked Available for Rent (it has no tenancy to offer), so the filter
    # above dropped it. An active property is on the roll when it is
    # available for rent OR it is seasonal - Include in Occupancy unticked,
    # or revenue rows of its own in the Revenue table.
    #
    # SEASONAL IS THE P&L's RULE - his "but it is in my P&L". The P&L
    # (models.lease_revenue_rows) treats a property with NO tenancy ever as
    # seasonal and takes its income from the Revenue table as it stands -
    # Ionion's "Rental" line included, though that line type carries the
    # lease 'rent' role. The first cut of this screen skipped role rows and
    # so missed Ionion twice: off the list, and nothing to show.
    leased_ids = set(tenant.objects.values_list('prop_id', flat=True))
    seasonal_ids = set(Revenue.objects.filter(
        prop__prop_status='Active').exclude(prop_id__in=leased_ids)
        .values_list('prop_id', flat=True))
    properties = list(props.objects.filter(
        Q(prop_available_for_rent='Yes') | Q(prop_include_in_occupancy=False)
        | Q(prop_id__in=seasonal_ids),
        prop_status='Active',
    ).order_by('prop_country', 'prop_name'))

    leases = tenant.objects.filter(
        prop__in=properties,
        tenant_lease_start_date__lte=as_at,
    ).select_related('prop').order_by('-tenant_lease_start_date')

    # The next lease per property: the earliest signed one after the date,
    # else the earliest unsigned one (shown, but counting for nothing).
    upcoming = {}
    for t in tenant.objects.filter(
            prop__in=properties, tenant_lease_start_date__gt=as_at
    ).order_by('tenant_lease_start_date'):
        have = upcoming.get(t.prop_id)
        if have is None or (_signed(t) and not _signed(have)):
            upcoming[t.prop_id] = t

    # RA78 - SEASONAL IN THE ROLL, his question: "if I run the report in
    # April, it will show the rentals for those 36 months?" The budget,
    # month by month for the 36 months from the date (the P&L's own
    # figures), and the NEXT TWELVE MONTHS of it as the property's figure -
    # rolling from the date, not a calendar year, so December shows next
    # summer and not the one just gone. Budget, not contract: it is shown
    # beside the lease figures and never inside them.
    season = {}
    for p in properties:
        if p.prop_id in seasonal_ids or not p.prop_include_in_occupancy:
            season[p.prop_id] = _season_months(p, as_at)

    in_force = {}
    last_end = {}
    for t in leases:
        end = t.tenant_lease_end_date
        if end is None or end >= as_at:
            in_force.setdefault(t.prop_id, t)       # newest start wins
        elif end < as_at:
            if t.prop_id not in last_end or end > last_end[t.prop_id]:
                last_end[t.prop_id] = end

    groups, order = {}, []
    tot = {'rent': 0, 'levy': 0, 'deposit': 0, 'area': 0, 'let': 0,
           'count': 0, 'seasonal': 0, 'season_rev': 0}
    walt_num = walt_rent = 0.0
    open_ended = 0
    extended = 0

    for p in properties:
        country = p.prop_country or 'Other'
        if country not in groups:
            groups[country] = {'country': country, 'rows': [],
                               'rent': 0, 'levy': 0, 'deposit': 0,
                               'let': 0, 'count': 0, 'seasonal': 0,
                               'season_rev': 0}
            order.append(country)
        g = groups[country]
        t = in_force.get(p.prop_id)
        nxt = upcoming.get(p.prop_id)
        row = {'prop': p, 'area': p.prop_floor_area}
        if nxt:
            row['next'] = {
                'name': nxt.tenant_display_name,
                'start': nxt.tenant_lease_start_date,
                'end': nxt.tenant_lease_end_date,
                'rent': nxt.tenant_rent or 0,
                'signed': _signed(nxt),
                'renewal': bool(t) and _same_tenant(t, nxt),
            }
        segs = []
        if t:
            segs.append((as_at, t.tenant_lease_end_date, 'current',
                         '%s: %s to %s, EUR %s' % (
                             t.tenant_display_name,
                             t.tenant_lease_start_date.strftime('%d/%m/%y'),
                             t.tenant_lease_end_date.strftime('%d/%m/%y')
                             if t.tenant_lease_end_date else 'open',
                             t.tenant_rent or 0)))
        if nxt:
            kind = 'renewal' if row['next']['renewal'] else 'newtenant'
            if not row['next']['signed']:
                kind = 'unsigned'
            segs.append((nxt.tenant_lease_start_date, nxt.tenant_lease_end_date,
                         kind, '%s%s: %s to %s, EUR %s' % (
                             'Renewal' if row['next']['renewal']
                             else 'New tenant ' + nxt.tenant_display_name,
                             '' if row['next']['signed'] else ' (not yet signed)',
                             nxt.tenant_lease_start_date.strftime('%d/%m/%y'),
                             nxt.tenant_lease_end_date.strftime('%d/%m/%y')
                             if nxt.tenant_lease_end_date else 'open',
                             nxt.tenant_rent or 0)))
        row['bar'] = _bar(as_at, segs)
        if t:
            rent = t.tenant_rent or 0
            levy = t.tenant_levies or 0
            dep = t.tenant_deposit or 0
            end = t.tenant_lease_end_date
            remaining = _months_between(as_at, end) if end else None
            secured = remaining
            nx = row.get('next')
            if end and nx and nx['signed']:
                # Income runs on to the next lease's end, less the gap.
                if nx['end']:
                    gap = max(0.0, _months_between(end, nx['start']) - 0.1)
                    secured = _months_between(as_at, nx['end']) - gap
                else:
                    secured = None
                extended += 1
            row.update({
                'tenant': t, 'name': t.tenant_display_name,
                'start': t.tenant_lease_start_date, 'end': end,
                'remaining': remaining, 'secured': secured,
                'rent': rent, 'levy': levy, 'revenue': rent + levy,
                'deposit': dep, 'terms': t.tenant_payment_terms,
                'per_m2': (round(rent / p.prop_floor_area, 2)
                           if p.prop_floor_area else None),
                # RA75, his catch: "we only have 2.6 months secured, but
                # we actually have" the next lease too. The column is the
                # SECURED term - on through a signed next lease - and the
                # flag reads the same number.
                'ending_soon': secured is not None and secured <= 3,
            })
            g['rent'] += rent; g['levy'] += levy; g['deposit'] += dep
            g['let'] += 1
            if secured is None:
                open_ended += 1
            else:
                walt_num += secured * rent; walt_rent += rent
        elif p.prop_id in seasonal_ids or not p.prop_include_in_occupancy:
            months = season.get(p.prop_id, [])
            next12 = round(sum(v for _, _, v in months[:12]))
            bsegs, run = [], None
            for d0, d1, v in months:
                if v and run and (d0 - run[1]).days == 1:
                    run = [run[0], d1, run[2] + v]
                elif v:
                    if run:
                        bsegs.append(run)
                    run = [d0, d1, v]
                elif run:
                    bsegs.append(run); run = None
            if run:
                bsegs.append(run)
            row.update({
                'seasonal': True, 'season_rev': next12,
                'season_label': _season_label(months[:12]) or
                                _season_label(months[12:24]),
                'season_months': months,
                'bar': _bar(as_at, [
                    (max(a, as_at), b, 'season',
                     'Budget %s - %s: EUR %s' % (a.strftime('%b %Y'),
                                                  b.strftime('%b %Y'),
                                                  round(v)))
                    for a, b, v in bsegs]),
            })
            g['seasonal'] += 1
            g['season_rev'] += next12
        else:
            row.update({'vacant': True, 'since': last_end.get(p.prop_id)})
            nx = row.get('next')
            if nx and nx['signed']:
                # RA75 - his confusion over Ionion: a vacant property with a
                # signed incoming lease says how long it is empty, and the
                # months that lease secures (its own length).
                row['vacant_until'] = nx['start']
                row['secured'] = (_months_between(nx['start'], nx['end'])
                                  if nx['end'] else None)
                row['gap'] = _months_between(as_at, nx['start'])
        if not row.get('seasonal'):
            g['count'] += 1
        g['rows'].append(row)

    for c in order:
        g = groups[c]
        for k in ('rent', 'levy', 'deposit', 'let', 'count', 'seasonal',
                  'season_rev'):
            tot[k] += g[k]
    tot['area'] = sum(p.prop_floor_area or 0 for p in properties)

    summary = {
        'let': tot['let'], 'count': tot['count'],
        'seasonal': tot['seasonal'],
        'occupancy': (round(100 * tot['let'] / tot['count'])
                      if tot['count'] else 0),
        # RA77 - REVENUE IS RENT PLUS LEVY, his rule: "the tenants are
        # contractually responsible to pay me the Rent PLUS the Levy" - so
        # what is owed is both; the levy is then paid on to the building.
        'monthly': tot['rent'] + tot['levy'],
        'monthly_rent': tot['rent'], 'monthly_levy': tot['levy'],
        'annual': (tot['rent'] + tot['levy']) * 12,
        'season_rev': tot['season_rev'],
        'annual_incl': (tot['rent'] + tot['levy']) * 12 + tot['season_rev'],
        'deposits': tot['deposit'],
        'walt': (round(walt_num / walt_rent / 12, 1) if walt_rent else None),
        'open_ended': open_ended,
        'extended': extended,
    }
    if request.GET.get('format') == 'xlsx':
        return _xlsx(as_at, [groups[c] for c in order], tot, summary)

    ticks = [{'left': round(100 * m / HORIZON_MONTHS, 2),
              'label': "'%s" % str(as_at.year + k)[-2:]}
             for k, m in ((1, 12), (2, 24))]
    return render(request, 'rent_roll.html', {
        'ticks': ticks, 'horizon': HORIZON_MONTHS,
        'as_at': as_at, 'groups': [groups[c] for c in order],
        'totals': tot, 'summary': summary,
        'many_countries': len(order) > 1,
    })


def _xlsx(as_at, groups, tot, summary):
    """The same roll as a spreadsheet - what a bank or valuer asks for. It
    carries the columns the screen leaves out for width: payment terms,
    floor area and the next lease in full."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = 'Rent Roll'
    ws.append(['Alivente Limited - Rent Roll as at %s'
               % as_at.strftime('%d/%m/%Y')])
    ws['A1'].font = Font(bold=True, size=13)
    ws.append(['Let %d of %d%s | Occupancy %d%% | Monthly revenue (rent + levy) EUR %s | '
               'Annual revenue EUR %s%s | Deposits held EUR %s | WALT %s' % (
                   summary['let'], summary['count'],
                   (' (+%d seasonal)' % summary['seasonal'])
                   if summary['seasonal'] else '',
                   summary['occupancy'], summary['monthly'],
                   summary['annual'],
                   (' + seasonal budget EUR %s = EUR %s' % (
                       summary['season_rev'], summary['annual_incl']))
                   if summary['season_rev'] else '',
                   summary['deposits'],
                   ('%s yrs' % summary['walt'])
                   if summary['walt'] is not None else '-')])
    ws.append([])
    head = ['Country', 'Property', 'Status', 'Tenant', 'Lease start',
            'Lease end', 'Months left (this lease)', 'Months secured',
            'Revenue (rent + levy)', 'Rent', 'Levy', 'Deposit', 'Payment terms (days)',
            'Floor area (m2)', 'Rent per m2', 'Next lease', 'Next tenant',
            'Next start', 'Next end', 'Next rent', 'Next lease signed',
            'Seasonal budget (next 12 months)']
    ws.append(head)
    hr = ws.max_row
    fill = PatternFill('solid', fgColor='0E7C8B')
    for c in ws[hr]:
        c.font = Font(bold=True, color='FFFFFF')
        c.fill = fill
        c.alignment = Alignment(wrap_text=True, vertical='center')

    for g in groups:
        for r in g['rows']:
            n = r.get('next') or {}
            status = ('Seasonal' if r.get('seasonal') else
                      'Vacant' if r.get('vacant') else 'Let')
            nxt_kind = ''
            if n:
                nxt_kind = 'Renewal - same tenant' if n['renewal'] \
                    else 'New tenant'
            ws.append([
                g['country'], r['prop'].prop_name, status,
                r.get('name', ''), r.get('start'), r.get('end'),
                r.get('remaining'), r.get('secured'), r.get('revenue'),
                r.get('rent'), r.get('levy'), r.get('deposit'),
                r.get('terms'), r.get('area'), r.get('per_m2'),
                nxt_kind, n.get('name', '') if n else '',
                n.get('start') if n else None, n.get('end') if n else None,
                n.get('rent') if n else None,
                ('Yes' if n['signed'] else 'No') if n else '',
                r.get('season_rev') if r.get('seasonal') else None,
            ])
        ws.append(['', '%s total' % g['country'], '', '', None, None, None,
                   None, g['rent'] + g['levy'], g['rent'], g['levy'],
                   g['deposit']])
        for c in ws[ws.max_row]:
            c.font = Font(bold=True)
    ws.append(['', 'TOTAL', '', '', None, None, None, None,
               tot['rent'] + tot['levy'], tot['rent'], tot['levy'],
               tot['deposit']])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)

    for row in ws.iter_rows(min_row=hr + 1):
        for c in row:
            if c.column in (5, 6, 18, 19) and c.value:
                c.number_format = 'DD/MM/YYYY'
            elif c.column in (9, 10, 11, 12, 20, 22):
                c.number_format = '#,##0'
            elif c.column == 15:
                c.number_format = '#,##0.00'
    widths = [10, 24, 10, 28, 12, 12, 12, 12, 12, 10, 8, 10, 10, 10, 10, 22,
              26, 12, 12, 10, 10, 12]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[hr].height = 32
    ws.freeze_panes = ws.cell(row=hr + 1, column=3)

    # RA77 - the seasonal budget month by month for the 36 months, on a
    # sheet of its own: a budget, kept apart from the contracted roll.
    seas = [r for g in groups for r in g['rows'] if r.get('seasonal')]
    if seas:
        ws2 = wb.create_sheet('Seasonal budget')
        ws2.append(['Seasonal budget (Revenue table, as the P&L reads it) - '
                    'not contracted; later years repeat the twelve-month pattern'])
        ws2['A1'].font = Font(bold=True)
        months = seas[0]['season_months']
        ws2.append(['Property'] + [a.strftime('%b %Y') for a, _, _ in months]
                   + ['Next 12 months'])
        for c in ws2[2]:
            c.font = Font(bold=True, color='FFFFFF'); c.fill = fill
        for r in seas:
            ws2.append([r['prop'].prop_name]
                       + [round(v) for _, _, v in r['season_months']]
                       + [r['season_rev']])
        ws2.column_dimensions['A'].width = 24
        for row in ws2.iter_rows(min_row=3):
            for c in row[1:]:
                c.number_format = '#,##0'

    resp = HttpResponse(content_type=(
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'))
    resp['Content-Disposition'] = (
        'attachment; filename="Rent Roll %s.xlsx"' % as_at.isoformat())
    wb.save(resp)
    return resp
