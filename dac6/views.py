"""dac6.views - RA62, 9 Dec 2026. The DAC8 views, for DAC6. Same permissions
as CRS: can_access_crs to look, can_edit_crs to change.

    index          - /dac6/ - the tiles (Disclosures in RA64).
    download_template / download_sample - RA63, /dac6/workbooks/blank/ and
                     /sample/: the DAC6 workbook (one per arrangement).
    fi_list        - /dac6/fis/ - the shared Reporting FI list, as DAC6's
                     Reporting Intermediaries.
    hallmark_list / hallmark_edit - /dac6/hallmarks/ - the hallmark table.
    country_list / country_add / country_edit / country_delete
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import ProtectedError
from django.http import HttpResponse, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from crs.models import ReportingFI
from dac6.forms import Dac6CountryForm, Dac6HallmarkForm
from dac6.models import Dac6CountryConfiguration, Dac6Disclosure, Dac6Hallmark
from dac6.services import workbook

BLANK_WORKBOOK_NAME = "DAC6_Arrangement_Workbook_v%s.xlsx" % workbook.TEMPLATE_VERSION
SAMPLE_WORKBOOK_NAME = "DAC6_Arrangement_Workbook_v%s_Sample.xlsx" % workbook.TEMPLATE_VERSION
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def index(request):
    return render(request, "dac6/index.html", {
        "country_count": Dac6CountryConfiguration.objects.filter(is_active=True).count(),
        "fi_count": ReportingFI.objects.filter(is_active=True).count(),
        "ready_count": ReportingFI.objects.filter(is_active=True).exclude(addr_city="").count(),
        "hallmark_count": Dac6Hallmark.objects.filter(is_active=True).count(),
        # RA64 - the Disclosures tile.
        "disclosure_count": Dac6Disclosure.objects.count(),
        "draft_count": Dac6Disclosure.objects.filter(status="draft").count(),
        "awaiting_ids_count": Dac6Disclosure.objects.filter(status="submitted_externally").count(),
        # RA63 - the Column Guide pop-up (crs/_column_guide.html), DAC6's columns.
        "column_guide": workbook.column_guide(),
        "cg_title": "DAC6 template v%s" % workbook.TEMPLATE_VERSION,
        "cg_blank_url": reverse("dac6:download_template"),
        "cg_sample_url": reverse("dac6:download_sample"),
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
    return crs_fi_list(request, module="dac6")


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def hallmark_list(request):
    hallmarks = Dac6Hallmark.objects.all()
    groups = []
    for code, name in Dac6Hallmark.CATEGORY_CHOICES:
        rows = [h for h in hallmarks if h.category == code]
        if rows:
            groups.append({"code": code, "name": name.split(" - ", 1)[1], "rows": rows})
    return render(request, "dac6/hallmark_list.html", {"groups": groups, "total": len(hallmarks)})


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def hallmark_edit(request, pk):
    hallmark = get_object_or_404(Dac6Hallmark, pk=pk)
    if request.method == "POST":
        form = Dac6HallmarkForm(request.POST, instance=hallmark)
        if form.is_valid():
            form.save()
            messages.success(request, f"Hallmark {hallmark.label} updated.")
            return redirect("dac6:hallmark_list")
    else:
        form = Dac6HallmarkForm(instance=hallmark)
    return render(request, "dac6/hallmark_form.html", {"form": form, "hallmark": hallmark})


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def country_list(request):
    countries = Dac6CountryConfiguration.objects.order_by("country_code")
    return render(request, "dac6/country_list.html", {"countries": countries})


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def country_add(request):
    if request.method == "POST":
        form = Dac6CountryForm(request.POST)
        if form.is_valid():
            country = form.save()
            messages.success(request, f"DAC6 country configuration '{country.country_code} — "
                                      f"{country.country_name}' added.")
            return redirect("dac6:country_list")
    else:
        form = Dac6CountryForm()
    return render(request, "dac6/country_form.html", {
        "form": form, "mode": "add", "title": "Add DAC6 Country Configuration"})


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def country_edit(request, pk):
    country = get_object_or_404(Dac6CountryConfiguration, pk=pk)
    if request.method == "POST":
        form = Dac6CountryForm(request.POST, instance=country)
        if form.is_valid():
            form.save()
            messages.success(request, f"DAC6 country configuration '{country.country_code} — "
                                      f"{country.country_name}' updated.")
            return redirect("dac6:country_list")
    else:
        form = Dac6CountryForm(instance=country)
    return render(request, "dac6/country_form.html", {
        "form": form, "mode": "edit", "country": country,
        "title": f"Edit {country.country_code} — {country.country_name}"})


@login_required
@permission_required('auth.can_edit_crs', raise_exception=True)
def country_delete(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    country = get_object_or_404(Dac6CountryConfiguration, pk=pk)
    label = f"{country.country_code} — {country.country_name}"
    try:
        country.delete()
        messages.success(request, f"DAC6 country configuration '{label}' deleted.")
    except ProtectedError:
        messages.error(request, f"Cannot delete '{label}' — disclosures use it.")
    return redirect("dac6:country_list")
