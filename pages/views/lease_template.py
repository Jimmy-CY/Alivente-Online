"""
Lease template generator views and helpers.

Extracted from the legacy pages/views/main.py during the modular views
split (section ### LEASE TEMPLATE GENERATOR ###).

Functions (9, all lease-related)
--------------------------------
- is_superuser                  : Tiny User predicate helper. Appears
                                  unused (no callers found in the views
                                  modules) but kept verbatim in case
                                  templates or URL patterns reference it.
- generate_lease_agreement_view : Main lease-generation form view and
                                  POST handler.
- get_ordinal_day               : "1st", "2nd", "3rd", etc.
- number_to_words_greek         : integer -> Greek words.
- format_date_greek             : date -> "1η Ιανουαρίου 2026".
- translate_to_greek            : Large English->Greek dictionary for
                                  property / furniture / keys terms.
- generate_lease_document       : DocxTemplate-based generator.
- prepare_lease_template_data   : Large field-mapping helper.
- create_basic_lease_document   : python-docx fallback when no template
                                  file is present.

Note: a 10th function (spell_check_instructions) was originally
extracted here but was misplaced (it spell-checks recipe instructions,
not lease content) and was relocated to the recipe views in a
follow-up commit.
"""

import json
import logging
import os
import tempfile
from datetime import datetime

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docxtpl import DocxTemplate

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..models import props, tenant, CompanyDetails, GeneratedLease

logger = logging.getLogger(__name__)


def is_superuser(user):
    """Check if user is superuser"""
    return user.is_superuser


@login_required
@permission_required('auth.can_edit_tenants', raise_exception=True)
def generate_lease_agreement_view(request):
    """
    View to display the lease agreement generation form and handle document generation
    """
    # Get properties and tenants from your actual models
    properties = props.objects.filter(prop_available_for_rent='Yes').order_by('prop_name')
    # NB-1, 26 Oct 2026 - ONE TENANCY PER LINE, SAID SO. A tenant record is
    # per lease, and this list printed tenant_name alone, so a property
    # with three terms showed three near-identical names (his screenshot:
    # "Chrystalla Katelari" and twice "... and Antigoni Andreou"). Current
    # tenancies first, then the rest newest first; the template names each
    # by tenant_display_name and its lease dates.
    tenants = (tenant.objects.select_related('prop').all()
               .order_by('-tenant_current', '-tenant_lease_start_date',
                         'tenant_name'))

    context = {
        'properties': properties,
        'tenants': tenants,
        # GL-1, 28 Oct 2026 - the landlord, stored once.
        'company': CompanyDetails.current(),
    }

    if request.method == 'POST':
        try:
            # Extract form data
            country = request.POST.get('country')
            language = request.POST.get('language')
            property_id = request.POST.get('property')
            tenant_id = request.POST.get('tenant')

            # Get additional data from modal (JSON format)
            additional_data_json = request.POST.get('additional_data', '{}')

            # Validate additional_data is valid JSON
            try:
                additional_data = json.loads(additional_data_json)
            except json.JSONDecodeError:
                additional_data = {}
                logger.warning(f"Invalid JSON in additional_data: {additional_data_json}")

            # Validate required fields
            if not all([country, language, property_id, tenant_id]):
                messages.error(request, 'Please fill in all required fields.')
                return render(request, 'generate_lease_agreement.html', context)

            # Validate additional data was provided
            if not additional_data:
                messages.error(request, 'Please complete the additional data by clicking "Review & Complete Data".')
                return render(request, 'generate_lease_agreement.html', context)

            # Get property object from database
            try:
                property_obj = get_object_or_404(props, prop_id=property_id)
            except:
                messages.error(request, 'Selected property not found.')
                return render(request, 'generate_lease_agreement.html', context)

            # Handle tenant (existing or new)
            if tenant_id == 'new_tenant':
                # Create a mock tenant object with new tenant data
                new_tenant_data = additional_data.get('new_tenant_data', {})
                if not new_tenant_data.get('tenant_name'):
                    messages.error(request, 'Tenant name is required for new tenant.')
                    return render(request, 'generate_lease_agreement.html', context)

                tenant_obj = type('MockTenant', (), {
                    'tenant_name': new_tenant_data.get('tenant_name', ''),
                    'tenant_type': new_tenant_data.get('tenant_type', 'Individual'),
                    'tenant_passport_id': new_tenant_data.get('tenant_passport_id', ''),
                    'tenant_passport_country': new_tenant_data.get('tenant_passport_country', ''),
                    'tenant_email': new_tenant_data.get('tenant_email', ''),
                    'tenant_contact_number': new_tenant_data.get('tenant_contact_number', ''),
                    'tenant_address': new_tenant_data.get('tenant_address', ''),
                    'tenant_rent': None,
                    'tenant_deposit': None,
                    'tenant_lease_start_date': None,
                    'tenant_lease_end_date': None,
                    'tenant_levies': None,
                    'tenant_payment_terms': None,
                    'tenant_rental_type': None,
                    'tenant_renewal': None,
                    'tenant_renewal_period': None,
                })()
            else:
                # Get existing tenant
                try:
                    tenant_obj = get_object_or_404(tenant, tenant_id=tenant_id)
                except:
                    messages.error(request, 'Selected tenant not found.')
                    return render(request, 'generate_lease_agreement.html', context)

            # Generate the lease agreement
            # SEND FOR E-SIGNING - GE-1, 28 Oct 2026, his decisions: the
            # lease is built without the hand-signature lines, turned into
            # a PDF here, and the Send screen opens with it attached.
            # Existing tenants only, with a warning for anything else.
            if request.POST.get('action') == 'esign':
                refusal = esign_refusal(country, tenant_id,
                                        request.user.is_superuser)
                if refusal:
                    messages.error(request, refusal)
                    return render(request, 'generate_lease_agreement.html',
                                  context)
                return _prepare_for_esign(request, context, country,
                                          language, property_obj, tenant_obj,
                                          tenant_id, additional_data)

            document_path = generate_lease_document(
                country=country,
                language=language,
                property_obj=property_obj,
                tenant_obj=tenant_obj,
                additional_data=additional_data
            )

            if document_path:
                # THE JOINT TENANT GOES BACK ON THE RECORD - T2-3,
                # 24 Oct 2026. After the document, never before: a
                # generation that failed is not a statement about
                # who is on a tenancy.
                _save_second_tenant_back(
                    tenant_id, tenant_obj, additional_data)
                # PC-1, 28 Oct 2026 - and a Passport/ID or country the
                # record was missing, for either person.
                _save_identity_back(tenant_id, tenant_obj, additional_data)
                _save_greek_back(country, tenant_id, tenant_obj,
                                 property_obj, additional_data)

                # Create filename
                filename = f'lease_agreement_{property_obj.prop_name}_{tenant_obj.tenant_name}_{country}_{language}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.docx'
                filename = filename.replace(' ', '_').replace('/', '_')  # Clean filename

                # Return the generated document
                try:
                    response = FileResponse(
                        open(document_path, 'rb'),
                        as_attachment=True,
                        filename=filename
                    )
                    # messages.success(request, 'Lease agreement generated successfully!')
                    return response
                except Exception as e:
                    logger.error(f"Error returning file: {str(e)}")
                    messages.error(request, 'Error downloading the generated document.')
            else:
                messages.error(request, 'Error generating lease agreement. Please check the template file exists.')

        except Exception as e:
            logger.error(f"Error generating lease agreement: {str(e)}")
            messages.error(request, f'An error occurred while generating the lease agreement: {str(e)}')

    return render(request, 'generate_lease_agreement.html', context)


