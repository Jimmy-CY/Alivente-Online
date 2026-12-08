"""fatca.views - RA51, 8 Dec 2026. The CRS views (crs/views/main.py and
config.py), pointed at FATCA. Same permissions as CRS: can_access_crs to
look, can_edit_crs to change - FATCA is the same compliance work.

    index          - /fatca/ - the four tiles (Submissions and Workbooks
                     come in RA52-RA54).
    country_list   - /fatca/countries/
    country_add    - /fatca/countries/add/
    country_edit   - /fatca/countries/<pk>/edit/
    country_delete - /fatca/countries/<pk>/delete/ (POST)
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import ProtectedError
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render

from crs.models import ReportingFI
from fatca.forms import FatcaCountryForm
from fatca.models import FatcaCountryConfiguration


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def index(request):
    """FATCA landing page - the CRS one's four tiles."""
    return render(request, "fatca/index.html", {
        "country_count": FatcaCountryConfiguration.objects.filter(is_active=True).count(),
        # The Reporting FIs are CRS's - one shared list.
        "fi_count": ReportingFI.objects.filter(is_active=True).count(),
    })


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
