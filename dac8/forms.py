"""dac8.forms - RA57. The CRS Country Configuration form, pointed at the DAC8
model: crs's checks (deadline, code, currency) are inherited."""
from django import forms

from crs.forms import CountryConfigurationForm, _INPUT, _INPUT_2CH, _INPUT_3CH
from dac8.models import Dac8CountryConfiguration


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
