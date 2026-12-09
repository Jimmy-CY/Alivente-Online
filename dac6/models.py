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


# ===========================================================================
# RA64, 9 Dec 2026 - DAC6 Disclosures. One disclosure = one workbook = one
# XML file (DAC6_Arrangement with one DAC6Disclosures) for one intermediary
# and one country. The Tax Department issues the ArrangementID and the
# DisclosureID after the first report and emails them; they are recorded
# here and carried into every later disclosure on the same arrangement.
# ===========================================================================
import datetime as _dt                                              # noqa: E402

from django.conf import settings                                    # noqa: E402

DAC6_STATUS_CHOICES = [
    ("draft",                "Draft"),
    ("submitted_externally", "Submitted"),
    ("ids_received",         "IDs Received"),
    ("rejected",             "Rejected"),
]
DAC6_KIND_CHOICES = [
    ("new",        "A new arrangement - its first disclosure"),
    ("subsequent", "Another disclosure on an existing arrangement (e.g. a marketable arrangement's update)"),
    ("correction", "A correction of a submitted disclosure"),
]
DAC6_INSTRUCTION = {"new": "DAC6INI", "subsequent": "DAC6INI", "correction": "DAC6UPD"}


def dac6_excel_path(instance, filename):
    return f"dac6/disclosures/{instance.id or 'new'}/workbook/{filename}"


def dac6_xml_path(instance, filename):
    return f"dac6/disclosures/{instance.id or 'new'}/xml/{filename}"


class Dac6Disclosure(models.Model):
    """One DAC6 disclosure: intermediary x country x arrangement."""

    reporting_fi = models.ForeignKey(
        "crs.ReportingFI", on_delete=models.PROTECT, related_name="dac6_disclosures",
        help_text="The intermediary filing - the Disclosing person.")
    country_config = models.ForeignKey(
        Dac6CountryConfiguration, on_delete=models.PROTECT, related_name="disclosures")
    sending_company_in = models.CharField(
        max_length=200, help_text="The intermediary's TIN, frozen when the draft is created.")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="dac6_disclosures")
    schema_version = models.CharField(max_length=10, blank=True, default="")

    kind = models.CharField(max_length=12, choices=DAC6_KIND_CHOICES, default="new")
    based_on = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="followed_by",
        help_text="The earlier disclosure this one follows or corrects.")
    arrangement_id = models.CharField(
        max_length=17, blank=True, default="",
        help_text="CCAYYYYMMDDXXXXXX - issued by the Tax Department. Empty on a new arrangement's first report.")
    disclosure_id = models.CharField(
        max_length=17, blank=True, default="",
        help_text="CCDYYYYMMDDXXXXXX - issued by the Tax Department. Given only on a correction.")
    message_ref_id = models.CharField(max_length=200, unique=True)
    trigger_date = models.DateField(
        null=True, blank=True,
        help_text="The day the 30 days started (made available, ready, first step, or advice given).")

    # From the workbook, on upload.
    arrangement_name = models.CharField(max_length=400, blank=True, default="")
    marketable = models.BooleanField(null=True, blank=True)
    taxpayer_count = models.PositiveIntegerField(default=0)
    hallmarks = models.CharField(max_length=200, blank=True, default="")

    uploaded_excel = models.FileField(upload_to=dac6_excel_path, null=True, blank=True)
    xml_file = models.FileField(upload_to=dac6_xml_path, null=True, blank=True)
    xml_generated_at = models.DateTimeField(null=True, blank=True)
    warning = models.TextField(blank=True, default="")

    status = models.CharField(max_length=30, choices=DAC6_STATUS_CHOICES, default="draft")
    submitted_externally_at = models.DateTimeField(null=True, blank=True)
    ids_received_at = models.DateTimeField(null=True, blank=True)
    received_arrangement_id = models.CharField(max_length=17, blank=True, default="")
    received_disclosure_id = models.CharField(max_length=17, blank=True, default="")
    notes = models.TextField(blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "DAC6 Disclosure"
        verbose_name_plural = "DAC6 Disclosures"

    def __str__(self):
        return f"DAC6 {self.arrangement_name or self.message_ref_id} - {self.reporting_fi.name}"

    @property
    def import_instruction(self):
        return DAC6_INSTRUCTION.get(self.kind, "DAC6INI")

    @property
    def deadline(self):
        if not self.trigger_date:
            return None
        return self.trigger_date + _dt.timedelta(days=self.country_config.reporting_days)

    @property
    def days_left(self):
        d = self.deadline
        return (d - _dt.date.today()).days if d else None

    @property
    def known_arrangement_id(self):
        """The ArrangementID to carry forward: the one received, else the one given."""
        return self.received_arrangement_id or self.arrangement_id

    @property
    def workbook_name(self):
        return self.uploaded_excel.name.rsplit("/", 1)[-1] if self.uploaded_excel else ""

    @property
    def xml_name(self):
        return self.xml_file.name.rsplit("/", 1)[-1] if self.xml_file else ""

    @property
    def known_disclosure_id(self):
        return self.received_disclosure_id or self.disclosure_id

    PILL_CLASSES = {
        "draft":                "alv-pill-neutral",
        "submitted_externally": "alv-pill-attn",
        "ids_received":         "alv-pill-good",
        "rejected":             "alv-pill-bad",
    }

    @property
    def pill_class(self):
        return "alv-pill %s" % self.PILL_CLASSES.get(self.status, "alv-pill-neutral")
