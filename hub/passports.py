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

from pages import passport_holder as PH
from pages.models import HouseholdMember, Passport
from pages.workspace import ensure_workspace

ACCENT, SOFT = '#2C4A7C', '#E8EEF7'
VIEW = 'auth.can_access_passports'
EDIT = 'auth.can_edit_passports'


def window(d):
    return Passport.REMIND_DAYS.get(d.remind_months, Passport.REMIND_DAYS[None])


_SEEN = {}


def holder(d):
    """Whose document, as the phone groups it: the household member.

    RA96 - Demetri, 20 Dec: "why has it added the renewed passport to
    Demetri and not included it in the rest" and "One must only be able to
    add a document for a person in our list of Angy, Alexandra, Demetri and
    Erene". A document linked to its member shows under the member; one
    not linked yet is matched by the rule the link itself uses
    (pages.passport_holder: exact, folded, then the ALIASES Demetri wrote
    down - "demetri manias" is Demetri); only a name matching nobody shows
    as typed.
    """
    if d.holder_id and d.holder:
        return d.holder.name
    key = (d.workspace_id, d.holder_name)
    if key not in _SEEN:
        ms = list(HouseholdMember.objects.filter(workspace_id=d.workspace_id, is_active=True))
        m = match_read(d.holder_name, ms)
        _SEEN[key] = m.name if m else ''
    return _SEEN[key] or d.holder_name or 'Someone'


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
    _SEEN.clear()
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
        people=list(people.items()), first=due[0] if due else None, due=due,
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


# ---------------------------------------------------------------------------
# RA93, 20 Dec 2026 - add or replace a document from a photo.
#
#   app/passports/add/              a new document
#   app/passports/<pk>/replace/     the renewed one, over the old record
#   app/passports/read/             the photo, read by Claude    (no-store)
#
# Demetri chose "AI reads it": Claude reads the photo only when "Read the
# details" is tapped, and fills the form in to be checked. Saving keeps the
# photo as the scanned copy, exactly as a scan added on the computer.
# ---------------------------------------------------------------------------
from . import passport_photo as PP               # noqa: E402

BIGGEST = 12 * 1024 * 1024
SCAN_TYPES = ('image/', 'application/pdf')
FIELDS = ('member', 'document_type', 'document_number',
          'country_of_issue', 'date_of_issue', 'expiry_date')


def members(user):
    """Whose documents can be added: the household (RA96 - "only ... a
    person in our list of Angy, Alexandra, Demetri and Erene")."""
    ws = ensure_workspace(user)
    return list(HouseholdMember.objects.filter(workspace=ws, is_active=True).order_by('name'))


def member_of(d, ms):
    if d.holder_id:
        return next((m for m in ms if m.pk == d.holder_id), None)
    return match_read(d.holder_name, ms)


def name_for(member, ws_id):
    """The holder name this member's documents already use ("Demetri
    Manias"), so the computer's list keeps them together; else the
    member's own name."""
    from collections import Counter
    names = Counter()
    ms = list(HouseholdMember.objects.filter(workspace_id=ws_id, is_active=True))
    for d in Passport.objects.filter(workspace_id=ws_id).exclude(holder_name=''):
        m = (next((x for x in ms if x.pk == d.holder_id), None) if d.holder_id
             else match_read(d.holder_name, ms))
        if m is not None and m.pk == member.pk:
            names[d.holder_name] += 1
    return names.most_common(1)[0][0] if names else member.name


def match_read(name, ms):
    """The member a name read from a photo is: the usual rule, else the
    first name ("ALEXANDRA MARIA MANIA" -> Alexandra) when only one
    member has it."""
    if not name:
        return None
    hits = PH.matches(ms, name)
    if len(hits) == 1:
        return hits[0]
    if not name.split():
        return None
    first = PH.fold(name.split()[0])
    hits = [m for m in ms if PH.fold(m.name.split()[0]) == first]
    return hits[0] if len(hits) == 1 else None


def _date(s):
    s = (s or '').strip()
    if not s:
        return None, True
    try:
        return dt.date.fromisoformat(s), True
    except ValueError:
        return None, False


def _check(post, photo, ms=()):
    """(values, errors) for the form."""
    v = {f: ' '.join((post.get(f) or '').split()) for f in FIELDS}
    v['document_number'] = v['document_number'].replace(' ', '')
    v['remind_months'] = post.get('remind_months') or ''
    err = []
    if not v['member']:
        err.append('Choose whose document it is.')
    if v['document_type'] not in dict(Passport.DOCUMENT_TYPE_CHOICES):
        err.append('Choose the kind of document.')
    if not v['document_number']:
        err.append('The document number is missing.')
    if not v['country_of_issue']:
        err.append('The country of issue is missing.')
    issued, ok1 = _date(v['date_of_issue'])
    expires, ok2 = _date(v['expiry_date'])
    if not (ok1 and ok2):
        err.append('A date could not be read - use the date picker.')
    elif issued and expires and expires <= issued:
        err.append('The expiry date is before the issue date.')
    if photo is not None:
        if photo.size > BIGGEST:
            err.append('The photo is too big (12 MB at most).')
        elif not (photo.content_type or '').startswith(SCAN_TYPES):
            err.append('The scan must be a photo or a PDF.')
    v['issued'], v['expires'] = issued, expires
    v['who'] = next((m for m in ms if str(m.pk) == v['member']), None)
    if v['member'] and v['who'] is None:
        err.append('Choose someone from the household.')
    return v, err


