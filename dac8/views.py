"""dac8.views - RA57, 8 Dec 2026. The CRS views (crs/views/main.py and
config.py), pointed at DAC8. Same permissions as CRS: can_access_crs to
look, can_edit_crs to change.

    index          - /dac8/ - the four tiles (Workbooks come in RA58,
                     Submissions in RA59).
    fi_list        - /dac8/fis/ - the shared Reporting FI list, as DAC8's
                     Reporting Crypto-Asset Service Providers.
    country_list / country_add / country_edit / country_delete
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import ProtectedError
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render

from crs.models import ReportingFI
from dac8.forms import Dac8CountryForm
from dac8.models import Dac8CountryConfiguration


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def index(request):
    return render(request, "dac8/index.html", {
        "country_count": Dac8CountryConfiguration.objects.filter(is_active=True).count(),
        "fi_count": ReportingFI.objects.filter(is_active=True).count(),
    })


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
