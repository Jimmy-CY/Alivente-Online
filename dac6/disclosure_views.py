"""dac6.disclosure_views - RA64, 9 Dec 2026. DAC6 Disclosures.

    disclosure_list    /dac6/disclosures/
    disclosure_start   /dac6/disclosures/start/  (?based_on=<pk> pre-fills a follow-up)
    disclosure_detail  /dac6/disclosures/<pk>/   - workbook, checks, XML, status, IDs
    upload / remove workbook, download workbook
    generate XML, view / download XML
    mark submitted, record IDs, mark rejected, back to draft, delete

Permissions as CRS: can_access_crs to look, can_edit_crs to change.
"""
import io
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.files.base import ContentFile
from django.db.models import ProtectedError
from django.http import FileResponse, Http404, HttpResponse, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from crs.models import ReportingFI
from dac6.forms import Dac6DisclosureStartForm, Dac6RecordIdsForm, Dac6WorkbookUploadForm
from dac6.models import Dac6Disclosure
from dac6.services import parser, workbook, xml_builder, xml_validator

_ACCESS = permission_required('auth.can_access_crs', raise_exception=True)
_EDIT = permission_required('auth.can_edit_crs', raise_exception=True)


def _post_only(request):
    return None if request.method == "POST" else HttpResponseNotAllowed(["POST"])


def _parse(d):
    if not d.uploaded_excel:
        return None
    try:
        with d.uploaded_excel.open("rb") as fh:
            return parser.parse(io.BytesIO(fh.read()))
    except (FileNotFoundError, OSError):
        return None


@login_required
@_ACCESS
def disclosure_list(request):
    qs = Dac6Disclosure.objects.select_related("reporting_fi", "country_config")
    # RA66 - the CRS list's template and names: no status filter, as CRS.
    return render(request, "dac6/disclosure_list.html", {"submissions": qs})


@login_required
@_EDIT
def disclosure_start(request):
    if request.method == "POST":
        form = Dac6DisclosureStartForm(request.POST)
        if form.is_valid():
            c = form.cleaned_data
            cc = c["country_config"]
            d = Dac6Disclosure(
                reporting_fi=c["reporting_fi"], country_config=cc, sending_company_in=c["sending_company_in"],
                created_by=request.user, schema_version=cc.schema_version, kind=c["kind"],
                based_on=c.get("based_on"), arrangement_id=c["arrangement_id"], disclosure_id=c["disclosure_id"],
                trigger_date=c.get("trigger_date"),
                message_ref_id=xml_builder.message_ref_id(cc, c["sending_company_in"]))
            d.save()
            messages.success(request, f"Draft disclosure created - MessageRefID {d.message_ref_id}. "
                                      "Now upload the arrangement's workbook.")
            return redirect("dac6:disclosure_detail", pk=d.pk)
    else:
        initial = {}
        based = request.GET.get("based_on")
        if based and based.isdigit():
            b = Dac6Disclosure.objects.filter(pk=based).first()
            if b:
                initial = {"reporting_fi": b.reporting_fi_id, "country_config": b.country_config_id,
                           "kind": request.GET.get("kind") or "subsequent", "based_on": b.pk,
                           "arrangement_id": b.known_arrangement_id,
                           "disclosure_id": b.known_disclosure_id if request.GET.get("kind") == "correction" else ""}
        form = Dac6DisclosureStartForm(initial=initial)
    fi_tins = {str(fi.pk): {"name": fi.name, "ready": fi.address_is_split,
                            "tins": [i.in_value for i in fi.ins.all() if i.in_type == "TIN"]}
               for fi in ReportingFI.objects.filter(is_active=True).prefetch_related("ins")}
    based_ids = {str(b.pk): {"arr": b.known_arrangement_id, "dis": b.known_disclosure_id}
                 for b in form.fields["based_on"].queryset}
    return render(request, "dac6/disclosure_start.html", {
        "form": form, "title": "Start a DAC6 Disclosure",
        "fi_tins_json": json.dumps(fi_tins), "based_ids_json": json.dumps(based_ids),
        "selected_in": form.data.get("sending_company_in") if form.is_bound else ""})


@login_required
@_ACCESS
def disclosure_detail(request, pk):
    d = get_object_or_404(Dac6Disclosure.objects.select_related("reporting_fi", "country_config", "based_on"), pk=pk)
    parsed = _parse(d)
    xml_check = None
    if d.xml_file:
        try:
            with d.xml_file.open("rb") as fh:
                xml_check = xml_validator.validate(fh.read())
        except (FileNotFoundError, OSError):
            xml_check = None
    return render(request, "dac6/disclosure_detail.html", {
        "d": d, "parsed": parsed, "xml_check": xml_check,
        "upload_form": Dac6WorkbookUploadForm(),
        "ids_form": Dac6RecordIdsForm(initial={"arrangement_id": d.known_arrangement_id,
                                               "disclosure_id": d.known_disclosure_id}),
        "followed_by": d.followed_by.all(),
        # RA65 - the CRS/DAC8 layout: file sizes, and the Column Guide pop-up.
        "excel_size": _size(d.uploaded_excel), "xml_size": _size(d.xml_file),
        "column_guide": workbook.column_guide(),
        "cg_title": "DAC6 template v%s" % workbook.TEMPLATE_VERSION,
        "cg_blank_url": reverse("dac6:download_template"),
        "cg_sample_url": reverse("dac6:download_sample"),
    })


