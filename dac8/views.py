"""dac8.views - RA57, 8 Dec 2026. The CRS views (crs/views/main.py and
config.py), pointed at DAC8. Same permissions as CRS: can_access_crs to
look, can_edit_crs to change.

    index          - /dac8/ - the four tiles (Submissions in RA59).
    download_template / download_sample - RA58, /dac8/workbooks/blank/ and
                     /sample/: the DAC8 workbooks, built on request.
    fi_list        - /dac8/fis/ - the shared Reporting FI list, as DAC8's
                     Reporting Crypto-Asset Service Providers.
    country_list / country_add / country_edit / country_delete
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import ProtectedError
from django.http import HttpResponse, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from crs.models import ReportingFI
from dac8.forms import Dac8CountryForm
from dac8.models import Dac8CountryConfiguration, Dac8Submission
from dac8.services import workbook

BLANK_WORKBOOK_NAME = "DAC8_CARF_Workbook_v%s.xlsx" % workbook.TEMPLATE_VERSION
SAMPLE_WORKBOOK_NAME = "DAC8_CARF_Workbook_v%s_Sample.xlsx" % workbook.TEMPLATE_VERSION
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def index(request):
    return render(request, "dac8/index.html", {
        "country_count": Dac8CountryConfiguration.objects.filter(is_active=True).count(),
        "fi_count": ReportingFI.objects.filter(is_active=True).count(),
        # RA59/RA60 - the providers DAC8 can use: an active FI whose address is in parts.
        "dac8_ready_count": ReportingFI.objects.filter(is_active=True).exclude(addr_city="").count(),
        # RA59 - the Submissions tile, counted as CRS's.
        "submission_count": Dac8Submission.objects.count(),
        **{f"{s}_count": Dac8Submission.objects.filter(status=st).count()
           for s, st in (("draft", "draft"), ("closed", "closed"), ("submitted", "submitted_externally"),
                         ("acknowledged", "acknowledged"), ("rejected", "rejected"))},
        # RA58 - the Column Guide pop-up (crs/_column_guide.html), DAC8's columns.
        "column_guide": workbook.column_guide(),
        "cg_title": "DAC8 (CARF) template v%s" % workbook.TEMPLATE_VERSION,
        "cg_blank_url": reverse("dac8:download_template"),
        "cg_sample_url": reverse("dac8:download_sample"),
    })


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
def fi_list(request):
    from crs.views.fi import fi_list as crs_fi_list
    return crs_fi_list(request, module="dac8")


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def country_list(request):
    countries = Dac8CountryConfiguration.objects.order_by("country_code")
    return render(request, "dac8/country_list.html", {"countries": countries})


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def country_add(request):
    if request.method == "POST":
        form = Dac8CountryForm(request.POST)
        if form.is_valid():
            country = form.save()
            messages.success(request, f"DAC8 country configuration '{country.country_code} — "
                                      f"{country.country_name}' added.")
            return redirect("dac8:country_list")
    else:
        form = Dac8CountryForm()
    return render(request, "dac8/country_form.html", {
        "form": form, "mode": "add", "title": "Add DAC8 Country Configuration"})


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def country_edit(request, pk):
    country = get_object_or_404(Dac8CountryConfiguration, pk=pk)
    if request.method == "POST":
        form = Dac8CountryForm(request.POST, instance=country)
        if form.is_valid():
            form.save()
            messages.success(request, f"DAC8 country configuration '{country.country_code} — "
                                      f"{country.country_name}' updated.")
            return redirect("dac8:country_list")
    else:
        form = Dac8CountryForm(instance=country)
    return render(request, "dac8/country_form.html", {
        "form": form, "mode": "edit", "country": country,
        "title": f"Edit {country.country_code} — {country.country_name}"})


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def country_delete(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    country = get_object_or_404(Dac8CountryConfiguration, pk=pk)
    label = f"{country.country_code} — {country.country_name}"
    try:
        country.delete()
        messages.success(request, f"DAC8 country configuration '{label}' deleted.")
    except ProtectedError:
        messages.error(request, f"Cannot delete '{label}' — submissions use it.")
    return redirect("dac8:country_list")
