"""fatca.forms - RA51. The CRS Country Configuration form, pointed at the
FATCA model: crs's checks (deadline, code, currency) are inherited."""
from django import forms

from crs.forms import (CountryConfigurationForm, SubmissionExcelUploadForm, _INPUT, _INPUT_2CH,
                       _INPUT_3CH)
from crs.models import ReportingFI
from fatca.models import FatcaCountryConfiguration, FatcaSubmission


class FatcaCountryForm(CountryConfigurationForm):
    class Meta:
        model = FatcaCountryConfiguration
        fields = [
            "country_code", "country_name", "is_active", "schema_version",
            "iga_model", "files_go_to", "placeholder_tins",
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
            "schema_version":   forms.TextInput(attrs={**_INPUT, "placeholder": "2.0.1"}),
            "iga_model":        forms.Select(attrs=_INPUT),
            "files_go_to":      forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. Cyprus Tax Department"}),
            "placeholder_tins": forms.Textarea(attrs={**_INPUT, "rows": 2, "placeholder": "e.g. 222222222, 333333333"}),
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

    SCHEMA_VERSIONS = ("2.0", "2.0.1")

    def __init__(self, *args, **kwargs):
        forms.ModelForm.__init__(self, *args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["country_code"].disabled = True
            self.fields["country_code"].help_text = "Country code cannot be changed after creation."

    def clean_schema_version(self):
        value = (self.cleaned_data.get("schema_version") or "").strip()
        if value not in self.SCHEMA_VERSIONS:
            raise forms.ValidationError(
                "Enter 2.0.1 (IRS FATCA XML Schema, current) or 2.0.")
        return value

    def clean_placeholder_tins(self):
        raw = self.cleaned_data.get("placeholder_tins") or ""
        codes = [c.strip() for c in raw.replace("\n", ",").split(",") if c.strip()]
        bad = [c for c in codes if not (len(c) == 9 and c.isdigit())]
        if bad:
            raise forms.ValidationError(
                "Each placeholder code is 9 digits: %s isn't." % ", ".join(bad))
        return ", ".join(codes)


# ---------------------------------------------------------------------------
# RA53, 8 Dec 2026 - FATCA Submissions. As crs.forms' submission forms.
# ---------------------------------------------------------------------------
class FatcaSubmissionStartForm(forms.Form):
    """Start a draft. Sending Company IN is the FI's GIIN and nothing else
    (Demetri, 8 Dec 2026: "the only option For Sending Company IN must be
    GIIN ... If no GIIN has been captured, then they can't proceed")."""

    reporting_fi = forms.ModelChoiceField(
        queryset=ReportingFI.objects.filter(is_active=True).order_by("name"),
        widget=forms.Select(attrs={**_INPUT, "id": "id_fi"}),
        empty_label="\u2014 Select FI \u2014", label="Reporting FI")
    country_config = forms.ModelChoiceField(
        queryset=FatcaCountryConfiguration.objects.filter(is_active=True).order_by("country_code"),
        widget=forms.Select(attrs=_INPUT),
        empty_label="\u2014 Select Country \u2014", label="Country")
    year = forms.IntegerField(min_value=2014, max_value=2099, label="Reporting Year")
    sending_company_in = forms.CharField(
        max_length=200, required=False,
        widget=forms.Select(attrs={**_INPUT, "id": "id_sending_in"}),
        label="Sending Company IN \u2014 GIIN")
    is_nil_return = forms.BooleanField(
        required=False, label="Nil report \u2014 the FI has no US accounts for this year",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input", "id": "id_is_nil_return"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Mark the FIs that can't be used yet, so it shows before anyone picks one.
        with_giin = set(ReportingFI.objects.filter(ins__in_type="GIIN").values_list("pk", flat=True))
        self.fields["reporting_fi"].label_from_instance = (
            lambda fi: fi.name if fi.pk in with_giin else f"{fi.name} \u2014 no GIIN")

    def clean(self):
        cleaned = super().clean()
        fi = cleaned.get("reporting_fi")
        if fi:
            giins = list(fi.ins.filter(in_type="GIIN").values_list("in_value", flat=True))
            if not giins:
                raise forms.ValidationError(
                    f"{fi.name} has no GIIN. FATCA files are sent under the FI's GIIN - "
                    f"add it to the Reporting FI (an Identification Number of type GIIN) first.")
            cleaned["sending_company_in"] = giins[0]
        return cleaned


class FatcaSubmissionHeaderForm(forms.ModelForm):
    """The Message Header as CRS shows it: Transmitting and Receiving
    Country are fixed (the FI's country, and US)."""

    class Meta:
        model = FatcaSubmission
        fields = ["transmitting_country", "receiving_country", "document_type", "message_type"]
        widgets = {
            "transmitting_country": forms.TextInput(attrs=_INPUT_2CH),
            "receiving_country":    forms.TextInput(attrs=_INPUT_2CH),
            "document_type":        forms.Select(attrs=_INPUT),
            "message_type":         forms.TextInput(attrs=_INPUT),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
            f.disabled = True


class FatcaSubmissionExcelUploadForm(SubmissionExcelUploadForm):
    class Meta(SubmissionExcelUploadForm.Meta):
        model = FatcaSubmission