def _size(f):
    try:
        return f.size if f else None
    except (FileNotFoundError, OSError):
        return None


def _editable(request, d):
    if d.status != "draft":
        messages.error(request, "Only a draft can be changed - put it back to draft first.")
        return False
    return True


@login_required
@_EDIT
def disclosure_upload(request, pk):
    if (r := _post_only(request)):
        return r
    d = get_object_or_404(Dac6Disclosure, pk=pk)
    if not _editable(request, d):
        return redirect("dac6:disclosure_detail", pk=pk)
    form = Dac6WorkbookUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
        return redirect("dac6:disclosure_detail", pk=pk)
    f = form.cleaned_data["workbook"]
    data = f.read()
    p = parser.parse(io.BytesIO(data))
    if d.uploaded_excel:
        d.uploaded_excel.delete(save=False)
    if d.xml_file:
        d.xml_file.delete(save=False)
        d.xml_generated_at = None
    d.uploaded_excel.save(f.name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1], ContentFile(data), save=False)
    a = p.arrangement or {}
    d.arrangement_name = (a.get("name") or "")[:400]
    d.marketable = a.get("marketable") if a else None
    d.taxpayer_count = len(p.taxpayers)
    d.hallmarks = ", ".join(label for label, _c in p.hallmarks)[:200]
    d.warning = ""
    if d.based_on and d.based_on.marketable is not None and a and d.based_on.marketable != a.get("marketable"):
        d.warning = ("The disclosure this follows was %s; this workbook says %s. An arrangement can't change "
                     "between marketable and bespoke (EU rule BR_IMP_016)."
                     % ("marketable" if d.based_on.marketable else "bespoke",
                        "marketable" if a.get("marketable") else "bespoke"))
    d.save()
    if p.ok:
        messages.success(request, "Workbook uploaded - no problems found. Generate the XML next.")
    else:
        messages.error(request, f"Workbook uploaded with {len(p.errors)} problem(s) - see the list, fix the "
                                "workbook and upload it again.")
    return redirect("dac6:disclosure_detail", pk=pk)


@login_required
@_EDIT
def disclosure_remove_workbook(request, pk):
    if (r := _post_only(request)):
        return r
    d = get_object_or_404(Dac6Disclosure, pk=pk)
    if _editable(request, d):
        for f in (d.uploaded_excel, d.xml_file):
            if f:
                f.delete(save=False)
        d.xml_generated_at = None
        d.arrangement_name, d.hallmarks, d.taxpayer_count, d.marketable, d.warning = "", "", 0, None, ""
        d.save()
        messages.success(request, "Workbook and XML removed.")
    return redirect("dac6:disclosure_detail", pk=pk)


@login_required
@_ACCESS
def disclosure_workbook_download(request, pk):
    d = get_object_or_404(Dac6Disclosure, pk=pk)
    if not d.uploaded_excel:
        raise Http404
    return FileResponse(d.uploaded_excel.open("rb"), as_attachment=True,
                        filename=d.uploaded_excel.name.rsplit("/", 1)[-1])


@login_required
@_EDIT
def disclosure_generate_xml(request, pk):
    if (r := _post_only(request)):
        return r
    d = get_object_or_404(Dac6Disclosure.objects.select_related("reporting_fi", "country_config"), pk=pk)
    if not _editable(request, d):
        return redirect("dac6:disclosure_detail", pk=pk)
    p = _parse(d)
    if p is None:
        messages.error(request, "Upload the workbook first.")
        return redirect("dac6:disclosure_detail", pk=pk)
    if not p.ok:
        messages.error(request, "The workbook still has problems - fix them and upload it again.")
        return redirect("dac6:disclosure_detail", pk=pk)
    try:
        xml = xml_builder.build(d, p)
    except xml_builder.ProviderAddressMissing as ex:
        messages.error(request, str(ex))
        return redirect("dac6:disclosure_detail", pk=pk)
    check = xml_validator.validate(xml)
    if d.xml_file:
        d.xml_file.delete(save=False)
    d.xml_file.save(xml_builder.filename(d), ContentFile(xml), save=False)
    d.xml_generated_at = timezone.now()
    d.save()
    if check.is_valid:
        messages.success(request, "XML generated and valid against the DAC6 schema v4.04.")
    else:
        messages.error(request, f"XML generated but it has {len(check.errors)} schema error(s) - see below.")
    return redirect("dac6:disclosure_detail", pk=pk)


