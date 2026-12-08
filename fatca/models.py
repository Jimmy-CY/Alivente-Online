"""fatca.models - FATCA Reporting (RA51, 8 Dec 2026).

FatcaCountryConfiguration - the FATCA rules of one country an FI reports
from: the CRS CountryConfiguration's fields (crs/models.py), plus FATCA's
own - the IGA model, where the file goes, and the placeholder TIN codes the
authority accepts when a US TIN could not be obtained.

The Reporting FIs are crs.ReportingFI - one list for both modules (RA52
adds the GIIN to it).
"""
import calendar
import datetime as _dt

from django.db import models


class FatcaCountryConfiguration(models.Model):
    """Per-country rules for FATCA submissions.

    Reference-ID and filename templates use [TOKEN] placeholders resolved
    at submission time: [GIIN], [YEAR], [UUID], [CURRENT_DATE] and the CRS
    tokens."""

    # ----- Identity (as CRS) ----------------------------------------------
    country_code = models.CharField(
        max_length=2, unique=True,
        help_text="ISO 3166-1 alpha-2 code of the country the FI reports from, e.g. 'CY'.")
    country_name = models.CharField(
        max_length=100, help_text="Human-readable country name, e.g. 'Cyprus'.")
    is_active = models.BooleanField(
        default=True,
        help_text="Inactive configurations cannot be used for new submissions.")

    # ----- Schema ----------------------------------------------------------
    schema_version = models.CharField(
        max_length=10, default="2.0.1",
        help_text="IRS FATCA XML Schema version (2.0.1 since 6 Oct 2025; 2.0 still accepted).")

    # ----- FATCA's own -----------------------------------------------------
    IGA_CHOICES = [
        ("1", "Model 1 - reported to the local tax authority"),
        ("2", "Model 2 - reported to the IRS by the FI"),
        ("none", "No IGA - reported to the IRS by the FI"),
    ]
    iga_model = models.CharField(
        max_length=4, choices=IGA_CHOICES, default="1",
        help_text="The country's intergovernmental agreement with the US.")
    files_go_to = models.CharField(
        max_length=200, blank=True, default="",
        help_text="Who the FI uploads the XML to, e.g. 'Cyprus Tax Department'.")
    placeholder_tins = models.TextField(
        blank=True, default="",
        help_text="The 9-digit codes the authority accepts in the US TIN field when a TIN "
                  "could not be obtained, separated by commas. Empty: none accepted.")

    # ----- Validation (as CRS) ---------------------------------------------
    tin_regex = models.CharField(
        max_length=500, blank=True, default=r"^[0-9]{9}$",
        help_text="Regex a US TIN must match (9 digits).")

    # ----- Reference-ID and filename templates (as CRS) -------------------
    message_ref_id_template = models.CharField(
        max_length=200, default="[GIIN]_[YEAR]_[UUID]",
        help_text="Template for MessageRefId - unique across every file ever sent.")
    fi_doc_ref_id_template = models.CharField(
        max_length=200, default="[GIIN].[UUID]",
        help_text="Template for the Reporting FI DocRefId.")
    account_doc_ref_id_template = models.CharField(
        max_length=200, default="[GIIN].[UUID]",
        help_text="Template for each AccountReport DocRefId.")
    output_filename_template = models.CharField(
        max_length=200, default="[GIIN]_FATCA_[YEAR].xml",
        help_text="Template for the generated XML filename.")

    # ----- Defaults and the authority's own rules (as CRS) ----------------
    default_currency = models.CharField(
        max_length=3, default="EUR",
        help_text="Default currency for new submissions (ISO 4217 alpha-3).")
    AMOUNT_DECIMALS_CHOICES = [(2, "2 decimals (IRS standard)"), (0, "Whole units")]
    amount_decimals = models.PositiveSmallIntegerField(
        choices=AMOUNT_DECIMALS_CHOICES, default=2,
        help_text="Decimals written in amounts. The IRS allows up to 2.")
    one_upload_per_year = models.BooleanField(
        default=False,
        help_text="The authority accepts only one upload per year.")
    deadline_month = models.PositiveSmallIntegerField(
        null=True, blank=True,
        help_text="Month of the reporting deadline (1-12), in the year after the reporting year.")
    deadline_day = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Day of the reporting deadline.")
    authority_notes = models.TextField(
        blank=True, default="",
        help_text="The authority's own rules worth remembering (portal, references).")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["country_code"]
        verbose_name = "FATCA Country Configuration"
        verbose_name_plural = "FATCA Country Configurations"

    def __str__(self):
        status = "" if self.is_active else " (inactive)"
        return f"{self.country_code} — {self.country_name}{status}"

    @property
    def deadline_label(self):
        """As crs: "30 June (following year)", or "" when not set."""
        if not (self.deadline_month and self.deadline_day):
            return ""
        return f"{self.deadline_day} {calendar.month_name[self.deadline_month]} (following year)"

    def deadline_for(self, year):
        if not (self.deadline_month and self.deadline_day):
            return None
        try:
            return _dt.date(int(year) + 1, self.deadline_month, self.deadline_day)
        except ValueError:
            return None

    @property
    def placeholder_list(self):
        """The placeholder codes as a list of 9-digit strings."""
        return [c.strip() for c in (self.placeholder_tins or "").replace("\n", ",").split(",")
                if c.strip()]


