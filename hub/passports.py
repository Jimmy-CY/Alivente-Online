"""hub/passports.py - RA92, 20 Dec 2026. Passports on the phone, in the one
Alivente app (design canvas, page Passports; approved by Demetri 20 Dec:
"The Passport screens look great!!").

    app/passports/                 the family's documents by person
    app/passports/renewals/        what expires, soonest first
    app/passports/<pk>/            one document
    app/passports/<pk>/number/     its full number, asked for     (no-store)
    app/passports/<pk>/scan/       its scanned copy, online only  (no-store)
    app/passports/<pk>/status/     applied for renewal / back to active

The same documents as Personal -> Passports on the computer: those of the
person's workspace (Passport.objects.for_user). The scan and the full
number are never kept on the phone: both come from pages the service
worker leaves alone and the browser is told not to store.
"""
import datetime as dt
import mimetypes

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from pages.models import Passport

ACCENT, SOFT = '#2C4A7C', '#E8EEF7'
VIEW = 'auth.can_access_passports'
EDIT = 'auth.can_edit_passports'


def window(d):
    return Passport.REMIND_DAYS.get(d.remind_months, Passport.REMIND_DAYS[None])


def holder(d):
    return (d.holder.name if d.holder_id and d.holder else d.holder_name) or 'Someone'


def state(d, today):
    """(words, colour, needs renewing)"""
    if d.status == 'inactive':
        return 'Inactive', 'grey', False
    if d.status == 'renewal':
        return 'Applied for', 'grey', False
    if not d.expiry_date:
        return 'No expiry', 'grey', False
    left = (d.expiry_date - today).days
    if left < 0:
        return 'Expired', 'red', True
    if left <= window(d):
        return '%d day%s' % (left, '' if left == 1 else 's'), \
            ('red' if left <= 30 else 'amber'), True
    return 'Valid', 'green', False


def masked(number):
    n = (number or '').replace(' ', '')
    return ('•••• ' + n[-4:]) if len(n) > 4 else '••••'


def rows(user, today=None):
    today = today or timezone.localdate()
    out = []
    for d in Passport.objects.for_user(user).select_related('holder'):
        words, colour, due = state(d, today)
        out.append({'d': d, 'holder': holder(d), 'words': words,
                    'colour': colour, 'due': due,
                    'left': (d.expiry_date - today).days if d.expiry_date else None,
                    'kind': d.get_document_type_display()})
    return out


def needing(user, today=None):
    return sorted((r for r in rows(user, today) if r['due']),
                  key=lambda r: r['left'])


def _ctx(**kw):
    kw.update({'accent': ACCENT, 'accent_soft': SOFT})
    return kw


def _mine(request, pk):
    return get_object_or_404(Passport.objects.for_user(request.user), pk=pk)


@login_required
@permission_required(VIEW, raise_exception=True)
def documents(request):
    today = timezone.localdate()
    all_rows = rows(request.user, today)
    live = [r for r in all_rows if r['d'].status != 'inactive']
    people = {}
    for r in sorted(live, key=lambda r: (r['holder'].lower(), r['kind'])):
        people.setdefault(r['holder'], []).append(r)
    due = sorted((r for r in live if r['due']), key=lambda r: r['left'])
    return render(request, 'hub/passports/documents.html', _ctx(
        people=list(people.items()), first=due[0] if due else None,
        due_count=len(due), total=len(live),
        inactive=[r for r in all_rows if r['d'].status == 'inactive'],
        can_edit=request.user.has_perm(EDIT), tab='documents'))


@login_required
@permission_required(VIEW, raise_exception=True)
def renewals(request):
    today = timezone.localdate()
    horizon = today + dt.timedelta(days=3 * 365)
    rs = [r for r in rows(request.user, today) if r['d'].status != 'inactive']
    return render(request, 'hub/passports/renewals.html', _ctx(
        now=sorted((r for r in rs if r['due']), key=lambda r: r['left']),
        applied=[r for r in rs if r['d'].status == 'renewal'],
        later=sorted((r for r in rs if not r['due'] and r['d'].status == 'active'
                      and r['d'].expiry_date and r['d'].expiry_date <= horizon),
                     key=lambda r: r['d'].expiry_date),
        tab='renewals'))


@login_required
@permission_required(VIEW, raise_exception=True)
def document(request, pk):
    d = _mine(request, pk)
    today = timezone.localdate()
    words, colour, due = state(d, today)
    left = (d.expiry_date - today).days if d.expiry_date else None
    w = window(d)
    pct = 0 if left is None else max(0, min(100, round(100 * left / w)))
    return render(request, 'hub/passports/document.html', _ctx(
        d=d, holder=holder(d), words=words, colour=colour, due=due,
        left=left, pct=pct, masked=masked(d.document_number),
        remind=dict(Passport.REMIND_CHOICES).get(d.remind_months,
                                                 '6 months before'),
        can_edit=request.user.has_perm(EDIT), tab='documents'))


def _no_store(r):
    r['Cache-Control'] = 'no-store, private'
    r['X-Content-Type-Options'] = 'nosniff'
    return r


@login_required
@permission_required(VIEW, raise_exception=True)
def number(request, pk):
    d = _mine(request, pk)
    return _no_store(JsonResponse({'number': d.document_number}))


@login_required
@permission_required(VIEW, raise_exception=True)
def scan(request, pk):
    d = _mine(request, pk)
    if not d.document_file:
        raise Http404()
    name = d.document_file.name.rsplit('/', 1)[-1]
    kind = mimetypes.guess_type(name)[0] or 'application/octet-stream'
    r = FileResponse(d.document_file.open('rb'), content_type=kind)
    r['Content-Disposition'] = 'inline; filename="%s"' % name.replace('"', '')
    return _no_store(r)


@login_required
@permission_required(EDIT, raise_exception=True)
@require_POST
def set_status(request, pk):
    d = _mine(request, pk)
    to = request.POST.get('to')
    if to not in ('renewal', 'active'):
        raise Http404()
    d.status = to
    d.save(update_fields=['status', 'updated_at'])
    messages.success(request, (
        'Marked as applied for renewal - the reminders stop until the new '
        'one is added.' if to == 'renewal' else 'Back to active.'))
    nxt = request.POST.get('next') or ''
    if nxt.startswith('/app/passports/'):
        return redirect(nxt)
    return redirect('hub:passport', pk=d.pk)