def _save_second_tenant_back(tenant_id, tenant_obj, additional_data):
    """Put the joint tenant typed into Generate onto the record. T2-3.

    HIS FOUR DECISIONS, 24 October, and every branch below is one of
    them:

      PREFILL AND SAVE BACK, so there is one place to type a joint
      tenant and it sticks. Before this round Generate asked for a
      second tenant in full and kept none of it - somebody typed one
      for every lease generated and the system forgot them the
      moment the .docx downloaded.

      ASK FIRST WHEN THE RECORD ALREADY HOLDS ONE AND THE DETAILS
      DIFFER. The page asks; second_tenant_save_back is the answer it
      got. An empty record is not a disagreement, so filling one
      needs no permission - the modal says so before the fact,
      because a message after the fact would never be seen: this view
      returns a FileResponse and the page never navigates.

      REMOVE NEVER DELETES. has_second_tenant false means the lease
      leaves them off - a renewal where only one person signs is an
      ordinary thing to want. Taking a jointly liable person OFF a
      tenancy is an Edit Tenant action. There is no path below that
      writes a blank name, and the suite proves it.

      AND A NEW TENANT HAS NO ROW. Generate builds leases for people
      who are not in the database; tenant_id arrives as the string
      new_tenant and the view makes a MockTenant. Creating a tenancy
      as a side effect of generating a document would be a far larger
      change than this round.

    .update() AND NOT .save(). save() runs full_clean() over the
    whole row, so an old tenancy with a pre-existing lease-date
    problem would make LEASE GENERATION fail over something with no
    bearing on the lease being generated. .update() skips clean(),
    which is why the Individual-only rule now lives in
    tenant.second_tenant_refusal() where this can ask it too.

    Returns the fields written, or None.
    """
    if tenant_id == 'new_tenant' or not getattr(tenant_obj, 'pk', None):
        return None

    # REMOVE NEVER DELETES.
    if not additional_data.get('has_second_tenant'):
        return None

    data = additional_data.get('second_tenant_data') or {}
    name = (data.get('tenant_name') or '').strip()
    if not name:
        return None

    # THE RULE, ASKED OF THE MODEL AND NOT RESTATED HERE.
    refusal = tenant.second_tenant_refusal(tenant_obj.tenant_type, True)
    if refusal:
        # NOT A MESSAGE, because this view returns a FileResponse and
        # the page never navigates - line 162 carries a commented-out
        # messages.success left by whoever found that before me. And
        # NOT a refusal of the document either: what may be typed into
        # a lease is not this round claim. The RECORD is.
        logger.warning(
            'T2-3: refused to save a joint tenant onto tenant %s - %s',
            tenant_obj.pk, refusal)
        return None

    stored = (tenant_obj.tenant_2_name or '').strip()
    if stored and not additional_data.get('second_tenant_save_back'):
        return None

    fields = {
        'tenant_2_name': name,
        'tenant_2_contact_number':
            (data.get('tenant_contact_number') or '').strip(),
        'tenant_2_email': (data.get('tenant_email') or '').strip(),
    }
    if all((getattr(tenant_obj, k) or '') == v for k, v in fields.items()):
        return None

    tenant.objects.filter(pk=tenant_obj.pk).update(**fields)
    return fields


def esign_refusal(country, tenant_id, superuser=True):
    """Why this lease cannot go to e-signing, or None - GE-1, 28 Oct 2026.

    His decision: existing tenants only, and "a warning for someone trying
    to do something different" - each refusal says why and what to do.
    The page disables the button for the same cases; this is the same rule
    where a hand-made POST meets it.
    """
    if not superuser:
        # The Send screen is superuser-only (ES-8); a lease built for it
        # that nobody here could open would be a dead end.
        return ('Sending a lease for e-signing is restricted to '
                'superusers. Use Download Word.')
    if tenant_id == 'new_tenant':
        return ('Send for e-signing needs the tenant on record - the signed '
                'lease is approved onto that record, and the signers come '
                'from it. Add the tenant first (Tenants > Add Tenant), then '
                'choose them here. To send this lease as it is, use Download '
                'Word.')
    if country == 'spain':
        return ('Spanish leases are not ready for e-signing yet - the '
                'template still has placeholders to finish. Use Download '
                'Word.')
    return None


def _prepare_for_esign(request, context, country, language, property_obj,
                       tenant_obj, tenant_id, additional_data):
    """Build both versions, keep them, and open the Send screen.

    The WORD version is the ordinary document, kept with the envelope (his
    "Absolutely"). The E-SIGNING version is the same lease with
    signed_electronically set and its signature block replaced, as a PDF.
    Nothing is sent from here: Create and sign on the Send screen makes the
    envelope, after the person has read what is attached.
    """
    from django.core.files.base import ContentFile
    from django.urls import reverse
    from ..services import lease_generated as LG

    word_path = generate_lease_document(country, language, property_obj,
                                        tenant_obj, additional_data)
    es_path = generate_lease_document(
        country, language, property_obj, tenant_obj,
        dict(additional_data, signed_electronically=True))
    try:
        if not (word_path and es_path):
            messages.error(request, 'The lease could not be generated. '
                                    'Please check the template exists.')
            return render(request, 'generate_lease_agreement.html', context)
        _save_second_tenant_back(tenant_id, tenant_obj, additional_data)
        _save_identity_back(tenant_id, tenant_obj, additional_data)
        _save_greek_back(country, tenant_id, tenant_obj, property_obj,
                         additional_data)
        try:
            LG.strip_signature_block(es_path, language)
            pdf = LG.docx_to_pdf(es_path)
        except (ValueError, LG.LeasePdfError) as exc:
            messages.error(request, str(exc))
            return render(request, 'generate_lease_agreement.html', context)

        stem = ('Lease agreement - %s - %s' % (
            property_obj.prop_name or 'property',
            tenant_obj.tenant_name or 'tenant')).replace('/', '-')
        gl = GeneratedLease(tenant=tenant_obj, country=country,
                            language=language, created_by=request.user,
                            page_count=LG.page_count(pdf))
        gl.pdf.save(stem + '.pdf', ContentFile(pdf), save=False)
        with open(word_path, 'rb') as fh:
            gl.docx.save(stem + '.docx', ContentFile(fh.read()), save=False)
        gl.save()
        return redirect('%s?tenant=%d&generated=%d' % (
            reverse('lease_signing_create'), tenant_obj.pk, gl.pk))
    finally:
        for pth in (word_path, es_path):
            if pth and os.path.exists(pth):
                try:
                    os.remove(pth)
                except OSError:
                    pass


def _save_greek_back(country, tenant_id, tenant_obj, property_obj,
                     additional_data):
    """Fill the blanks a Greek lease asked for - GL-1, 28 Oct 2026.

    The pop-up's Greek section shows what the tenant and the property
    already hold and asks for what they lack; what is typed goes back,
    BLANKS ONLY, as _save_identity_back does and for its reason - a value
    on the record is changed on the screen that owns it (Tenant Edit,
    Property Edit), not by a lease.

    The tenant's three only for an existing Individual; the flat's
    whenever there is a property. Returns {'tenant': {...}, 'prop': {...}}
    of what was written.
    """
    if country != 'greece':
        return None

    def clean(v, cap):
        return (v or '').strip()[:cap]

    out = {}
    if (tenant_id != 'new_tenant' and getattr(tenant_obj, 'pk', None)
            and (tenant_obj.tenant_type or 'Individual') == 'Individual'):
        row = tenant.objects.filter(pk=tenant_obj.pk).values(
            'tenant_father_name', 'tenant_afm', 'tenant_doy').first() or {}
        f = {}
        for col, key, cap in (('tenant_father_name', 'gr_father_name', 100),
                              ('tenant_afm', 'gr_afm', 20),
                              ('tenant_doy', 'gr_doy', 100)):
            typed = clean(additional_data.get(key), cap)
            if typed and not clean(row.get(col), cap):
                f[col] = typed
        if f:
            tenant.objects.filter(pk=tenant_obj.pk).update(**f)
            out['tenant'] = f
        # GL-3, 29 Oct 2026 - THE SECOND TENANT'S, onto the record only
        # when the record names the same second tenant as the lease (read
        # after _save_second_tenant_back, so one just saved counts).
        # Blanks only, as above.
        row2 = tenant.objects.filter(pk=tenant_obj.pk).values(
            'tenant_2_name', 'tenant_2_father_name', 'tenant_2_afm',
            'tenant_2_doy').first() or {}
        typed2 = clean((additional_data.get('second_tenant_data') or {})
                       .get('tenant_name'), 255)
        if (additional_data.get('has_second_tenant') and typed2
                and typed2 == clean(row2.get('tenant_2_name'), 255)):
            f2 = {}
            for col, key, cap in (
                    ('tenant_2_father_name', 'gr_2_father_name', 100),
                    ('tenant_2_afm', 'gr_2_afm', 20),
                    ('tenant_2_doy', 'gr_2_doy', 100)):
                typed = clean(additional_data.get(key), cap)
                if typed and not clean(row2.get(col), cap):
                    f2[col] = typed
            if f2:
                tenant.objects.filter(pk=tenant_obj.pk).update(**f2)
                out['tenant_2'] = f2
    if property_obj is not None and getattr(property_obj, 'pk', None):
        # GL-3, 29 Oct 2026 - a typed ΔΕΗ number fills a blank Electricity
        # Details; there is no ΔΕΗ column any more.
        row = props.objects.filter(pk=property_obj.pk).values(
            'prop_floor', 'prop_parking_space', 'prop_electricity').first() or {}
        f = {}
        for col, key, cap in (('prop_floor', 'gr_floor', 20),
                              ('prop_parking_space', 'gr_parking', 20),
                              ('prop_electricity', 'gr_deh', 255)):
            typed = clean(additional_data.get(key), cap)
            if typed and not clean(row.get(col), cap):
                f[col] = typed
        if f:
            props.objects.filter(pk=property_obj.pk).update(**f)
            out['prop'] = f
    return out or None