def _log(old, line):
    """RA66 - the notes log, as CRS/DAC8: one dated line per event."""
    stamp = timezone.localtime().strftime("%d %b %Y %H:%M")
    return ((old + "\n") if old else "") + f"{stamp} - {line}"[:2000]


def _xml_or_404(d):
    if not d.xml_file:
        raise Http404
    with d.xml_file.open("rb") as fh:
        return fh.read()


@login_required
@_ACCESS
def disclosure_xml_download(request, pk):
    d = get_object_or_404(Dac6Disclosure, pk=pk)
    resp = HttpResponse(_xml_or_404(d), content_type="application/xml")
    resp["Content-Disposition"] = 'attachment; filename="%s"' % d.xml_file.name.rsplit("/", 1)[-1]
    return resp


@login_required
@_ACCESS
def disclosure_xml_view(request, pk):
    d = get_object_or_404(Dac6Disclosure, pk=pk)
    return HttpResponse(_xml_or_404(d), content_type="text/plain; charset=utf-8")


@login_required
@_EDIT
def disclosure_mark_submitted(request, pk):
    if (r := _post_only(request)):
        return r
    d = get_object_or_404(Dac6Disclosure, pk=pk)
    if d.status != "draft" or not d.xml_file:
        messages.error(request, "Generate the XML on a draft first.")
    else:
        d.status, d.submitted_externally_at = "submitted_externally", timezone.now()
        note = (request.POST.get("notes") or "").strip()
        if note:
            d.notes = _log(d.notes, "Submitted: " + note)
        d.save()
        messages.success(request, "Marked as submitted. When the Tax Department emails the ArrangementID and "
                                  "DisclosureID, record them here.")
    return redirect("dac6:disclosure_detail", pk=pk)


@login_required
@_EDIT
def disclosure_record_ids(request, pk):
    if (r := _post_only(request)):
        return r
    d = get_object_or_404(Dac6Disclosure, pk=pk)
    if d.status not in ("submitted_externally", "ids_received"):
        messages.error(request, "Mark the disclosure as submitted first.")
        return redirect("dac6:disclosure_detail", pk=pk)
    form = Dac6RecordIdsForm(request.POST)
    if not form.is_valid():
        messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
        return redirect("dac6:disclosure_detail", pk=pk)
    c = form.cleaned_data
    if d.arrangement_id and c["arrangement_id"] != d.arrangement_id:
        messages.warning(request, f"The ArrangementID differs from the one this disclosure was filed under "
                                  f"({d.arrangement_id}) - check the email.")
    d.received_arrangement_id, d.received_disclosure_id = c["arrangement_id"], c["disclosure_id"]
    if (c["notes"] or "").strip():
        d.notes = _log(d.notes, "IDs: " + c["notes"].strip())
    d.status, d.ids_received_at = "ids_received", timezone.now()
    d.save()
    messages.success(request, "IDs recorded. Later disclosures and corrections on this arrangement will use them.")
    return redirect("dac6:disclosure_detail", pk=pk)


@login_required
@_EDIT
def disclosure_mark_rejected(request, pk):
    if (r := _post_only(request)):
        return r
    d = get_object_or_404(Dac6Disclosure, pk=pk)
    reason = (request.POST.get("notes") or "").strip()
    if d.status == "draft":
        messages.error(request, "A draft hasn't been submitted.")
    elif not reason:
        messages.error(request, "Give the rejection reason.")
    else:
        d.status = "rejected"
        d.notes = _log(d.notes, "Rejected: " + reason)
        d.save()
        messages.success(request, "Marked as rejected. Put it back to draft to fix it and submit again.")
    return redirect("dac6:disclosure_detail", pk=pk)


@login_required
@_EDIT
def disclosure_reopen(request, pk):
    if (r := _post_only(request)):
        return r
    d = get_object_or_404(Dac6Disclosure, pk=pk)
    if d.status in ("submitted_externally", "rejected"):
        d.status, d.submitted_externally_at = "draft", None
        d.save()
        messages.success(request, "Back to draft.")
    else:
        messages.error(request, "Only a submitted or rejected disclosure can go back to draft.")
    return redirect("dac6:disclosure_detail", pk=pk)


@login_required
@_EDIT
def disclosure_delete(request, pk):
    if (r := _post_only(request)):
        return r
    # RA65 - any status, as CRS and DAC8 (Demetri, 9 Dec): the record, its
    # workbook and its XML go; a disclosure that followed it keeps its IDs.
    d = get_object_or_404(Dac6Disclosure, pk=pk)
    label = d.arrangement_name or d.message_ref_id
    for f in (d.uploaded_excel, d.xml_file):
        if f:
            f.delete(save=False)
    try:
        d.delete()
    except ProtectedError:
        messages.error(request, "Other disclosures follow this one.")
        return redirect("dac6:disclosure_detail", pk=pk)
    messages.success(request, f"Disclosure '{label}' deleted.")
    return redirect("dac6:disclosure_list")