def _remind(v):
    try:
        n = int(v or 0)
    except ValueError:
        return None
    return n if n in dict(Passport.REMIND_CHOICES) else None


def _form(request, d, v, err):
    return render(request, 'hub/passports/add.html', _ctx(
        d=d, v=v, errors=err, members=members(request.user),
        kinds=Passport.DOCUMENT_TYPE_CHOICES,
        remind_choices=Passport.REMIND_CHOICES, tab='documents'),
        status=400 if err else 200)


def _save(request, d):
    photo = request.FILES.get('photo')
    v, err = _check(request.POST, photo, members(request.user))
    if err:
        return _form(request, d, v, err)
    ws = ensure_workspace(request.user)
    new = d is None
    if new:
        d = Passport(workspace=ws)
    who = v['who']
    if d.holder_id != who.pk or not d.holder_name:
        d.holder_name = name_for(who, d.workspace_id)
    d.holder = who
    d.document_type = v['document_type']
    d.document_number = v['document_number']
    d.country_of_issue = v['country_of_issue']
    d.date_of_issue = v['issued']
    d.expiry_date = v['expires']
    d.status = 'active'
    d.remind_months = _remind(v['remind_months'])
    if photo is not None:
        d.document_file = photo
    d.save()
    messages.success(request, (
        'Added %s\u2019s %s.' if new else 'Renewed %s\u2019s %s \u2013 the reminders start again from the new date.')
        % (holder(d), d.get_document_type_display().lower()))
    return redirect('hub:passport', pk=d.pk)


@login_required
@permission_required(EDIT, raise_exception=True)
def add(request):
    if request.method == 'POST':
        return _save(request, None)
    v = {f: '' for f in FIELDS}
    v.update(document_type=request.GET.get('kind', 'passport'), remind_months='')
    return _form(request, None, v, [])


@login_required
@permission_required(EDIT, raise_exception=True)
def new_scan(request, pk):
    """RA98 - Demetri, 20 Dec: "How do i replace an existing copy of a
    document, if I am not happy with it?" A new photo (or PDF) for the
    scan only - the same editor; the details stay as they are."""
    d = _mine(request, pk)
    err = []
    if request.method == 'POST':
        photo = request.FILES.get('photo')
        if photo is None:
            err.append('Take or choose a photo first.')
        elif photo.size > BIGGEST:
            err.append('The photo is too big (12 MB at most).')
        elif not (photo.content_type or '').startswith(SCAN_TYPES):
            err.append('The scan must be a photo or a PDF.')
        if not err:
            had = bool(d.document_file)
            d.document_file = photo
            d.save(update_fields=['document_file', 'updated_at'])
            messages.success(request, 'Scan replaced.' if had else 'Scan added.')
            return redirect('hub:passport', pk=d.pk)
    return render(request, 'hub/passports/add.html', _ctx(
        d=d, v={}, errors=err, scan_only=True, members=[], kinds=[], remind_choices=[],
        tab='documents'), status=400 if err else 200)


@login_required
@permission_required(EDIT, raise_exception=True)
def replace(request, pk):
    d = _mine(request, pk)
    if request.method == 'POST':
        return _save(request, d)
    # The person, the kind and the country carry over; the number and the
    # dates are the new document's, so they start empty.
    v = {f: '' for f in FIELDS}
    m = member_of(d, members(request.user))
    v.update(member=str(m.pk) if m else '', document_type=d.document_type,
             country_of_issue=d.country_of_issue,
             remind_months=d.remind_months or '')
    return _form(request, d, v, [])


@login_required
@permission_required(EDIT, raise_exception=True)
@require_POST
def read_photo(request):
    photo = request.FILES.get('photo')
    if photo is None:
        return _no_store(JsonResponse({'error': 'Take or choose a photo first.'}, status=400))
    if photo.size > BIGGEST:
        return _no_store(JsonResponse({'error': 'The photo is too big (12 MB at most).'}, status=400))
    try:
        found = PP.read(photo.read(), photo.content_type)
    except PP.ReadError as e:
        return _no_store(JsonResponse({'error': str(e)}, status=502))
    m = match_read(found.pop('holder_name', ''), members(request.user))
    found['member'] = str(m.pk) if m else ''
    box = found.pop('box', None)
    got = [k for k, val in found.items() if val]
    return _no_store(JsonResponse({'fields': found, 'found': len(got), 'box': box}))
