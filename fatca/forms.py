"""fatca.forms - RA51. The CRS Country Configuration form, pointed at the
FATCA model: crs's checks (deadline, code, currency) are inherited."""
from django import forms

from crs.forms import CountryConfigurationForm, _INPUT, _INPUT_2CH, _INPUT_3CH
from fatca.models import FatcaCountryConfiguration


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
