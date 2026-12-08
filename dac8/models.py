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
