"""dac8.models - DAC8 (CARF) Reporting (RA57, 8 Dec 2026).

Dac8CountryConfiguration - the DAC8 rules of one country a Reporting
Crypto-Asset Service Provider (RCASP) reports to: the CRS Country
Configuration's fields (crs/models.py), with the schema version holding the
CARF XML Schema version, plus where the file goes.

The RCASPs are crs.ReportingFI - one list for CRS, FATCA and DAC8.
"""
import calendar
import datetime as _dt

from django.db import models

from crs.models import CountryConfiguration as _CRS

RECEIVING_COUNTRY_STRATEGY_CHOICES = _CRS.RECEIVING_COUNTRY_STRATEGY_CHOICES
AMOUNT_DECIMALS_CHOICES = _CRS.AMOUNT_DECIMALS_CHOICES


class Dac8CountryConfiguration(models.Model):
    """Per-country rules for DAC8 (CARF) submissions. Reference-ID and
    filename templates use the CRS [TOKEN] placeholders."""

    country_code = models.CharField(
        max_length=2, unique=True,
        help_text="ISO 3166-1 alpha-2 code of the country the RCASP reports to, e.g. 'CY'.")
    country_name = models.CharField(max_length=100, help_text="e.g. 'Cyprus'.")
    is_active = models.BooleanField(default=True, help_text="Inactive countries can't start new submissions.")
    schema_version = models.CharField(
        max_length=10, default="1.4",
        help_text="OECD CARF XML Schema version the files are written in.")
    receiving_country_strategy = models.CharField(
        max_length=30, choices=RECEIVING_COUNTRY_STRATEGY_CHOICES, default="split_by_residence",
        help_text="One file per receiving country (Split by Residence), or one combined file.")
    files_go_to = models.CharField(
        max_length=200, blank=True, default="",
        help_text="Where the RCASP sends the file, e.g. 'Cyprus Tax Department'.")
    tin_regex = models.CharField(max_length=200, blank=True, default="",
                                 help_text="Optional pattern a TIN must match.")
    message_ref_id_template = models.CharField(max_length=200, default="[SENDING_FI_IN].[YEAR]_[UUID]")
    fi_doc_ref_id_template = models.CharField(max_length=200, default="[SENDING_FI_IN].[YEAR]_[YYYYMMDDHHMM]_[UUID]")
    account_doc_ref_id_template = models.CharField(max_length=200, default="[SENDING_FI_IN].[YEAR]_[YYYYMMDDHHMM]_[UUID]")
    output_filename_template = models.CharField(max_length=200, default="[RECEIVING_COUNTRY]_[SENDING_FI_IN]_CARF_[YEAR].xml")
    default_currency = models.CharField(max_length=3, default="EUR")
    amount_decimals = models.PositiveSmallIntegerField(choices=AMOUNT_DECIMALS_CHOICES, default=2)
    one_upload_per_year = models.BooleanField(default=False)
    deadline_month = models.PositiveSmallIntegerField(null=True, blank=True)
    deadline_day = models.PositiveSmallIntegerField(null=True, blank=True)
    authority_notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["country_code"]
        verbose_name = "DAC8 Country Configuration"
        verbose_name_plural = "DAC8 Country Configurations"

    def __str__(self):
        return f"{self.country_code} - {self.country_name}"

    @property
    def deadline_label(self):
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


# ===========================================================================
# RA59, 8 Dec 2026 - DAC8 (CARF) Submissions: a copy of crs.Submission and
# crs.SubmissionXMLFile. One provider x one country x one year; one file per
# receiving country (Split by Residence) or one combined file. User and
# transaction data are never stored as rows: they live in the uploaded
# workbook while the draft is open and in the XML; closing deletes both.
# ===========================================================================
from django.conf import settings                                    # noqa: E402

