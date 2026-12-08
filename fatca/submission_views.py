"""fatca.submission_views - RA53, 8 Dec 2026. FATCA Submissions.

A copy of crs/views/submission.py (generated from it, then FATCA's parts
written in): list, start, the draft page, upload / fix a cell / remove /
download the workbook, generate the XML, view and download it, close,
mark submitted / acknowledged / rejected, delete. Same permissions as CRS.

FATCA's differences:
    - Sending Company IN is the FI's GIIN; an FI without one cannot start.
    - One file, to the US. The Message Header is fixed, so there is no
      header Save.
    - The workbook is the FATCA one (fatca.services.parser), its Column
      Guide is FATCA's, and the XML is checked against the IRS FATCA XML
      Schema v2.0.1.
"""
import io
import json
import re
from collections import OrderedDict
from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponseNotAllowed, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from openpyxl import load_workbook

from crs.models import ReportingFI
from crs.services.parser import ParseResult, Error as ParseError
from crs.services.tokens import resolve_strict
from crs.services.validation_summary import summarise as summarise_validation
from fatca.forms import (FatcaSubmissionExcelUploadForm as SubmissionExcelUploadForm,
                         FatcaSubmissionHeaderForm as SubmissionHeaderForm,
                         FatcaSubmissionStartForm as SubmissionStartForm)
from fatca.models import FatcaSubmission as Submission, FatcaSubmissionXMLFile as SubmissionXMLFile
from fatca.services import parser, workbook, xml_builder
from fatca.services.xml_validator import VERSION as SCHEMA_VERSION, validate as validate_xml


# ===========================================================================
# List + Start
# ===========================================================================
@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def submission_list(request):
    """List all submissions, newest first."""
    submissions = (
        Submission.objects
        .select_related("reporting_fi", "country_config")
        .order_by("-created_at")
    )
    return render(request, "fatca/submission_list.html", {"submissions": submissions})


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def submission_start(request):
    """Create a new draft FATCA submission, sent under the FI's GIIN."""
    if request.method == "POST":
        form = SubmissionStartForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                fi_obj = form.cleaned_data["reporting_fi"]
                country = form.cleaned_data["country_config"]
                year = form.cleaned_data["year"]
                giin = form.cleaned_data["sending_company_in"]
                is_nil = form.cleaned_data["is_nil_return"]
                ref_id = resolve_strict(country.message_ref_id_template,
                                        {"GIIN": giin, "SENDING_FI_IN": giin, "YEAR": year,
                                         "TRANSMITTING_COUNTRY": fi_obj.res_country_code,
                                         "RECEIVING_COUNTRY": "US"})
                submission = Submission.objects.create(
                    reporting_fi=fi_obj, country_config=country, year=year,
                    sending_company_in=giin,
                    transmitting_country=fi_obj.res_country_code, receiving_country="US",
                    document_type="FATCA1", message_type="FATCA",
                    is_nil_return=is_nil, message_ref_id=ref_id,
                    status="draft", created_by=request.user)
            messages.success(request, f"Draft submission created. MessageRefID: {ref_id}")
            return redirect("fatca:submission_detail", pk=submission.pk)
    else:
        form = SubmissionStartForm()

    # The GIIN of each FI, for the Sending Company IN drop-down.
    fi_giins = {}
    for fi_obj in ReportingFI.objects.filter(is_active=True).prefetch_related("ins"):
        fi_giins[fi_obj.pk] = [{"value": i.in_value, "issued_by": i.issued_by}
                               for i in fi_obj.ins.all() if i.in_type == "GIIN"]
    current_year = datetime.now().year
    return render(request, "fatca/submission_start.html", {
        "form": form,
        "fi_tins_json": json.dumps(fi_giins),
        "year_choices": list(range(current_year, current_year - 6, -1)),
        "default_year": current_year - 1,
        "title": "Start Submission",
    })


# ===========================================================================
# Detail / workbench
# ===========================================================================
def _file_size_safe(file_field):
    """Return a FieldFile's size in bytes, or None if missing from storage."""
    if not file_field:
        return None
    try:
        return file_field.size
    except (OSError, ValueError):
        return None