def greek_lease_terms(start, end):
    """The lease's length in the words a Greek lease uses - GL-1.

    Worked out from the dates, so the clause can never disagree with
    them (the template said "δύο (2) έτη" whatever the dates were).
    Returns (term, term_for_rent, next_period):
        2 years  -> 'δύο (2) έτη', 'τα πρώτα δύο (2) μισθωτικά έτη',
                    'το τρίτο μισθωτικό έτος'
        1 year   -> 'ένα (1) έτος', 'το πρώτο μισθωτικό έτος',
                    'το δεύτερο μισθωτικό έτος'
        18 months-> 'δεκαοκτώ (18) μήνες', 'τους πρώτους δεκαοκτώ (18)
                    μήνες', 'την περίοδο της παράτασης'
    """
    if not (start and end):
        return ('', '', 'την περίοδο της παράτασης')
    # Counted to the day AFTER the end: a lease 1 Jul - 30 Jun is twelve
    # months, and so is 15 Jul - 14 Jul.
    from datetime import timedelta as _td
    e = end + _td(days=1)
    months = (e.year - start.year) * 12 + (e.month - start.month)
    if e.day < start.day:
        months -= 1
    months = max(1, months)
    if months % 12 == 0:
        y = months // 12
        w = number_to_words_greek(y).lower()
        ordinals = {1: 'δεύτερο', 2: 'τρίτο', 3: 'τέταρτο', 4: 'πέμπτο',
                    5: 'έκτο'}
        nxt = ('το %s μισθωτικό έτος' % ordinals[y] if y in ordinals
               else 'την περίοδο της παράτασης')
        if y == 1:
            return ('ένα (1) έτος', 'το πρώτο μισθωτικό έτος', nxt)
        return ('%s (%d) έτη' % (w, y),
                'τα πρώτα %s (%d) μισθωτικά έτη' % (w, y), nxt)
    w = number_to_words_greek(months).lower()
    # μήνες is masculine: three and four change, one is "έναν μήνα".
    w = w.replace('τρία', 'τρεις').replace('τέσσερα', 'τέσσερις')
    if months == 1:
        return ('έναν (1) μήνα', 'τον πρώτο μήνα', 'την περίοδο της παράτασης')
    return ('%s (%d) μήνες' % (w, months),
            'τους πρώτους %s (%d) μήνες' % (w, months),
            'την περίοδο της παράτασης')


def _save_identity_back(tenant_id, tenant_obj, additional_data):
    """Fill the record's blank Passport/IDs and countries from Generate.

    PC-1, 28 Oct 2026, his decision: the pop-up shows what the record
    holds as text and asks only for what it lacks, and what is typed
    there goes back, so the next lease does not ask again.

    BLANKS ONLY, NEVER AN OVERWRITE. A value on the record was shown,
    not offered for editing; changing one is an Edit Tenant action, on
    the screen that owns the record - the same line T2-3 draws for the
    joint tenant's name.

    THE SECOND PERSON'S ONLY WHEN THEY ARE THE RECORD'S SECOND PERSON.
    Read after _save_second_tenant_back, so a joint tenant just saved
    counts; one the user chose to keep off the record (Cancel on the
    confirm) does not, and their passport is not pinned to somebody
    else's name.

    INDIVIDUALS ONLY, and never a new tenant (no row). .update(), for
    the reason _save_second_tenant_back gives. Returns the fields
    written, or None.
    """
    if tenant_id == 'new_tenant' or not getattr(tenant_obj, 'pk', None):
        return None
    if (tenant_obj.tenant_type or 'Individual') != 'Individual':
        return None
    row = tenant.objects.filter(pk=tenant_obj.pk).values(
        'tenant_id_number', 'tenant_id_country', 'tenant_2_name',
        'tenant_2_id_number', 'tenant_2_id_country').first()
    if not row:
        return None

    def clean(v):
        return (v or '').strip()[:100]

    fields = {}
    first = additional_data.get('existing_tenant_data') or {}
    for col, key, cap in (('tenant_id_number', 'tenant_passport_id', 50),
                          ('tenant_id_country', 'tenant_passport_country',
                           100)):
        typed = clean(first.get(key))[:cap]
        if typed and not clean(row[col]):
            fields[col] = typed

    second = additional_data.get('second_tenant_data') or {}
    if (additional_data.get('has_second_tenant')
            and clean(second.get('tenant_name'))
            and clean(second.get('tenant_name')) == clean(row['tenant_2_name'])):
        for col, key, cap in (('tenant_2_id_number', 'tenant_passport_id', 50),
                              ('tenant_2_id_country',
                               'tenant_passport_country', 100)):
            typed = clean(second.get(key))[:cap]
            if typed and not clean(row[col]):
                fields[col] = typed

    if not fields:
        return None
    tenant.objects.filter(pk=tenant_obj.pk).update(**fields)
    return fields


def get_ordinal_day(day):
    """Convert day number to ordinal (1st, 2nd, 3rd, etc.)"""
    day = int(day)
    if 10 <= day % 100 <= 20:
        suffix = 'th'
    else:
        suffix = {1: 'st', 2: 'nd', 3: 'rd'}.get(day % 10, 'th')
    return f"{day}{suffix}"