DAC8_STATUS_CHOICES = [
    ("draft",                "Draft"),
    ("closed",               "Closed"),
    ("submitted_externally", "Submitted Externally"),
    ("acknowledged",         "Acknowledged"),
    ("rejected",             "Rejected"),
]
DAC8_DOC_TYPE_CHOICES = [("OECD1", "OECD1 - New Data"), ("OECD2", "OECD2 - Corrected Data"),
                         ("OECD3", "OECD3 - Deletion of Data")]
DAC8_MESSAGE_TYPE_CHOICES = [("CARF701", "CARF701 - New Information"),
                             ("CARF702", "CARF702 - Corrections / Deletions"),
                             ("CARF703", "CARF703 - Nil Report")]
NEXUS_CHOICES = [("CARF901", "Tax residence"), ("CARF902", "Incorporation"), ("CARF903", "Management"),
                 ("CARF904", "Place of business"), ("CARF905", "Branch"), ("CARF906", "Authorisation"),
                 ("CARF907", "Remote services")]


def dac8_excel_path(instance, filename):
    return f"dac8/submissions/{instance.id or 'new'}/temp/{filename}"


def dac8_xml_path(instance, filename):
    return f"dac8/submissions/{instance.submission_id or 'new'}/xml/{filename}"


class Dac8Submission(models.Model):
    """One DAC8 (CARF) submission: provider x country x year."""

    reporting_fi = models.ForeignKey(
        "crs.ReportingFI", on_delete=models.PROTECT, related_name="dac8_submissions")
    country_config = models.ForeignKey(
        Dac8CountryConfiguration, on_delete=models.PROTECT, related_name="submissions")
    year = models.PositiveSmallIntegerField(help_text="Reporting year; ReportingPeriod is 31 Dec.")
    sending_company_in = models.CharField(
        max_length=200, help_text="The provider's TIN, frozen when the draft is created (SendingEntityIN).")
    nexus = models.CharField(max_length=10, choices=NEXUS_CHOICES, default="CARF901",
                             help_text="How the provider is linked to the reporting country.")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="dac8_submissions")
    schema_version = models.CharField(max_length=10, blank=True, default="")
    is_nil_return = models.BooleanField(default=False)

    transmitting_country = models.CharField(max_length=2)
    receiving_country = models.CharField(max_length=2)
    document_type = models.CharField(max_length=10, choices=DAC8_DOC_TYPE_CHOICES, default="OECD1")
    message_type = models.CharField(max_length=10, choices=DAC8_MESSAGE_TYPE_CHOICES, default="CARF701")
    message_ref_id = models.CharField(max_length=170, unique=True)
    corr_message_ref_id = models.CharField(max_length=170, blank=True, default="")
    warning = models.TextField(blank=True, default="")

    uploaded_excel = models.FileField(upload_to=dac8_excel_path, null=True, blank=True)
    status = models.CharField(max_length=30, choices=DAC8_STATUS_CHOICES, default="draft")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    xml_generated_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    submitted_externally_at = models.DateTimeField(null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    acknowledgement_notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "DAC8 Submission"
        verbose_name_plural = "DAC8 Submissions"

    def __str__(self):
        return f"DAC8 {self.year} - {self.reporting_fi.name} ({self.get_status_display()})"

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


class Dac8SubmissionXMLFile(models.Model):
    """One generated CARF XML file (one per receiving country when split)."""
    submission = models.ForeignKey(Dac8Submission, on_delete=models.CASCADE, related_name="xml_files")
    receiving_country = models.CharField(max_length=2)
    file = models.FileField(upload_to=dac8_xml_path)
    generated_at = models.DateTimeField(auto_now_add=True)
    size = models.PositiveIntegerField()
    account_count = models.PositiveIntegerField(help_text="CryptoUsers records in the file.")

    class Meta:
        ordering = ["receiving_country"]
        unique_together = [("submission", "receiving_country")]
        verbose_name = "DAC8 Submission XML file"

    def __str__(self):
        return self.file.name.rsplit("/", 1)[-1]
