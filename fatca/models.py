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
