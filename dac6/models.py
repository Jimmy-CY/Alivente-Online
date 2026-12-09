"""dac6.models - DAC6 Reporting (RA62, 9 Dec 2026).

Dac6CountryConfiguration - the DAC6 rules of one country an intermediary
    files to (Cyprus: the Tax Department's DAC6 service on Ariadni).
Dac6Hallmark - the hallmarks (Annex IV Part II of the Directive) as the
    schema codes them, DAC6A1 to DAC6E3. A table, not code, because the EU's
    2026 DAC recast proposal changes the list from 2028.

The intermediaries are crs.ReportingFI - one list for CRS, FATCA, DAC8 and DAC6.
"""
from django.db import models


class Dac6CountryConfiguration(models.Model):
    """Per-country rules for DAC6 files. The templates use the CRS [TOKEN]
    placeholders ([TRANSMITTING_COUNTRY], [SENDING_FI_IN], [YYYYMMDDHHMM],
    [CURRENT_DATE], [UUID])."""

    country_code = models.CharField(
        max_length=2, unique=True,
        help_text="ISO 3166-1 alpha-2 code of the EU country the intermediary files to, e.g. 'CY'.")
    country_name = models.CharField(max_length=100, help_text="e.g. 'Cyprus'.")
    is_active = models.BooleanField(default=True, help_text="Inactive countries can't start new disclosures.")
    schema_version = models.CharField(
        max_length=10, default="4.04",
        help_text="EU DAC6 XML Schema version the files are written in.")
    files_go_to = models.CharField(
        max_length=200, blank=True, default="",
        help_text="Where the intermediary uploads the file, e.g. 'Cyprus Tax Department - DAC6 on Ariadni'.")
    message_ref_id_template = models.CharField(
        max_length=200, default="[TRANSMITTING_COUNTRY]_[SENDING_FI_IN]_[YYYYMMDDHHMM]_[UUID]",
        help_text="Must start with the country code (e.g. [TRANSMITTING_COUNTRY] or CY). Letters, "
                  "digits and - _ : @ . only; unique across the EU.")
    output_filename_template = models.CharField(
        max_length=200, default="[TRANSMITTING_COUNTRY]_[SENDING_FI_IN]_DAC6_[YYYYMMDDHHMM].xml")
    default_currency = models.CharField(max_length=3, default="EUR",
                                        help_text="Currency of the arrangement's value when the workbook gives none.")
    default_language = models.CharField(max_length=2, default="EN",
                                        help_text="ISO 639-1 language of the disclosure's text, e.g. EN or EL.")
    reporting_days = models.PositiveSmallIntegerField(
        default=30, help_text="Days to file after the trigger (made available, ready, first step, or advice given).")
    tin_regex = models.CharField(max_length=200, blank=True, default="",
                                 help_text="Optional pattern a TIN must match.")
    authority_notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["country_code"]
        verbose_name = "DAC6 Country Configuration"
        verbose_name_plural = "DAC6 Country Configurations"

    def __str__(self):
        return f"{self.country_code} - {self.country_name}"


class Dac6Hallmark(models.Model):
    """One hallmark as the DAC6 schema codes it (HallmarkEnum_Type)."""

    CATEGORY_CHOICES = [
        ("A", "A - Generic hallmarks linked to the main benefit test"),
        ("B", "B - Specific hallmarks linked to the main benefit test"),
        ("C", "C - Cross-border transactions"),
        ("D", "D - Automatic exchange of information and beneficial ownership"),
        ("E", "E - Transfer pricing"),
    ]

    code = models.CharField(max_length=20, unique=True, help_text="The schema code, e.g. DAC6A1.")
    label = models.CharField(max_length=20, help_text="Short name, e.g. A1.")
    category = models.CharField(max_length=1, choices=CATEGORY_CHOICES)
    description = models.TextField(help_text="What the hallmark covers, in plain words.")
    needs_main_benefit = models.BooleanField(
        default=False,
        help_text="Can only be chosen when the main benefit test is met (EU rule BR_UI_005).")
    needs_explanation = models.BooleanField(
        default=False, help_text="Needs the 'D1 other' explanation (EU rule BR_UI_007).")
    is_active = models.BooleanField(default=True, help_text="Inactive hallmarks are left out of new workbooks.")
    sort_order = models.PositiveSmallIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "code"]
        verbose_name = "DAC6 Hallmark"
        verbose_name_plural = "DAC6 Hallmarks"

    def __str__(self):
        return f"{self.label} - {self.description[:60]}"