def number_to_words_greek(num):
    """Convert number to Greek words with proper capitalization"""
    if num == 0:
        return "Μηδέν"

    ones = ["", "Ένα", "Δύο", "Τρία", "Τέσσερα", "Πέντε", "Έξι", "Επτά", "Οκτώ", "Εννέα",
            "Δέκα", "Έντεκα", "Δώδεκα", "Δεκατρία", "Δεκατέσσερα", "Δεκαπέντε",
            "Δεκαέξι", "Δεκαεπτά", "Δεκαοκτώ", "Δεκαεννέα"]

    tens = ["", "", "Είκοσι", "Τριάντα", "Σαράντα", "Πενήντα", "Εξήντα", "Εβδομήντα", "Ογδόντα", "Ενενήντα"]

    hundreds = ["", "Εκατό", "Διακόσια", "Τριακόσια", "Τετρακόσια", "Πεντακόσια",
                "Εξακόσια", "Επτακόσια", "Οκτακόσια", "Εννιακόσια"]

    num = int(num)  # Remove decimals

    if num < 20:
        return ones[num]
    elif num < 100:
        return tens[num // 10] + ("" if num % 10 == 0 else " " + ones[num % 10])
    elif num < 1000:
        return hundreds[num // 100] + ("" if num % 100 == 0 else " " + number_to_words_greek(num % 100))
    elif num < 1000000:
        thousands = num // 1000
        remainder = num % 1000

        if thousands == 1:
            thousands_text = "Χίλια"
        elif thousands < 20:
            thousands_text = ones[thousands] + " Χιλιάδες"
        else:
            thousands_text = number_to_words_greek(thousands) + " Χιλιάδες"

        return thousands_text + ("" if remainder == 0 else " " + number_to_words_greek(remainder))
    else:
        return str(int(num))  # Fallback for very large numbers


def format_date_greek(date_obj):
    """Convert date object to Greek format with ordinal day and Greek month name"""
    if not date_obj:
        return 'N/A'

    # Greek month names (genitive case for dates)
    greek_months = {
        1: "Ιανουαρίου", 2: "Φεβρουαρίου", 3: "Μαρτίου", 4: "Απριλίου",
        5: "Μαΐου", 6: "Ιουνίου", 7: "Ιουλίου", 8: "Αυγούστου",
        9: "Σεπτεμβρίου", 10: "Οκτωβρίου", 11: "Νοεμβρίου", 12: "Δεκεμβρίου"
    }

    day = date_obj.day
    month = greek_months[date_obj.month]
    year = date_obj.year

    # Add Greek ordinal suffix to day
    ordinal_day = f"{day}η"

    return f"{ordinal_day} {month} {year}"


def translate_to_greek(text):
    """Translate common property and name terms to Greek"""
    if not text or text.strip() == '':
        return text

    # Complete translations dictionary
    translations = {
        # Common street types
        'Street': 'Οδός',
        'St': 'Οδός',
        'Avenue': 'Λεωφόρος',
        'Ave': 'Λεωφόρος',
        'Road': 'Δρόμος',
        'Rd': 'Δρόμος',
        'Lane': 'Δρομάκι',
        'Square': 'Πλατεία',
        'Plaza': 'Πλατεία',

        # Specific street names and areas
        'Eleftheroupoleos': 'Ελευθερουπόλεως',
        'Agias': 'Αγίας',
        'Annas': 'Άννας',
        'Dikaiosynis': 'Δικαιοσύνης',
        'Ionion': 'Ιόνιον',
        'Aristoteli': 'Αριστοτέλη',
        'Valaoriti': 'Βαλαωρίτη',
        'Pindarou': 'Πινδάρου',
        'Evagora': 'Ευαγόρα',
        'Palikaridi': 'Παλικαρίδη',
        'Agios': 'Άγιος',
        'Dometios': 'Δομέτιος',
        'Aristoteli Valaoriti': 'Αριστοτέλη Βαλαωρίτη',

        # Common area names in Cyprus
        'Nicosia': 'Λευκωσία',
        'Limassol': 'Λεμεσός',
        'Larnaca': 'Λάρνακα',
        'Paphos': 'Πάφος',
        'Famagusta': 'Αμμόχωστος',
        'Kyrenia': 'Κερύνεια',
        'Engomi': 'Έγκωμη',
        'Strovolos': 'Στρόβολος',
        'Lakatamia': 'Λακαταμια',
        'Latsia': 'Λατσιά',
        'Aglandjia': 'Αγλαντζιά',
        'Agia Thekla': 'Αγία Θέκλα',
        'Sotira': 'Σωτήρα',
        'Cyprus': 'Κύπρος',
        'Agios Dometios': 'Άγιος Δομέτιος',

        # Common building types
        'Flat': 'Διαμέρισμα',
        'Apartment': 'Διαμέρισμα',
        'House': 'Σπίτι',
        'Villa': 'Βίλα',
        'Villas': 'Βίλες',
        'Office': 'Γραφείο',
        'Building': 'Κτίριο',
        'Complex': 'Συγκρότημα',
        'Tower': 'Πύργος',
        'Center': 'Κέντρο',
        'Centre': 'Κέντρο',

        # FURNITURE AND APPLIANCES
        'Television': 'Τηλεόραση',
        'Televisions': 'Τηλεοράσεις',
        'TV': 'Τηλεόραση',
        'TVs': 'Τηλεοράσεις',
        'Washing Machine': 'Πλυντήριο',
        'Washing Machines': 'Πλυντήρια',
        'Dishwasher': 'Πλυντήριο Πιάτων',
        'Dishwashers': 'Πλυντήρια Πιάτων',
        'Oven': 'Φούρνος',
        'Ovens': 'Φούρνοι',
        'Stove': 'Ηλεκτρικές εστίες',
        'Stoves': 'Ηλεκτρικές εστίες',
        'Extractor Fan': 'Απορροφητήρας',
        'Extractor Fans': 'Απορροφητήρες',
        'Fridge Freezer': 'Ψυγειοκαταψύκτης',
        'Fridge Freezers': 'Ψυγειοκαταψύκτες',
        'Airconditioner': 'Κλιματιστικό',
        'Airconditioners': 'Κλιματιστικά',
        'Air Conditioner': 'Κλιματιστικό',
        'Air Conditioners': 'Κλιματιστικά',
        'Microwave': 'Φούρνος Μικροκυμάτων',
        'Microwaves': 'Φούρνοι Μικροκυμάτων',
        'Three Seater Couch': 'Τριθέσιος Καναπές',
        'Three Seater Couches': 'Τριθέσιοι Καναπέδες',
        'Two Seater Couch': 'Διθέσιος Καναπές',
        'Two Seater Couches': 'Διθέσιοι Καναπέδες',
        'Lounge Chair': 'Πολυθρόνα',
        'Lounge Chairs': 'Πολυθρόνες',
        'Coffee Tables': 'Τραπεζάκια Σαλονιού',
        'Coffee Table': 'Τραπεζάκι Σαλονιού',
        'Corner Tables': 'Γωνιακά Τραπέζια',
        'Corner Table': 'Γωνιακό Τραπέζι',
        'Standing Lamps': 'Φωτιστικά Δαπέδου',
        'Standing Lamp': 'Φωτιστικό Δαπέδου',
        'Table Lamps': 'Φωτιστικά Τραπεζιού',
        'Table Lamp': 'Φωτιστικό Τραπεζιού',
        'Dining Tables': 'Τραπεζαρίες',
        'Dining Table': 'Τραπεζαρία',
        'Dining Chairs': 'Καρέκλες Τραπεζαρίας',
        'Dining Chair': 'Καρέκλα Τραπεζαρίας',
        'Single Beds': 'Μονά Κρεβάτια',
        'Single Bed': 'Μονό Κρεβάτι',
        'Queen Beds': 'Διπλά Κρεβάτια',
        'Queen Bed': 'Διπλό Κρεβάτι',
        'Double Bed': 'Διπλό Κρεβάτι',
        'Double Beds': 'Διπλά Κρεβάτια',
        'Outside Tables': 'Εξωτερικά Τραπέζια',
        'Outside Table': 'Εξωτερικό Τραπέζι',
        'Outside Chairs': 'Εξωτερικές Καρέκλες',
        'Outside Chair': 'Εξωτερική Καρέκλα',
        'TV Table': 'Τραπέζι Tηλεόρασης',
        'TV Tables': 'Τραπέζια Tηλεόρασης',
        'Bed': 'Κρεβάτι',
        'Beds': 'Κρεβάτια',
        'Sofa': 'Καναπές',
        'Sofas': 'Καναπέδες',
        'Table': 'Τραπέζι',
        'Tables': 'Τραπέζια',
        'Chair': 'Καρέκλα',
        'Chairs': 'Καρέκλες',
        'Lamp': 'Λάμπα',
        'Lamps': 'Λάμπες',
        'Desk': 'Γραφείο',
        'Desks': 'Γραφεία',
        'Wardrobe': 'Ντουλάπα',
        'Wardrobes': 'Ντουλάπες',
        'Refrigerator': 'Ψυγείο',
        'Refrigerators': 'Ψυγεία',
        'Fridge': 'Ψυγείο',
        'Fridges': 'Ψυγεία',
        'Heater': 'Θερμάστρα',
        'Heaters': 'Θερμάστρες',
        'Curtain': 'Κουρτίνα',
        'Curtains': 'Κουρτίνες',
        'Mirror': 'Καθρέφτης',
        'Mirrors': 'Καθρέφτες',
        'Bookshelf': 'Βιβλιοθήκη',
        'Bookshelves': 'Βιβλιοθήκες',
        'AC': 'Κλιματιστικό',
        'ACs': 'Κλιματιστικά',
        'Bedside Table': 'Κομοδίνο',
        'Bedside Tables': 'Κομοδίνα',
        'Roller Blind': 'Ρολό',
        'Roller Blinds': 'Ρολά',
        'Stool': 'Σκαμπό',
        'Stools': 'Σκαμπό',

        # Keys - Complete singular and plural forms
        'Key': 'Κλειδί',
        'Keys': 'Κλειδιά',
        'Front Door': 'Κεντρική Πόρτα',
        'Front Door Key': 'Κλειδί Κεντρικής Πόρτας',
        'Front Door Keys': 'Κλειδιά Κεντρικής Πόρτας',
        'Main Door': 'Κεντρική Πόρτα',
        'Main Door Key': 'Κλειδί Κεντρικής Πόρτας',
        'Main Door Keys': 'Κλειδιά Κεντρικής Πόρτας',
        'Building Key': 'Κλειδί Κτιρίου',
        'Building Keys': 'Κλειδιά Κτιρίου',
        'Entrance': 'Είσοδος',
        'Entrance Key': 'Κλειδί Εισόδου',
        'Entrance Keys': 'Κλειδιά Εισόδου',
        'Mailbox': 'Γραμματοκιβώτιο',
        'Mailbox Key': 'Κλειδί Γραμματοκιβωτίου',
        'Mailbox Keys': 'Κλειδιά Γραμματοκιβωτίου',
        'Post Box Key': 'Κλειδί Γραμματοκιβωτίου',
        'Post Box Keys': 'Κλειδιά Γραμματοκιβωτίου',
        'Storeroom Key': 'Κλειδί Αποθήκης',
        'Storeroom Keys': 'Κλειδιά Αποθήκης',
        'Storage Key': 'Κλειδί Αποθήκης',
        'Storage Keys': 'Κλειδιά Αποθήκης',
        'Garage Key': 'Κλειδί Γκαράζ',
        'Garage Keys': 'Κλειδιά Γκαράζ',
        'Garage': 'Γκαράζ',
        'Storage': 'Αποθήκη',
        'Balcony Key': 'Κλειδί Μπαλκονιού',
        'Balcony Keys': 'Κλειδιά Μπαλκονιού',
        'Balcony': 'Μπαλκόνι',
        'Terrace Key': 'Κλειδί Βεράντας',
        'Terrace Keys': 'Κλειδιά Βεράντας',
        'Terrace': 'Βεράντα',

        # Common names - CORRECTED
        'Demetri': 'Δημήτρης',
        'Manias': 'Μανιάς',
        'Foti': 'Φώτι',  # CORRECTED - was Φώτης
        'Pitta': 'Πίττα',
        'George': 'Γεώργιος',
        'Maria': 'Μαρία',
        'Andreas': 'Ανδρέας',
        'Christina': 'Χριστίνα',
        'Kostas': 'Κώστας',
        'Nikos': 'Νίκος',

        # Company terms
        'Limited': 'Περιορισμένη',
        'Ltd': 'Περιορισμένη',
        'Company': 'Εταιρεία',
        'Co': 'Εταιρεία',
    }

    # Simple direct matching - no regex complications
    if text in translations:
        return translations[text]

    # Case insensitive fallback
    for eng, greek in translations.items():
        if text.lower() == eng.lower():
            return greek

    # Handle compound names and addresses by translating individual parts
    if ' ' in text:
        words = text.split()
        translated_words = []
        for word in words:
            # Clean punctuation
            clean_word = word.strip('.,;:!?()[]{}')
            punctuation = word[len(clean_word):]

            if clean_word in translations:
                translated_words.append(translations[clean_word] + punctuation)
            else:
                # Case insensitive check
                found = False
                for eng, greek in translations.items():
                    if clean_word.lower() == eng.lower():
                        translated_words.append(greek + punctuation)
                        found = True
                        break
                if not found:
                    translated_words.append(word)

        result = ' '.join(translated_words)
        if result != text:
            return result

    return text


def generate_lease_document(country, language, property_obj, tenant_obj, additional_data):
    """
    Generate the actual lease agreement document using Word templates
    """
    try:
        # Define template paths based on country and language
        template_mapping = {
            'cyprus': {
                'english': 'lease_templates/cyprus_english_lease_template.docx',
                'greek': 'lease_templates/cyprus_greek_lease_template.docx'
            },
            'greece': {
                'greek': 'lease_templates/greece_greek_lease_template.docx'
            },
            'spain': {
                'spanish': 'lease_templates/spain_spanish_lease_template.docx'
            }
        }

        # Get template path
        template_filename = template_mapping.get(country, {}).get(language)
        if not template_filename:
            logger.error(f"No template mapping found for country: {country}, language: {language}")
            return None

        template_path = os.path.join(settings.BASE_DIR, 'pages', 'templates', template_filename)

        # Check if template exists
        if not os.path.exists(template_path):
            logger.error(f"Template file not found: {template_path}")
            # Try fallback - create basic document
            return create_basic_lease_document(country, language, property_obj, tenant_obj, additional_data)

        # Load template
        doc = DocxTemplate(template_path)

        # Prepare data for template
        template_data = prepare_lease_template_data(
            country, language, property_obj, tenant_obj, additional_data
        )

        # Render document
        doc.render(template_data)

        # Save to temporary file
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.docx')
        doc.save(temp_file.name)

        # TWO TENANTS IN THE GREEK LEASE - GL-3, 29 Oct 2026. The template
        # is written for one; with a second tenant both are named and
        # every reference becomes plural. A template that has changed
        # shape stops here (ValueError) rather than send half of it.
        if (country == 'greece' and language == 'greek'
                and template_data.get('has_second_tenant')
                and (template_data.get('second_tenant_name') or '').strip()):
            from pages.services.greek_lease_plural import pluralise
            pluralise(temp_file.name, {
                'name': template_data['second_tenant_name'],
                'father_name': template_data.get('tenant_2_father_name'),
                'address': template_data.get('tenant_address'),
                'afm': template_data.get('tenant_2_afm'),
                'doy': template_data.get('tenant_2_doy'),
            }, template_data.get('tenant_name'))

        logger.info(f"Lease document generated successfully: {temp_file.name}")
        return temp_file.name

    except Exception as e:
        logger.error(f"Error in generate_lease_document: {str(e)}")
        return None


def prepare_lease_template_data(country, language, property_obj, tenant_obj, additional_data):
    """
    Prepare data dictionary for the lease agreement template using your models
    """
    # Get current date components
    current_date = datetime.now()

    # Helper function to convert numbers to words with proper capitalization
    def number_to_words(num):
        """Convert number to English words with proper capitalization"""
        if num == 0:
            return "Zero"

        ones = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
                "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
                "Seventeen", "Eighteen", "Nineteen"]

        tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]

        num = int(num)  # Remove decimals

        if num < 20:
            return ones[num]
        elif num < 100:
            return tens[num // 10] + ("" if num % 10 == 0 else " " + ones[num % 10])
        elif num < 1000:
            return ones[num // 100] + " Hundred" + ("" if num % 100 == 0 else " " + number_to_words(num % 100))
        elif num < 1000000:
            return number_to_words(num // 1000) + " Thousand" + ("" if num % 1000 == 0 else " " + number_to_words(num % 1000))
        else:
            return str(int(num))  # Fallback for very large numbers

    # Helper function to pluralize items
    def pluralize_item(item_name, count):
        """Add 's' to item names when count > 1"""
        if count > 1:
            # Handle special cases - check the last word only for compound items
            words = item_name.split()
            last_word = words[-1]

            if last_word.endswith('y') and len(last_word) > 1 and last_word[-2] not in 'aeiou':
                # Only change y to ies for words ending in consonant + y (like "Key" but not "Boy")
                words[-1] = last_word[:-1] + 'ies'
                return ' '.join(words)
            elif last_word.endswith(('s', 'sh', 'ch', 'x', 'z')):
                words[-1] = last_word + 'es'
                return ' '.join(words)
            else:
                words[-1] = last_word + 's'
                return ' '.join(words)
        return item_name

    # Get dates from additional_data or tenant object
    start_date_str = additional_data.get('start_date') or (
        tenant_obj.tenant_lease_start_date.strftime('%Y-%m-%d')
        if hasattr(tenant_obj, 'tenant_lease_start_date') and tenant_obj.tenant_lease_start_date else ''
    )
    end_date_str = additional_data.get('end_date') or (
        tenant_obj.tenant_lease_end_date.strftime('%Y-%m-%d')
        if hasattr(tenant_obj, 'tenant_lease_end_date') and tenant_obj.tenant_lease_end_date else ''
    )

    # Convert date strings to datetime objects
    start_date_obj = None
    end_date_obj = None
    duration_days = 0
    duration_months = 0

    try:
        if start_date_str:
            start_date_obj = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        if end_date_str:
            end_date_obj = datetime.strptime(end_date_str, '%Y-%m-%d').date()

        if start_date_obj and end_date_obj:
            duration_days = (end_date_obj - start_date_obj).days
            duration_months = max(1, round(duration_days / 30.44))  # More accurate month calculation
    except ValueError as e:
        logger.warning(f"Date parsing error: {str(e)}")

    # Get financial information - prefer additional_data over database (remove decimals)
    monthly_rent = int(float(additional_data.get('monthly_rent') or (
        tenant_obj.tenant_rent if hasattr(tenant_obj, 'tenant_rent') and tenant_obj.tenant_rent else 0
    )))
    security_deposit = int(float(additional_data.get('security_deposit') or (
        tenant_obj.tenant_deposit if hasattr(tenant_obj, 'tenant_deposit') and tenant_obj.tenant_deposit else 0
    )))
    communal_expenses = int(float(additional_data.get('communal_expenses', 0)))

    # Get extension information
    extension_period = int(additional_data.get('extension_period', 0))
    extension_date_str = additional_data.get('extension_date', '')
    extension_date_obj = None
    if extension_date_str:
        try:
            extension_date_obj = datetime.strptime(extension_date_str, '%Y-%m-%d').date()
        except ValueError:
            pass

    # Handle rental increase percentage (remove decimals if whole number)
    rental_increase = float(additional_data.get('rental_increase', 0))
    rental_increase_formatted = f"{int(rental_increase)}" if rental_increase == int(rental_increase) else f"{rental_increase}"

    # Get currency symbol based on country
    currency_symbols = {
        'cyprus': '€',
        'greece': '€',
        'spain': '€'
    }
    currency = currency_symbols.get(country, '€')

    # Build full property address
    address_parts = [
        property_obj.prop_address1,
        property_obj.prop_address2,
        property_obj.prop_suburb,
        property_obj.prop_city,
        property_obj.prop_province,
        property_obj.prop_country,
        property_obj.prop_pcode
    ]
    full_address = ', '.join([part for part in address_parts if part and part.strip()])

    # Get tenant information (handle both existing and new tenants)
    if additional_data.get('is_new_tenant') and additional_data.get('new_tenant_data'):
        new_tenant_data = additional_data['new_tenant_data']
        tenant_name = new_tenant_data.get('tenant_name', 'N/A')
        tenant_address = new_tenant_data.get('tenant_address', 'N/A')
        tenant_phone = new_tenant_data.get('tenant_contact_number', 'N/A')
        tenant_email = new_tenant_data.get('tenant_email', 'N/A')
        tenant_type = new_tenant_data.get('tenant_type', 'Individual')

        if tenant_type == 'Company':
            tenant_passport_id = 'N/A'
            tenant_passport_country = 'N/A'
            tenant_registration_number = new_tenant_data.get('tenant_registration_number', 'N/A')
            tenant_contact_person = new_tenant_data.get('tenant_contact_person', 'N/A')
        else:
            tenant_passport_id = new_tenant_data.get('tenant_passport_id', 'N/A')
            tenant_passport_country = new_tenant_data.get('tenant_passport_country', 'N/A')
            tenant_registration_number = 'N/A'
            tenant_contact_person = 'N/A'
    else:
        tenant_name = tenant_obj.tenant_name or 'N/A'
        # Use property address as tenant address for existing tenants
        tenant_address = full_address or 'N/A'
        tenant_phone = getattr(tenant_obj, 'tenant_contact_number', 'N/A') or 'N/A'
        tenant_email = getattr(tenant_obj, 'tenant_email', 'N/A') or 'N/A'
        tenant_type = getattr(tenant_obj, 'tenant_type', 'Individual') or 'Individual'
        tenant_contact_person = getattr(tenant_obj, 'tenant_contact_person', 'N/A') or 'N/A'

        # Get additional information for existing tenants from form data
        existing_tenant_data = additional_data.get('existing_tenant_data', {})
        if tenant_type == 'Company':
            tenant_passport_id = 'N/A'
            tenant_passport_country = 'N/A'
            tenant_registration_number = existing_tenant_data.get('tenant_registration_number', 'N/A')
        else:
            tenant_passport_id = existing_tenant_data.get('tenant_passport_id', 'N/A')
            tenant_passport_country = existing_tenant_data.get('tenant_passport_country', 'N/A')
            tenant_registration_number = 'N/A'

    # Second tenant information
    has_second_tenant = additional_data.get('has_second_tenant', False)
    second_tenant_data = additional_data.get('second_tenant_data', {})

    # Second tenant variables for template
    if has_second_tenant and second_tenant_data:
        second_tenant_name = second_tenant_data.get('tenant_name', 'N/A')
        second_tenant_passport_id = second_tenant_data.get('tenant_passport_id', 'N/A')
        second_tenant_passport_country = second_tenant_data.get('tenant_passport_country', 'N/A')
        second_tenant_address = second_tenant_data.get('tenant_address', 'N/A')
        second_tenant_contact_number = second_tenant_data.get('tenant_contact_number', 'N/A')
        second_tenant_email = second_tenant_data.get('tenant_email', 'N/A')
    else:
        second_tenant_name = ''
        second_tenant_passport_id = ''
        second_tenant_passport_country = ''
        second_tenant_address = ''
        second_tenant_contact_number = ''
        second_tenant_email = ''

    # Process furniture and appliances
    furniture_items = {}
    furniture_list = []
    furniture_list_greek = []
    for key, value in additional_data.items():
        if key.startswith('furniture_') and int(value or 0) > 0:
            count = int(value)
            item_name = key.replace('furniture_', '').replace('_', ' ').title()
            pluralized_name = pluralize_item(item_name, count)
            furniture_items[pluralized_name] = count
            furniture_list.append(f"{count} x {pluralized_name}")

            # Create Greek version - translate the pluralized name
            item_name_greek = translate_to_greek(pluralized_name)
            furniture_list_greek.append(f"{count} x {item_name_greek}")

    # Get fully furnished checkbox value
    fully_furnished = additional_data.get('fully_furnished') == 'true'

    # Get parking and storeroom checkbox values
    has_parking = additional_data.get('amenity_parking') == True  # Boolean, not string
    has_storeroom = additional_data.get('amenity_storeroom') == True  # Boolean, not string

    # Process keys
    keys_items = {}
    keys_list = []
    keys_list_greek = []
    for key, value in additional_data.items():
        if key.startswith('keys_') and int(value or 0) > 0:
            count = int(value)
            key_name = key.replace('keys_', '').replace('_', ' ').title() + ' Key'
            pluralized_key = pluralize_item(key_name, count)
            keys_items[pluralized_key] = count
            keys_list.append(f"{count} x {pluralized_key}")

            # Create Greek version - translate the pluralized key name
            key_name_greek = translate_to_greek(pluralized_key)
            keys_list_greek.append(f"{count} x {key_name_greek}")

    # FOR A GREEK LEASE, AND THE LANDLORD - GL-1, 28 Oct 2026. The pop-up's
    # Greek section wins; the record fills what it left blank.
    _co = CompanyDetails.current()

    def _gr(key, obj, attr):
        v = (additional_data.get(key) or '').strip()
        return v or (getattr(obj, attr, '') or '').strip()
    gr_father = _gr('gr_father_name', tenant_obj, 'tenant_father_name')
    gr_afm = _gr('gr_afm', tenant_obj, 'tenant_afm')
    gr_doy = _gr('gr_doy', tenant_obj, 'tenant_doy')
    # GL-3, 29 Oct 2026 - the second tenant's, from the pop-up or, when
    # the pop-up names the same second tenant as the record, the record.
    _same2 = (has_second_tenant and tenant_obj is not None
              and ((second_tenant_data or {}).get('tenant_name') or '')
              .strip() == (getattr(tenant_obj, 'tenant_2_name', '') or '')
              .strip())
    gr2_father = _gr('gr_2_father_name', tenant_obj if _same2 else None,
                     'tenant_2_father_name')
    gr2_afm = _gr('gr_2_afm', tenant_obj if _same2 else None, 'tenant_2_afm')
    gr2_doy = _gr('gr_2_doy', tenant_obj if _same2 else None, 'tenant_2_doy')
    gr_floor = _gr('gr_floor', property_obj, 'prop_floor')
    gr_parking = _gr('gr_parking', property_obj, 'prop_parking_space')
    # GL-3, 29 Oct 2026 - from Electricity Details, label stripped.
    gr_deh = _gr('gr_deh', property_obj, 'deh_number')
    _term, _term_rent, _next = greek_lease_terms(start_date_obj, end_date_obj)
    try:
        third_year_rent = int(float(additional_data.get('third_year_rent')
                                    or 0))
    except (TypeError, ValueError):
        third_year_rent = 0
    from datetime import timedelta as _td
    _third_start = (end_date_obj + _td(days=1)) if end_date_obj else None
    if (tenant_address in ('', 'N/A')
            and (additional_data.get('existing_tenant_data') or {})
            .get('tenant_address')):
        tenant_address = additional_data['existing_tenant_data']['tenant_address']

    # THE THOUSANDS SEPARATOR - GL-2, 28 Oct 2026, his decision: a Greek
    # lease writes €1.000, the Greek way; an English one keeps €1,000.
    def _n(v):
        s = f'{v:,}'
        return s.replace(',', '.') if language == 'greek' else s

    # THE ADDRESS IN GREEK - GL-2, 28 Oct 2026. For a Greek-language lease
    # the property's Greek address, when it has one, is where an existing
    # tenant lives (the tenant line reads "κάτοικος ...").
    if (language == 'greek' and not additional_data.get('is_new_tenant')
            and (getattr(property_obj, 'prop_address_greek', '') or '').strip()):
        tenant_address = property_obj.prop_address_greek.strip()

    # Prepare template data
    template_data = {
        # Current date components with ordinal day
        'today_day': get_ordinal_day(current_date.day),
        'today_month': current_date.strftime('%B'),
        'today_year': current_date.strftime('%Y'),
        'today_date': current_date.strftime('%B %d, %Y'),

        # Greek date formats
        'today_date_greek': format_date_greek(current_date.date()),
        'lease_start_date_greek': format_date_greek(start_date_obj) if start_date_obj else 'N/A',
        'lease_end_date_greek': format_date_greek(end_date_obj) if end_date_obj else 'N/A',

        # Document information
        'document_date': current_date.strftime('%B %d, %Y'),
        'document_id': f'LA-{current_date.strftime("%Y%m%d-%H%M%S")}',
        'country': country.title(),
        'language': language.title(),

        # Landlord information
        'landlord_name': additional_data.get('landlord_name') or _co.company_name,
        'landlord_contact_person': additional_data.get('landlord_contact_person') or _co.contact_person,
        'landlord_contact_person_greek': translate_to_greek(additional_data.get('landlord_contact_person') or _co.contact_person),
        'landlord_registration_number': additional_data.get('landlord_registration_number') or _co.registration_number,
        'landlord_phone': additional_data.get('landlord_phone') or _co.phone,
        'landlord_phone_number': additional_data.get('landlord_phone') or _co.phone,
        'landlord_email': additional_data.get('landlord_email') or _co.email,
        'landlord_address': additional_data.get('landlord_address') or _co.address,

        # Tenant information
        'tenant_name': tenant_name,
        'tenant_full_name': tenant_name,
        'tenant_passport_id': tenant_passport_id,
        'tenant_passport_country': tenant_passport_country,
        'tenant_address': tenant_address,
        'tenant_phone': tenant_phone,
        'tenant_email': tenant_email,
        'tenant_type': tenant_type,
        'tenant_registration_number': tenant_registration_number,
        'tenant_contact_person': tenant_contact_person,

        # Second tenant information
        'has_second_tenant': has_second_tenant,
        'second_tenant_name': second_tenant_name,
        'second_tenant_passport_id': second_tenant_passport_id,
        'second_tenant_passport_country': second_tenant_passport_country,
        'second_tenant_address': second_tenant_address,
        'second_tenant_contact_number': second_tenant_contact_number,
        'second_tenant_email': second_tenant_email,

        # Property information
        'property_name': property_obj.prop_name or 'N/A',
        'property_address': full_address or 'N/A',
        'property_address1': property_obj.prop_address1 or '',
        'property_address2': property_obj.prop_address2 or '',
        'property_suburb': property_obj.prop_suburb or '',
        'property_city': property_obj.prop_city or '',
        'property_province': property_obj.prop_province or '',
        'property_country': property_obj.prop_country or '',
        'property_pcode': property_obj.prop_pcode or '',
        'property_floor_area': property_obj.prop_floor_area or 'N/A',
        'property_year_built': property_obj.prop_year_built or 'N/A',

        # Property information - Greek translations
        'property_address1_greek': translate_to_greek(property_obj.prop_address1 or ''),
        'property_address2_greek': translate_to_greek(property_obj.prop_address2 or ''),
        'property_suburb_greek': translate_to_greek(property_obj.prop_suburb or ''),
        'property_city_greek': translate_to_greek(property_obj.prop_city or ''),
        'property_province_greek': translate_to_greek(property_obj.prop_province or ''),
        # HK-5, 29 Oct 2026 - THE PREMISES LINE OF THE CYPRUS GREEK LEASE,
        # built once. The template joined six parts with commas, so a blank
        # part printed ", ," ("Λευκωσία, , 2054"). The property's Address
        # (Greek), when filled, is written as typed - his wording, not a
        # word-by-word translation; otherwise the translated parts that
        # are not blank, then the post code.
        'property_address_line_greek': (
            (getattr(property_obj, 'prop_address_greek', '') or '').strip()
            or ', '.join(p for p in (
                translate_to_greek((v or '').strip()) for v in (
                    property_obj.prop_address1, property_obj.prop_address2,
                    property_obj.prop_suburb, property_obj.prop_city,
                    property_obj.prop_province))
                if p and p.strip())
            + (', ' + property_obj.prop_pcode.strip()
               if (property_obj.prop_pcode or '').strip() else '')),

        # Lease terms
        'lease_start_date': start_date_obj.strftime('%B %d, %Y') if start_date_obj else 'N/A',
        'lease_end_date': end_date_obj.strftime('%B %d, %Y') if end_date_obj else 'N/A',
        'lease_start_date_short': start_date_obj.strftime('%d/%m/%Y') if start_date_obj else 'N/A',
        'lease_end_date_short': end_date_obj.strftime('%d/%m/%Y') if end_date_obj else 'N/A',
        'duration_months': duration_months,
        'duration_months_words': number_to_words(duration_months),
        'duration_days': duration_days,

        # Financial terms - numbers (without decimals). RA88, 19 Dec 2026 -
        # rental_amount, communal_expenses and security_deposit were also set
        # here as raw numbers; the formatted values further down always won,
        # so those three lines did nothing and are gone. deposit_amount stays.
        'deposit_amount': security_deposit,

        # Financial terms - words (with proper capitalization)
        'rental_amount_words': number_to_words(monthly_rent),
        'communal_expenses_words': number_to_words(communal_expenses),
        'deposit_amount_words': number_to_words(security_deposit),

        # Greek financial terms in words
        'rental_amount_words_greek': number_to_words_greek(monthly_rent),
        'deposit_amount_words_greek': number_to_words_greek(security_deposit),
        'communal_expenses_words_greek': number_to_words_greek(communal_expenses),

        # Financial terms - with thousand separators (the template uses the raw numbers)
        'rental_amount': f'{_n(monthly_rent)}',
        'communal_expenses': f'{_n(communal_expenses)}',
        'security_deposit': f'{_n(security_deposit)}',

        # Additional formatted versions for compatibility
        'rental_amount_formatted': f'{currency}{_n(monthly_rent)}',
        'communal_expenses_formatted': f'{currency}{_n(communal_expenses)}',
        'deposit_amount_formatted': f'{currency}{_n(security_deposit)}',
        'security_deposit_formatted': f'{currency}{_n(security_deposit)}',
        'total_rent_formatted': f'{currency}{_n((monthly_rent * duration_months))}' if duration_months else f'{currency}0',
        'monthly_rent_formatted': f'{currency}{_n(monthly_rent)}',

        # Extension and increase terms
        'lease_extension_period': extension_period,
        'lease_extension_period_words': number_to_words(extension_period),
        'lease_extension_period_words_greek': number_to_words_greek(extension_period),
        'lease_extension_date': extension_date_obj.strftime('%B %d, %Y') if extension_date_obj else 'N/A',
        'lease_extension_date_greek': format_date_greek(extension_date_obj) if extension_date_obj else 'N/A',
        'percentage_rental_increase': rental_increase_formatted,

        # Currency
        'currency': currency,

        # Furniture and appliances (with proper pluralization and comma-separated lists)
        'furniture_items': furniture_items,
        'furniture_list': ', '.join(furniture_list) if furniture_list else 'None',
        'furniture_list_greek': ', '.join(furniture_list_greek) if furniture_list_greek else 'Κανένα',
        'fully_furnished': fully_furnished,

        # Parking and Storeroom
        'has_parking': has_parking,
        'has_storeroom': has_storeroom,

        # Keys (with proper pluralization and comma-separated lists)
        'keys_items': keys_items,
        'keys_list': ', '.join(keys_list) if keys_list else 'None',
        'keys_list_greek': ', '.join(keys_list_greek) if keys_list_greek else 'Κανένα',

        # Legacy fields for compatibility
        'start_date': start_date_obj.strftime('%B %d, %Y') if start_date_obj else 'N/A',
        'end_date': end_date_obj.strftime('%B %d, %Y') if end_date_obj else 'N/A',
        'monthly_rent': monthly_rent,

        # GL-1, 28 Oct 2026 - Alivente from Company Details; the pop-up
        # can still override a line for one document.
        'landlord_passport_number': _co.passport_number or '',
        'landlord_passport_issued': (_co.passport_issued.strftime('%d-%m-%Y')
                                     if _co.passport_issued else ''),
        'landlord_passport_expires': (_co.passport_expires.strftime('%d-%m-%Y')
                                      if _co.passport_expires else ''),

        # GL-1 - what the Greek lease names.
        'tenant_father_name': gr_father,
        'tenant_afm': gr_afm,
        'tenant_doy': gr_doy,
        # GL-3 - and the second tenant's.
        'tenant_2_father_name': gr2_father,
        'tenant_2_afm': gr2_afm,
        'tenant_2_doy': gr2_doy,
        'property_floor': gr_floor,
        'property_floor_greek': (gr_floor + 'ου') if gr_floor.isdigit()
                                else gr_floor,
        'property_parking_space': gr_parking,
        'property_deh_number': gr_deh,
        'lease_term_greek': _term,
        'lease_term_rent_greek': _term_rent,
        'next_period_greek': _next,
        'third_year_rent': f'{_n(third_year_rent)}' if third_year_rent else '',
        'third_year_rent_words_greek': (number_to_words_greek(third_year_rent)
                                        if third_year_rent else ''),
        'third_year_start_greek': (format_date_greek(_third_start)
                                   if _third_start else ''),
        # Release 35 sets this for the e-signing version.
        'signed_electronically': bool(additional_data.get(
            'signed_electronically')),

        # Generation metadata
        'generation_timestamp': current_date.strftime('%Y-%m-%d %H:%M:%S'),
    }

    return template_data


def create_basic_lease_document(country, language, property_obj, tenant_obj, additional_data):
    """
    Create a basic lease document when no template is available
    This is a fallback method for demonstration purposes
    """
    try:
        # Helper function to pluralize items (for fallback function)
        def pluralize_item(item_name, count):
            """Add 's' to item names when count > 1"""
            if count > 1:
                # Handle special cases
                if item_name.endswith('y'):
                    return item_name[:-1] + 'ies'  # e.g., "Key" -> "Keys"
                elif item_name.endswith(('s', 'sh', 'ch', 'x', 'z')):
                    return item_name + 'es'
                else:
                    return item_name + 's'
            return item_name

        # Create a new document
        document = Document()

        # Add title
        title = document.add_heading('LEASE AGREEMENT', 0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # Add subtitle
        subtitle = document.add_paragraph(f'{country.title()} - {language.title()}')
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER

        document.add_paragraph('')  # Empty line

        # Document info
        document.add_paragraph(f'Document ID: LA-{datetime.now().strftime("%Y%m%d-%H%M%S")}')
        document.add_paragraph(f'Generated: {datetime.now().strftime("%B %d, %Y")}')
        document.add_paragraph('')

        # Property information
        document.add_heading('Property Information', level=1)
        document.add_paragraph(f'Property Name: {property_obj.prop_name or "N/A"}')

        address_parts = [
            property_obj.prop_address1,
            property_obj.prop_address2,
            property_obj.prop_suburb,
            property_obj.prop_city,
            property_obj.prop_province,
            property_obj.prop_country,
            property_obj.prop_pcode
        ]
        full_address = ', '.join([part for part in address_parts if part])
        document.add_paragraph(f'Address: {full_address or "N/A"}')

        if property_obj.prop_floor_area:
            document.add_paragraph(f'Floor Area: {property_obj.prop_floor_area} m²')
        if property_obj.prop_year_built:
            document.add_paragraph(f'Year Built: {property_obj.prop_year_built}')

        document.add_paragraph('')

        # Tenant information
        document.add_heading('Tenant Information', level=1)
        if additional_data.get('is_new_tenant') and additional_data.get('new_tenant_data'):
            new_tenant_data = additional_data['new_tenant_data']
            document.add_paragraph(f'Tenant Name: {new_tenant_data.get("tenant_name", "N/A")}')
            document.add_paragraph(f'Passport/ID: {new_tenant_data.get("tenant_passport_id", "N/A")}')
            document.add_paragraph(f'Email: {new_tenant_data.get("tenant_email", "N/A")}')
            document.add_paragraph(f'Phone: {new_tenant_data.get("tenant_contact_number", "N/A")}')
            document.add_paragraph(f'Address: {new_tenant_data.get("tenant_address", "N/A")}')
        else:
            document.add_paragraph(f'Tenant Name: {tenant_obj.tenant_name or "N/A"}')
            document.add_paragraph(f'Email: {getattr(tenant_obj, "tenant_email", "N/A") or "N/A"}')
            document.add_paragraph(f'Phone: {getattr(tenant_obj, "tenant_contact_number", "N/A") or "N/A"}')

        document.add_paragraph('')

        # Lease terms
        document.add_heading('Lease Terms', level=1)

        # Get dates
        start_date = additional_data.get('start_date') or (
            tenant_obj.tenant_lease_start_date.strftime('%Y-%m-%d')
            if hasattr(tenant_obj, 'tenant_lease_start_date') and tenant_obj.tenant_lease_start_date else 'N/A'
        )
        end_date = additional_data.get('end_date') or (
            tenant_obj.tenant_lease_end_date.strftime('%Y-%m-%d')
            if hasattr(tenant_obj, 'tenant_lease_end_date') and tenant_obj.tenant_lease_end_date else 'N/A'
        )

        document.add_paragraph(f'Start Date: {start_date}')
        document.add_paragraph(f'End Date: {end_date}')

        # Financial terms (without decimals, with thousand separators)
        monthly_rent = int(float(additional_data.get('monthly_rent') or (
            tenant_obj.tenant_rent if hasattr(tenant_obj, 'tenant_rent') and tenant_obj.tenant_rent else 0
        )))
        security_deposit = int(float(additional_data.get('security_deposit') or (
            tenant_obj.tenant_deposit if hasattr(tenant_obj, 'tenant_deposit') and tenant_obj.tenant_deposit else 0
        )))
        communal_expenses = int(float(additional_data.get('communal_expenses', 0)))

        document.add_paragraph(f'Monthly Rent: €{monthly_rent:,}')
        document.add_paragraph(f'Security Deposit: €{security_deposit:,}')
        if communal_expenses > 0:
            document.add_paragraph(f'Communal Expenses: €{communal_expenses:,}')

        if hasattr(tenant_obj, 'tenant_levies') and tenant_obj.tenant_levies:
            document.add_paragraph(f'Levies: €{int(float(tenant_obj.tenant_levies)):,}')

        # Furniture and appliances (with pluralization)
        furniture_list = []
        for key, value in additional_data.items():
            if key.startswith('furniture_') and int(value or 0) > 0:
                count = int(value)
                item_name = key.replace('furniture_', '').replace('_', ' ').title()
                pluralized_name = pluralize_item(item_name, count)
                furniture_list.append(f"{count} x {pluralized_name}")

        if furniture_list:
            document.add_paragraph('')
            document.add_heading('Furniture and Appliances', level=1)
            document.add_paragraph(', '.join(furniture_list))

        # Keys (with pluralization)
        keys_list = []
        for key, value in additional_data.items():
            if key.startswith('keys_') and int(value or 0) > 0:
                count = int(value)
                key_name = key.replace('keys_', '').replace('_', ' ').title() + ' Key'
                pluralized_key = pluralize_item(key_name, count)
                keys_list.append(f"{count} x {pluralized_key}")

        if keys_list:
            document.add_paragraph('')
            document.add_heading('Keys Provided', level=1)
            document.add_paragraph(', '.join(keys_list))

        # Signatures
        document.add_paragraph('')
        document.add_heading('Signatures', level=1)
        document.add_paragraph('Landlord: _________________________    Date: _________')
        document.add_paragraph('Tenant: _________________________     Date: _________')

        # Save to temporary file
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.docx')
        document.save(temp_file.name)

        logger.info(f"Basic lease document created: {temp_file.name}")
        return temp_file.name

    except Exception as e:
        logger.error(f"Error creating basic lease document: {str(e)}")
        return None