# ===========================================================================
# RA53, 8 Dec 2026 - FATCA Submissions: a copy of crs.Submission and
# crs.SubmissionXMLFile, for FATCA. One FI x one country x one year, one
# file (FATCA files always go to the US). Account data is never stored as
# rows: it lives in the uploaded workbook while the draft is open and in
# the XML; closing the submission deletes both, as CRS does.
# ===========================================================================
from django.conf import settings                                    # noqa: E402

FATCA_DOC_TYPE_CHOICES = [
    ("FATCA1", "FATCA1 - New Data"),
    ("FATCA2", "FATCA2 - Corrected Data"),
    ("FATCA3", "FATCA3 - Void Data"),
    ("FATCA4", "FATCA4 - Amended Data"),
]
FATCA_STATUS_CHOICES = [
    ("draft",                "Draft"),
    ("closed",               "Closed"),
    ("submitted_externally", "Submitted Externally"),
    ("acknowledged",         "Acknowledged"),
    ("rejected",             "Rejected"),
]


def fatca_excel_path(instance, filename):
    """Temporary home of the uploaded workbook; deleted when closed."""
    return f"fatca/submissions/{instance.id or 'new'}/temp/{filename}"


def fatca_xml_path(instance, filename):
    return f"fatca/submissions/{instance.submission_id or 'new'}/xml/{filename}"


class FatcaSubmission(models.Model):
    """One FATCA submission: FI x country x year. As crs.Submission."""

    reporting_fi = models.ForeignKey(
        "crs.ReportingFI", on_delete=models.PROTECT, related_name="fatca_submissions")
    country_config = models.ForeignKey(
        FatcaCountryConfiguration, on_delete=models.PROTECT, related_name="submissions")
    year = models.PositiveSmallIntegerField(help_text="Reporting year; ReportingPeriod is 31 Dec.")
    sending_company_in = models.CharField(
        max_length=200,
        help_text="The FI's GIIN, frozen when the draft is created (SendingCompanyIN).")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="fatca_submissions")
    schema_version = models.CharField(max_length=10, blank=True, default="")
    is_nil_return = models.BooleanField(
        default=False, help_text="No US accounts this year: a NilReport, no workbook.")

    transmitting_country = models.CharField(max_length=2, help_text="The FI's country.")
    receiving_country = models.CharField(max_length=2, default="US",
                                         help_text="Always US for FATCA.")
    document_type = models.CharField(max_length=10, choices=FATCA_DOC_TYPE_CHOICES, default="FATCA1")
    message_type = models.CharField(max_length=10, default="FATCA")
    message_ref_id = models.CharField(max_length=170, unique=True)
    corr_message_ref_id = models.CharField(max_length=170, blank=True, default="")
    warning = models.TextField(blank=True, default="")

    uploaded_excel = models.FileField(upload_to=fatca_excel_path, null=True, blank=True)
    status = models.CharField(max_length=30, choices=FATCA_STATUS_CHOICES, default="draft")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    xml_generated_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    submitted_externally_at = models.DateTimeField(null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    acknowledgement_notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "FATCA Submission"
        verbose_name_plural = "FATCA Submissions"

    def __str__(self):
        return f"FATCA {self.year} - {self.reporting_fi.name} ({self.get_status_display()})"

    @property
    def reporting_period(self):
        return _dt.date(self.year, 12, 31)

    PILL_CLASSES = {
        "draft":                "alv-pill-neutral",
        "closed":               "alv-pill-info",
        "submitted_externally": "alv-pill-attn",
        "acknowledged":         "alv-pill-good",
        "rejected":             "alv-pill-bad",
    }

    @property
    def pill_class(self):
        return "alv-pill %s" % self.PILL_CLASSES.get(self.status, "alv-pill-neutral")


class FatcaSubmissionXMLFile(models.Model):
    """The generated FATCA XML (one per submission)."""
    submission = models.ForeignKey(FatcaSubmission, on_delete=models.CASCADE, related_name="xml_files")
    receiving_country = models.CharField(max_length=2, default="US")
    file = models.FileField(upload_to=fatca_xml_path)
    generated_at = models.DateTimeField(auto_now_add=True)
    size = models.PositiveIntegerField()
    account_count = models.PositiveIntegerField()

    class Meta:
        ordering = ["receiving_country"]
        verbose_name = "FATCA Submission XML file"

    def __str__(self):
        return self.file.name.rsplit("/", 1)[-1]