def _row_to_account_label(accounts):
    """Map (sheet, row) -> a human label '{account#} — {holder}' for the
    account this row belongs to. Both the primary row and all CP rows of an
    account map to the same label, so errors on the parent and any continuation
    rows cluster together under one header."""
    mapping = {}
    for acct in accounts:
        if acct.holder_name:
            who = acct.holder_name
        else:
            who = f"{acct.holder_first_name or ''} {acct.holder_last_name or ''}".strip()
        label = f"{acct.account_number} — {who}" if who else acct.account_number
        mapping[(acct.sheet, acct.row_number)] = label
        for cp in acct.controlling_persons:
            mapping[(acct.sheet, cp.row_number)] = label
    return mapping


def _group_by_account(items, account_label_map, row_context):
    """Group errors/corrections. Successfully parsed rows cluster under their
    account label. Rows that failed to fully parse cluster by (sheet, row) with
    any identifying info the parser captured (Account #, holder/CP name)."""
    groups = OrderedDict()
    for item in items:
        account_label = account_label_map.get((item.sheet, item.row))
        if account_label:
            label = account_label
        elif item.row > 0:
            ctx = row_context.get((item.sheet, item.row), "")
            label = f"{item.sheet} Row {item.row}"
            if ctx:
                label = f"{label} — {ctx}"
        else:
            label = "Workbook"
        groups.setdefault(label, []).append(item)
    return list(groups.items())


def _error_is_fixable(e):
    """True if an error can be corrected with a single-cell value edit.
    Structural problems (holder-type rules, header mismatches, orphan CP
    rows, workbook-level failures) must be fixed in Excel instead."""
    if e.sheet not in ("Individual", "Organisation"):
        return False
    if e.row <= 3:
        return False
    if e.field in ("(header)", "Account Holder Type"):
        return False
    if not e.col or not e.col.isalpha():
        return False
    if e.field == "Account Number" and "no Account Number" in e.reason:
        return False
    return True


def _parse(submission, source):
    return parser.parse(source, reporting_year=submission.year,
                        placeholders=submission.country_config.placeholder_list)


def _accounts_line(accounts):
    ind = sum(1 for a in accounts if a.sheet == "Individual")
    org = [a for a in accounts if a.sheet == "Organisation"]
    by_type = OrderedDict()
    for t, _d in workbook.HOLDER_TYPES:
        n = sum(1 for a in org if a.holder_type == t)
        if n:
            by_type[t] = n
    owners = sum(len(a.controlling_persons) for a in org)
    codes = sum(1 for a in accounts if a.is_placeholder) + sum(
        1 for a in org for o in a.controlling_persons if o.is_placeholder)
    parts = [f"Individuals {ind}", f"Organisations {len(org)}"]
    if by_type:
        parts[-1] += " (" + ", ".join(f"{t} {n}" for t, n in by_type.items()) + ")"
    parts.append(f"substantial owners {owners}")
    if codes:
        parts.append(f"placeholder TIN codes {codes}")
    return " \u00b7 ".join(parts)


