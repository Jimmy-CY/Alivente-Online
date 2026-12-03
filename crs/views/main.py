"""
crs.views.main — Landing page for the CRS module.

Functions:
    index — Section-cards summary view at /crs/. Shows the cards
            (Country Configurations, Reporting FIs, Submissions, and -
            RA41 - Workbooks) with quick counts from the database, and
            the Column Guide pop-up (every column explained).
    download_template — the latest Blank Workbook (template v3).
    download_sample   — RA41: the Sample Workbook (template v3 with dummy
                        data for every scenario). Reference only.
"""
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.staticfiles import finders
from django.http import FileResponse, Http404
from django.shortcuts import render

from crs.models import CountryConfiguration, ReportingFI, Submission
from crs.services import column_guide


@login_required
@permission_required('auth.can_access_crs', raise_exception=True)
def index(request):
    """CRS module landing page."""
    context = {
        "country_count":      CountryConfiguration.objects.filter(is_active=True).count(),
        "fi_count":           ReportingFI.objects.filter(is_active=True).count(),
        "submission_count":   Submission.objects.count(),
        "draft_count":        Submission.objects.filter(status="draft").count(),
        "closed_count":       Submission.objects.filter(status="closed").count(),
        "submitted_count":    Submission.objects.filter(status="submitted_externally").count(),
        "acknowledged_count": Submission.objects.filter(status="acknowledged").count(),
        "rejected_count":     Submission.objects.filter(status="rejected").count(),
        # RA41 - the Column Guide pop-up, opened from the Workbooks window.
        "column_guide":       column_guide.build(),
    }
    return render(request, "crs/index.html", context)


# RA41, 3 Dec 2026 - one blank workbook (always the latest template) and
# one sample, both from crs/static/crs/templates/. The file names say the
# template version so an old download is easy to tell apart.
BLANK_WORKBOOK_NAME = "CRS_Workbook_v3.xlsx"
SAMPLE_WORKBOOK_NAME = "CRS_Workbook_v3_Sample.xlsx"


def _workbook_response(static_path, filename):
    path = finders.find(static_path)
    if not path:
        raise Http404("CRS workbook not found")
    return FileResponse(open(path, "rb"), as_attachment=True, filename=filename)


@login_required
@permission_required("auth.can_access_crs", raise_exception=True)
def download_template(request):
    return _workbook_response("crs/templates/crs_template.xlsx", BLANK_WORKBOOK_NAME)


@login_required
@permission_required("auth.can_access_crs", raise_exception=True)
def download_sample(request):
    return _workbook_response("crs/templates/crs_sample.xlsx", SAMPLE_WORKBOOK_NAME)