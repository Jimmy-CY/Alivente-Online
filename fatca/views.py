"""fatca.views - RA51, 8 Dec 2026. The CRS views (crs/views/main.py and
config.py), pointed at FATCA. Same permissions as CRS: can_access_crs to
look, can_edit_crs to change - FATCA is the same compliance work.

    index          - /fatca/ - the four tiles (Submissions comes in
                     RA53-RA54). RA52: the Workbooks tile opens.
    country_list   - /fatca/countries/
    country_add    - /fatca/countries/add/
    country_edit   - /fatca/countries/<pk>/edit/
    country_delete - /fatca/countries/<pk>/delete/ (POST)
    download_template / download_sample - RA52, /fatca/workbooks/blank/
                     and /sample/: the FATCA workbooks, built on request.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import ProtectedError
from django.http import HttpResponse, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from crs.models import ReportingFI
from fatca.forms import FatcaCountryForm
from fatca.models import FatcaCountryConfiguration, FatcaSubmission
from fatca.services import workbook

BLANK_WORKBOOK_NAME = "FATCA_Workbook_v%s.xlsx" % workbook.TEMPLATE_VERSION
SAMPLE_WORKBOOK_NAME = "FATCA_Workbook_v%s_Sample.xlsx" % workbook.TEMPLATE_VERSION
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def index(request):
    """FATCA landing page - the CRS one's four tiles."""
    return render(request, "fatca/index.html", {
        "country_count": FatcaCountryConfiguration.objects.filter(is_active=True).count(),
        # The Reporting FIs are CRS's - one shared list.
        "fi_count": ReportingFI.objects.filter(is_active=True).count(),
        # RA53 - the Submissions tile, counted as CRS's.
        "submission_count": FatcaSubmission.objects.count(),
        **{f"{s}_count": FatcaSubmission.objects.filter(status=st).count()
           for s, st in (("draft", "draft"), ("closed", "closed"), ("submitted", "submitted_externally"),
                         ("acknowledged", "acknowledged"), ("rejected", "rejected"))},
        # RA52 - the ones FATCA can use: an active FI with a GIIN.
        "giin_count": ReportingFI.objects.filter(is_active=True, ins__in_type="GIIN").distinct().count(),
        # RA52 - the Column Guide pop-up (crs/_column_guide.html), FATCA's columns.
        "column_guide": workbook.column_guide(),
        "cg_title": "FATCA template v%s" % workbook.TEMPLATE_VERSION,
        "cg_blank_url": reverse("fatca:download_template"),
        "cg_sample_url": reverse("fatca:download_sample"),
    })


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def fi_list(request):
    """RA54 - the Reporting FI list (crs.views.fi), opened from FATCA."""
    from crs.views.fi import fi_list as crs_fi_list
    return crs_fi_list(request, module="fatca")


def _workbook_response(sample, filename):
    resp = HttpResponse(workbook.build(sample=sample), content_type=_XLSX)
    resp["Content-Disposition"] = 'attachment; filename="%s"' % filename
    return resp


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def download_template(request):
    return _workbook_response(False, BLANK_WORKBOOK_NAME)


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def download_sample(request):
    return _workbook_response(True, SAMPLE_WORKBOOK_NAME)


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def country_list(request):
    countries = FatcaCountryConfiguration.objects.order_by("country_code")
    return render(request, "fatca/country_list.html", {"countries": countries})


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def country_add(request):
    if request.method == "POST":
        form = FatcaCountryForm(request.POST)
        if form.is_valid():
            country = form.save()
            messages.success(request, f"FATCA country configuration '{country.country_code} — "
                                      f"{country.country_name}' added.")
            return redirect("fatca:country_list")
    else:
        form = FatcaCountryForm()
    return render(request, "fatca/country_form.html", {
        "form": form, "mode": "add", "title": "Add FATCA Country Configuration"})


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def country_edit(request, pk):
    country = get_object_or_404(FatcaCountryConfiguration, pk=pk)
    if request.method == "POST":
        form = FatcaCountryForm(request.POST, instance=country)
        if form.is_valid():
            form.save()
            messages.success(request, f"FATCA country configuration '{country.country_code} — "
                                      f"{country.country_name}' updated.")
            return redirect("fatca:country_list")
    else:
        form = FatcaCountryForm(instance=country)
    return render(request, "fatca/country_form.html", {
        "form": form, "mode": "edit", "country": country,
        "title": f"Edit {country.country_code} — {country.country_name}"})


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def country_delete(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    country = get_object_or_404(FatcaCountryConfiguration, pk=pk)
    label = f"{country.country_code} — {country.country_name}"
    try:
        country.delete()
        messages.success(request, f"FATCA country configuration '{label}' deleted.")
    except ProtectedError as exc:   # once FATCA submissions refer to it (RA54)
        messages.error(request, f"Cannot delete '{label}' — {len(exc.protected_objects)} "
                                f"submission(s) reference it.")
    return redirect("fatca:country_list")
