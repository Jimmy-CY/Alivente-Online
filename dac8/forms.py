"""dac8.forms - RA57. The CRS Country Configuration form, pointed at the DAC8
model: crs's checks (deadline, code, currency) are inherited."""
from django import forms

from crs.forms import (CountryConfigurationForm, SubmissionExcelUploadForm, _INPUT, _INPUT_2CH,
                       _INPUT_3CH)
from crs.models import ReportingFI
from dac8.models import NEXUS_CHOICES, Dac8CountryConfiguration, Dac8Submission


class Dac8CountryForm(CountryConfigurationForm):
    class Meta:
        model = Dac8CountryConfiguration
        fields = [
            "country_code", "country_name", "is_active", "schema_version",
            "receiving_country_strategy", "files_go_to",
            "default_currency", "tin_regex",
            "message_ref_id_template", "fi_doc_ref_id_template",
            "account_doc_ref_id_template", "output_filename_template",
            "amount_decimals", "one_upload_per_year",
            "deadline_day", "deadline_month", "authority_notes",
        ]
        widgets = {
            "country_code":     forms.TextInput(attrs={**_INPUT_2CH, "placeholder": "e.g. CY"}),
            "country_name":     forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. Cyprus"}),
            "is_active":        forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "schema_version":   forms.TextInput(attrs={**_INPUT, "placeholder": "1.4"}),
            "receiving_country_strategy": forms.Select(attrs=_INPUT),
            "files_go_to":      forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. Cyprus Tax Department"}),
            "default_currency": forms.TextInput(attrs={**_INPUT_3CH, "placeholder": "e.g. EUR"}),
            "tin_regex":        forms.TextInput(attrs=_INPUT),
            "message_ref_id_template":     forms.TextInput(attrs=_INPUT),
            "fi_doc_ref_id_template":      forms.TextInput(attrs=_INPUT),
            "account_doc_ref_id_template": forms.TextInput(attrs=_INPUT),
            "output_filename_template":    forms.TextInput(attrs=_INPUT),
            "amount_decimals":  forms.Select(attrs=_INPUT),
            "one_upload_per_year": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "deadline_day":     forms.NumberInput(attrs={**_INPUT, "min": 1, "max": 31, "placeholder": "e.g. 30"}),
            "deadline_month":   forms.NumberInput(attrs={**_INPUT, "min": 1, "max": 12, "placeholder": "e.g. 6"}),
            "authority_notes":  forms.Textarea(attrs={**_INPUT, "rows": 4}),
        }

    SCHEMA_VERSIONS = ("1.4",)

    def __init__(self, *args, **kwargs):
        forms.ModelForm.__init__(self, *args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["country_code"].disabled = True
            self.fields["country_code"].help_text = "Country code cannot be changed after creation."

    def clean_schema_version(self):
        value = (self.cleaned_data.get("schema_version") or "").strip()
        if value not in self.SCHEMA_VERSIONS:
            raise forms.ValidationError("Enter 1.4 (OECD CARF XML Schema, current).")
        return value


# ---------------------------------------------------------------------------
# RA59, 8 Dec 2026 - DAC8 (CARF) Submissions. As crs.forms' submission forms.
# ---------------------------------------------------------------------------
class Dac8SubmissionStartForm(forms.Form):
    """Start a draft. As CRS: Sending Company IN is one of the provider's TINs
    (CARF's RCASP must carry a TIN). Plus the provider's Nexus."""

    reporting_fi = forms.ModelChoiceField(
        queryset=ReportingFI.objects.filter(is_active=True).order_by("name"),
        widget=forms.Select(attrs={**_INPUT, "id": "id_fi"}),
        empty_label="\u2014 Select Provider \u2014", label="Reporting Crypto-Asset Service Provider")
    country_config = forms.ModelChoiceField(
        queryset=Dac8CountryConfiguration.objects.filter(is_active=True).order_by("country_code"),
        widget=forms.Select(attrs=_INPUT), empty_label="\u2014 Select Country \u2014", label="Country")
    year = forms.IntegerField(min_value=2026, max_value=2099, label="Reporting Year")
    sending_company_in = forms.CharField(
        max_length=200, widget=forms.Select(attrs={**_INPUT, "id": "id_sending_in"}),
        label="Sending Company IN \u2014 TIN")
    nexus = forms.ChoiceField(choices=NEXUS_CHOICES, initial="CARF901", widget=forms.Select(attrs=_INPUT),
                              label="Nexus")
    is_nil_return = forms.BooleanField(
        required=False, label="Nil report \u2014 no users to report for this period",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input", "id": "id_is_nil_return"}))

    def clean(self):
        cleaned = super().clean()
        fi = cleaned.get("reporting_fi")
        in_value = cleaned.get("sending_company_in")
        if fi:
            tins = list(fi.ins.filter(in_type="TIN").values_list("in_value", flat=True))
            if not tins:
                raise forms.ValidationError(
                    f"{fi.name} has no TIN registered. DAC8 needs the provider's TIN - add one to it first.")
            if in_value and in_value not in tins:
                raise forms.ValidationError("Selected IN is not a registered TIN of the chosen provider.")
            if not (fi.dac8_city or "").strip():
                raise forms.ValidationError(
                    f"{fi.name} has no DAC8 address yet - edit it, press 'Split address for DAC8 "
                    f"Reporting', check it and save.")
        return cleaned


class Dac8SubmissionHeaderForm(forms.ModelForm):
    """The Message Header, shown read-only (as FATCA's)."""

    class Meta:
        model = Dac8Submission
        fields = ["transmitting_country", "receiving_country", "document_type", "message_type"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
            f.disabled = True


class Dac8SubmissionExcelUploadForm(SubmissionExcelUploadForm):
    class Meta(SubmissionExcelUploadForm.Meta):
        model = Dac8Submission