def _render_detail(request, submission, header_form=None, excel_form=None):
    """As CRS: re-parses the workbook and re-validates the XML on every view."""
    is_draft = submission.status == "draft"
    parse_result = None
    if submission.uploaded_excel:
        try:
            with submission.uploaded_excel.open("rb") as fh:
                parse_result = _parse(submission, fh)
        except FileNotFoundError:
            parse_result = ParseResult()
            parse_result.errors.append(ParseError("(file)", 0, "-", "(storage)", "",
                                                  "uploaded file is missing from storage"))
    xml_validations = []
    for xml_file in submission.xml_files.all():
        try:
            with xml_file.file.open("rb") as fh:
                result = validate_xml(fh.read())
        except FileNotFoundError:
            continue
        xml_validations.append({"receiving_country": xml_file.receiving_country,
                                "filename": xml_file.file.name.rsplit("/", 1)[-1],
                                "result": result, "schema": SCHEMA_VERSION})
    any_structural_errors = False
    vsum = None
    if parse_result:
        for e in parse_result.errors:
            e.fixable = _error_is_fixable(e)
        any_structural_errors = any(not e.fixable for e in parse_result.errors)
        vsum = summarise_validation(parse_result, [])
        vsum["accounts_line"] = _accounts_line(parse_result.accounts)
    labels = _row_to_account_label(parse_result.accounts) if parse_result else {}
    return render(request, "fatca/submission_detail.html", {
        "submission": submission,
        "header_form": header_form or SubmissionHeaderForm(instance=submission),
        "excel_form": excel_form or SubmissionExcelUploadForm(instance=submission),
        "is_draft": is_draft,
        "excel_size": _file_size_safe(submission.uploaded_excel),
        "excel_display_name": (submission.uploaded_excel.name.rsplit("/", 1)[-1]
                               if submission.uploaded_excel else None),
        "xml_validations": xml_validations,
        "xml_all_valid": bool(xml_validations) and all(v["result"].is_valid for v in xml_validations),
        "parse_result": parse_result,
        "error_groups": _group_by_account(parse_result.errors, labels, parse_result.row_context) if parse_result else [],
        "correction_groups": _group_by_account(parse_result.corrections, labels, parse_result.row_context) if parse_result else [],
        "any_structural_errors": any_structural_errors,
        "excluded": [],
        "vsum": vsum,
        "column_guide": workbook.column_guide(),
        "cg_title": "FATCA template v%s" % workbook.TEMPLATE_VERSION,
        "cg_blank_url": reverse("fatca:download_template"),
        "cg_sample_url": reverse("fatca:download_sample"),
        "deadline": submission.country_config.deadline_for(submission.year),
    })


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def submission_detail(request, pk):
    """Draft workbench / read-only post-close detail page."""
    submission = get_object_or_404(
        Submission.objects.select_related("reporting_fi", "country_config"),
        pk=pk,
    )
    return _render_detail(request, submission)


# ===========================================================================
# Excel upload / replace / remove / download
# ===========================================================================
@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def submission_upload_excel(request, pk):
    """Upload (or replace) the customer-data Excel for a draft submission."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    submission = get_object_or_404(Submission, pk=pk)
    if submission.status != "draft":
        messages.error(
            request,
            f"Only draft submissions can accept Excel uploads "
            f"(current status: {submission.get_status_display()})."
        )
        return redirect("fatca:submission_detail", pk=pk)

    # Capture the existing storage path (if any) so we can purge it after
    # the form save points uploaded_excel at the new file.
    old_path = submission.uploaded_excel.name if submission.uploaded_excel else None

    form = SubmissionExcelUploadForm(request.POST, request.FILES, instance=submission)
    if form.is_valid():
        form.save()
        if old_path and old_path != submission.uploaded_excel.name:
            try:
                submission.uploaded_excel.storage.delete(old_path)
            except Exception:
                pass  # File may already be gone; tolerate.
        # Any previously-generated XML is now stale (built from the old Excel).
        # Purge all generated XML files so the user is forced to regenerate
        # from the new data.
        had_files = submission.xml_files.exists()
        for xml_file in submission.xml_files.all():
            try:
                xml_file.file.delete(save=False)
            except Exception:
                pass
            xml_file.delete()
        if had_files:
            submission.xml_generated_at = None
            submission.save(update_fields=["xml_generated_at", "updated_at"])
        filename = submission.uploaded_excel.name.rsplit("/", 1)[-1]
        messages.success(request, f"Excel '{filename}' uploaded.")
    else:
        for error_list in form.errors.values():
            messages.error(request, " ".join(error_list))

    return redirect("fatca:submission_detail", pk=pk)


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def submission_remove_excel(request, pk):
    """Clear the uploaded Excel from a draft submission."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    submission = get_object_or_404(Submission, pk=pk)
    if submission.status != "draft":
        messages.error(
            request,
            f"Only draft submissions can have files removed "
            f"(current status: {submission.get_status_display()})."
        )
        return redirect("fatca:submission_detail", pk=pk)

    if submission.uploaded_excel:
        try:
            submission.uploaded_excel.delete(save=False)
        except Exception:
            pass
        submission.uploaded_excel = None
        # Drop the generated XML too — it corresponded to the Excel we just
        # removed and is now meaningless.
        update_fields = ["uploaded_excel", "updated_at"]
        if submission.xml_files.exists():
            for xml_file in submission.xml_files.all():
                try:
                    xml_file.file.delete(save=False)
                except Exception:
                    pass
                xml_file.delete()
            submission.xml_generated_at = None
            update_fields += ["xml_generated_at"]
        submission.save(update_fields=update_fields)
        messages.success(request, "Excel file removed.")
    return redirect("fatca:submission_detail", pk=pk)


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def submission_excel_download(request, pk):
    """Authenticated download of the uploaded Excel."""
    submission = get_object_or_404(Submission, pk=pk)
    if not submission.uploaded_excel:
        raise Http404("No file uploaded.")
    filename = submission.uploaded_excel.name.rsplit("/", 1)[-1]
    return FileResponse(
        submission.uploaded_excel.open("rb"),
        as_attachment=True,
        filename=filename,
    )


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def submission_fix_cell(request, pk):
    """POST: apply a single-cell value fix to the uploaded workbook.

    Reads the workbook through the storage API (works on local and remote
    storage), writes one cell, saves it back, and purges any now-stale
    generated XML. Re-parse-on-render then reflects the fix. Scoped to
    single-cell value fixes; structural errors are corrected in Excel."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    submission = get_object_or_404(Submission, pk=pk)

    if submission.status != "draft":
        messages.error(request, "Only draft submissions can be edited.")
        return redirect("fatca:submission_detail", pk=pk)
    if submission.is_nil_return or not submission.uploaded_excel:
        messages.error(request, "No uploaded workbook to edit.")
        return redirect("fatca:submission_detail", pk=pk)

    sheet = (request.POST.get("sheet") or "").strip()
    cell  = (request.POST.get("cell") or "").strip().upper()
    value = (request.POST.get("value") or "").strip()

    if sheet not in ("Individual", "Organisation"):
        messages.error(request, "Invalid sheet reference.")
        return redirect("fatca:submission_detail", pk=pk)

    m = re.fullmatch(r"([A-Z]{1,3})([0-9]+)", cell)
    if not m:
        messages.error(request, "Invalid cell reference.")
        return redirect("fatca:submission_detail", pk=pk)
    col_letters, row_num = m.group(1), int(m.group(2))
    if row_num <= 3:
        messages.error(request, "Header rows cannot be edited here.")
        return redirect("fatca:submission_detail", pk=pk)

    # Read -> modify -> write back through the storage API (storage-agnostic).
    try:
        with submission.uploaded_excel.open("rb") as fh:
            data = fh.read()
        wb = load_workbook(io.BytesIO(data))
        if sheet not in wb.sheetnames:
            messages.error(request, f"Sheet '{sheet}' not found in the workbook.")
            return redirect("fatca:submission_detail", pk=pk)
        ws = wb[sheet]
        target = ws[f"{col_letters}{row_num}"]
        target.value = value or None
        # Force text so a fixed code/date isn't re-coerced by Excel on open.
        target.number_format = "@"
        out = io.BytesIO()
        wb.save(out)
        out.seek(0)
    except Exception as exc:
        messages.error(request, f"Could not apply fix: {exc}")
        return redirect("fatca:submission_detail", pk=pk)

    old_name = submission.uploaded_excel.name
    base_name = old_name.rsplit("/", 1)[-1]
    submission.uploaded_excel.save(base_name, ContentFile(out.read()), save=False)
    submission.save(update_fields=["uploaded_excel", "updated_at"])
    if old_name and old_name != submission.uploaded_excel.name:
        try:
            submission.uploaded_excel.storage.delete(old_name)
        except Exception:
            pass

    # A cell change invalidates any previously-generated XML — purge it.
    if submission.xml_files.exists():
        for xf in submission.xml_files.all():
            try:
                xf.file.delete(save=False)
            except Exception:
                pass
            xf.delete()
        submission.xml_generated_at = None
        submission.save(update_fields=["xml_generated_at", "updated_at"])

    messages.success(
        request,
        f"{sheet} {col_letters}{row_num} updated"
        + (f" to '{value}'." if value else " (cleared).")
    )
    return redirect("fatca:submission_detail", pk=pk)


# ===========================================================================
# Delete
# ===========================================================================
@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def submission_delete(request, pk):
    """Delete a submission of any status. POST-only.

    Drafts: cleans up uploaded Excel and any generated XML files from storage.
    Post-draft states: the close lifecycle has already purged Excel + XML,
    but we still iterate xml_files defensively in case storage drift left
    orphan blobs. The DB row (and any FK'd xml_files records) cascade-delete."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    submission   = get_object_or_404(Submission, pk=pk)
    ref_id       = submission.message_ref_id
    status_label = submission.get_status_display()

    # Clean up uploaded Excel from storage if any (drafts)
    if submission.uploaded_excel:
        try:
            submission.uploaded_excel.delete(save=False)
        except Exception:
            pass

    # Clean up any generated XML files from storage (drafts; defensive for others)
    for xml_file in submission.xml_files.all():
        if xml_file.file:
            try:
                xml_file.file.delete(save=False)
            except Exception:
                pass

    submission.delete()
    messages.success(
        request,
        f"Submission '{ref_id}' ({status_label}) deleted."
    )
    return redirect("fatca:submission_list")


# ===========================================================================
# XML generation + download
# ===========================================================================
@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def submission_generate_xml(request, pk):
    """POST: (re)build the FATCA file - one file, to the US."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    submission = get_object_or_404(Submission, pk=pk)
    if submission.status != "draft":
        messages.error(request, "Cannot regenerate XML — submission is not in draft state.")
        return redirect("fatca:submission_detail", pk=pk)
    if submission.is_nil_return:
        try:
            xml_bytes = xml_builder.build_nil(submission)
        except Exception as exc:                                        # noqa: BLE001
            messages.error(request, f"XML build failed: {exc}")
            return redirect("fatca:submission_detail", pk=pk)
    else:
        if not submission.uploaded_excel:
            messages.error(request, "Upload an Excel file first.")
            return redirect("fatca:submission_detail", pk=pk)
        try:
            with submission.uploaded_excel.open("rb") as fh:
                parse_result = _parse(submission, fh)
        except Exception as exc:                                        # noqa: BLE001
            messages.error(request, f"Parse failed: {exc}")
            return redirect("fatca:submission_detail", pk=pk)
        if not parse_result.is_valid:
            messages.error(request, f"Cannot generate XML — the workbook has "
                                    f"{len(parse_result.errors)} error(s). Fix them and retry.")
            return redirect("fatca:submission_detail", pk=pk)
        if not parse_result.accounts:
            messages.error(request, "No accounts in the workbook — nothing to report. "
                                    "If the FI has no US accounts, start a nil report instead.")
            return redirect("fatca:submission_detail", pk=pk)
        try:
            xml_bytes = xml_builder.build(submission, parse_result)
        except Exception as exc:                                        # noqa: BLE001
            messages.error(request, f"XML build failed: {exc}")
            return redirect("fatca:submission_detail", pk=pk)

    for existing in submission.xml_files.all():
        try:
            existing.file.delete(save=False)
        except Exception:                                               # noqa: BLE001
            pass
        existing.delete()
    xml_file = SubmissionXMLFile(submission=submission, receiving_country="US",
                                 size=len(xml_bytes),
                                 account_count=xml_bytes.count(b"<ftc:AccountReport>"))
    xml_file.file.save(xml_builder.filename(submission), ContentFile(xml_bytes), save=False)
    xml_file.save()
    submission.xml_generated_at = timezone.now()
    submission.schema_version = SCHEMA_VERSION
    submission.save(update_fields=["xml_generated_at", "schema_version", "updated_at"])
    messages.success(request, f"Generated the FATCA file ({xml_file.account_count} account "
                              f"report{'s' if xml_file.account_count != 1 else ''}).")
    return redirect("fatca:submission_detail", pk=pk)


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def submission_xml_file_download(request, pk, xml_file_id):
    """Authenticated download of one specific XML file by primary key.
    Validates the file belongs to the supplied submission to prevent
    cross-submission leakage via URL guessing."""
    submission = get_object_or_404(Submission, pk=pk)
    xml_file = get_object_or_404(
        SubmissionXMLFile, pk=xml_file_id, submission=submission,
    )
    filename = xml_file.file.name.rsplit("/", 1)[-1]
    return FileResponse(
        xml_file.file.open("rb"),
        as_attachment=True,
        filename=filename,
        content_type="application/xml",
    )


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def submission_xml_file_view(request, pk, xml_file_id):
    """Return the XML file's content inline (not as attachment) so it can
    be fetched via JS and displayed in the modal viewer without forcing
    a download. Same auth gates as the download view."""
    submission = get_object_or_404(Submission, pk=pk)
    xml_file = get_object_or_404(
        SubmissionXMLFile, pk=xml_file_id, submission=submission,
    )
    try:
        with xml_file.file.open("rb") as fh:
            content = fh.read()
    except FileNotFoundError:
        return HttpResponse("File not found in storage.", status=404)
    return HttpResponse(content, content_type="application/xml; charset=utf-8")


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def submission_xml_files_download_all(request, pk):
    """Stream all XML files for a submission as a single ZIP archive.
    Useful for split-by-residence submissions that fan out to many files —
    one click instead of N. Missing files (storage drift) are silently
    skipped rather than aborting the whole archive."""
    import io
    import zipfile

    submission = get_object_or_404(Submission, pk=pk)
    xml_files = list(submission.xml_files.all())
    if not xml_files:
        messages.error(request, "No XML files to download.")
        return redirect("fatca:submission_detail", pk=pk)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for xml_file in xml_files:
            filename = xml_file.file.name.rsplit("/", 1)[-1]
            try:
                with xml_file.file.open("rb") as fh:
                    zf.writestr(filename, fh.read())
            except FileNotFoundError:
                continue
    buf.seek(0)

    zip_name = f"{submission.sending_company_in}_{submission.year}_xml_files.zip"
    return FileResponse(
        buf,
        as_attachment=True,
        filename=zip_name,
        content_type="application/zip",
    )


# ===========================================================================
# Lifecycle transitions
# ===========================================================================
def _append_note(submission, label, text):
    """Append a labelled note to acknowledgement_notes. Skips silently if
    text is empty. Format: '[Label] free text', blank-line separated."""
    text = (text or "").strip()
    if not text:
        return
    entry = f"[{label}] {text}"
    if submission.acknowledgement_notes:
        submission.acknowledgement_notes = (
            submission.acknowledgement_notes + "\n\n" + entry
        )
    else:
        submission.acknowledgement_notes = entry


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def submission_close(request, pk):
    """Close a draft: validate the generated XML one last time, purge the
    transient uploaded Excel, freeze the XML, transition to 'closed'.
    Gated on XSD validity — the whole point of closing is to lock in a
    submittable file, so we re-validate at close time rather than trusting
    the cached banner state in the UI."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    submission = get_object_or_404(Submission, pk=pk)

    if submission.status != "draft":
        messages.error(
            request,
            f"Only draft submissions can be closed "
            f"(current status: {submission.get_status_display()})."
        )
        return redirect("fatca:submission_detail", pk=pk)

    # Re-validate every generated file at close time — don't trust the
    # cached banner. Any single file failing blocks the close.
    xml_files = list(submission.xml_files.all())
    if not xml_files:
        messages.error(request, "No generated XML to close. Generate XML first.")
        return redirect("fatca:submission_detail", pk=pk)

    for xml_file in xml_files:
        try:
            with xml_file.file.open("rb") as fh:
                validation = validate_xml(fh.read())
        except FileNotFoundError:
            messages.error(
                request,
                f"Generated XML for {xml_file.receiving_country} is missing "
                f"from storage. Regenerate first."
            )
            return redirect("fatca:submission_detail", pk=pk)

        if not validation.is_valid:
            messages.error(
                request,
                f"Cannot close — XML for {xml_file.receiving_country} failed "
                f"XSD validation ({len(validation.errors)} error"
                f"{'s' if len(validation.errors) != 1 else ''}). Regenerate "
                f"from a clean Excel and try again."
            )
            return redirect("fatca:submission_detail", pk=pk)

    # Purge BOTH the transient Excel AND the generated XML at close. Both
    # contain PII (account holders, TINs, balances, CPs) and the user has
    # the XML they need locally by this point. Submission metadata, lifecycle
    # timestamps, and notes persist — the data payload does not.
    if submission.uploaded_excel:
        try:
            submission.uploaded_excel.delete(save=False)
        except Exception:
            pass
    submission.uploaded_excel = None

    # Purge all generated XML files (one for combined, N for split). Each
    # SubmissionXMLFile carries its own storage file; delete both the file
    # and the row.
    for xml_file in submission.xml_files.all():
        try:
            xml_file.file.delete(save=False)
        except Exception:
            pass
        xml_file.delete()

    submission.status = "closed"
    submission.closed_at = timezone.now()
    submission.save(update_fields=[
        "status", "closed_at", "uploaded_excel", "updated_at",
    ])

    messages.success(
        request,
        "Submission closed. Excel and XML both purged; submission record retains "
        "metadata and lifecycle history only."
    )
    return redirect("fatca:submission_detail", pk=pk)


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def submission_mark_submitted(request, pk):
    """Stamp a closed submission as filed with the tax authority externally.
    Optional free-text notes (reference number, portal receipt, etc.)
    appended to acknowledgement_notes with a [Submitted] tag."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    submission = get_object_or_404(Submission, pk=pk)
    if submission.status != "closed":
        messages.error(
            request,
            f"Can only mark as submitted from Closed state "
            f"(current status: {submission.get_status_display()})."
        )
        return redirect("fatca:submission_detail", pk=pk)

    submission.status = "submitted_externally"
    submission.submitted_externally_at = timezone.now()
    _append_note(submission, "Submitted", request.POST.get("notes"))
    submission.save(update_fields=[
        "status", "submitted_externally_at", "acknowledgement_notes", "updated_at",
    ])
    messages.success(request, "Marked as submitted externally.")
    return redirect("fatca:submission_detail", pk=pk)


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def submission_mark_acknowledged(request, pk):
    """Stamp a submitted_externally submission as acknowledged by the
    tax authority. Optional notes appended with [Acknowledged] tag.
    Terminal state — no further transitions."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    submission = get_object_or_404(Submission, pk=pk)
    if submission.status != "submitted_externally":
        messages.error(
            request,
            f"Can only mark as acknowledged from Submitted Externally state "
            f"(current status: {submission.get_status_display()})."
        )
        return redirect("fatca:submission_detail", pk=pk)

    submission.status = "acknowledged"
    submission.acknowledged_at = timezone.now()
    _append_note(submission, "Acknowledged", request.POST.get("notes"))
    submission.save(update_fields=[
        "status", "acknowledged_at", "acknowledgement_notes", "updated_at",
    ])
    messages.success(request, "Marked as acknowledged.")
    return redirect("fatca:submission_detail", pk=pk)


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def submission_mark_rejected(request, pk):
    """Stamp a submitted_externally submission as rejected by the tax
    authority. Rejection reason notes are REQUIRED (we want a record of
    why). Terminal state — no further transitions; user creates a fresh
    draft to retry."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    submission = get_object_or_404(Submission, pk=pk)
    if submission.status != "submitted_externally":
        messages.error(
            request,
            f"Can only mark as rejected from Submitted Externally state "
            f"(current status: {submission.get_status_display()})."
        )
        return redirect("fatca:submission_detail", pk=pk)

    reason = (request.POST.get("notes") or "").strip()
    if not reason:
        messages.error(request, "A rejection reason is required.")
        return redirect("fatca:submission_detail", pk=pk)

    submission.status = "rejected"
    submission.acknowledged_at = timezone.now()
    _append_note(submission, "Rejected", reason)
    submission.save(update_fields=[
        "status", "acknowledged_at", "acknowledgement_notes", "updated_at",
    ])
    messages.success(request, "Marked as rejected.")
    return redirect("fatca:submission_detail", pk=pk)