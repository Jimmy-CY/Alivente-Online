"""dac6.forms - RA62, 9 Dec 2026. The DAC6 Country Configuration form (the
CRS look) and the hallmark edit form."""
import re

from django import forms

from crs.forms import _INPUT, _INPUT_2CH, _INPUT_3CH
from dac6.models import Dac6CountryConfiguration, Dac6Hallmark

_TOKEN = re.compile(r"\[([A-Z_]+)\]")
_TOKENS_OK = {"TRANSMITTING_COUNTRY", "SENDING_FI_IN", "YYYYMMDDHHMM", "CURRENT_DATE", "UUID"}
_MSGREF_CHARS = re.compile(r"^[A-Za-z0-9\-_:@.]*$")


class Dac6CountryForm(forms.ModelForm):
    class Meta:
        model = Dac6CountryConfiguration
        fields = [
            "country_code", "country_name", "is_active", "schema_version", "files_go_to",
            "default_currency", "default_language", "reporting_days", "tin_regex",
            "message_ref_id_template", "output_filename_template", "authority_notes",
        ]
        widgets = {
            "country_code":     forms.TextInput(attrs={**_INPUT_2CH, "placeholder": "e.g. CY"}),
            "country_name":     forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. Cyprus"}),
            "is_active":        forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "schema_version":   forms.TextInput(attrs={**_INPUT, "placeholder": "4.04"}),
            "files_go_to":      forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. Cyprus Tax Department - DAC6 on Ariadni"}),
            "default_currency": forms.TextInput(attrs={**_INPUT_3CH, "placeholder": "e.g. EUR"}),
            "default_language": forms.TextInput(attrs={**_INPUT_2CH, "placeholder": "e.g. EN"}),
            "reporting_days":   forms.NumberInput(attrs={**_INPUT, "min": 1, "max": 365}),
            "tin_regex":        forms.TextInput(attrs=_INPUT),
            "message_ref_id_template":  forms.TextInput(attrs=_INPUT),
            "output_filename_template": forms.TextInput(attrs=_INPUT),
            "authority_notes":  forms.Textarea(attrs={**_INPUT, "rows": 5}),
        }

    SCHEMA_VERSIONS = ("4.04",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["country_code"].disabled = True
            self.fields["country_code"].help_text = "Country code cannot be changed after creation."

    def clean_country_code(self):
        if self.instance and self.instance.pk:
            return self.instance.country_code
        value = (self.cleaned_data.get("country_code") or "").upper().strip()
        if not re.fullmatch(r"[A-Z]{2}", value):
            raise forms.ValidationError("Enter a two-letter country code, e.g. CY.")
        return value

    def clean_default_currency(self):
        value = (self.cleaned_data.get("default_currency") or "").upper().strip()
        if not re.fullmatch(r"[A-Z]{3}", value):
            raise forms.ValidationError("Enter a three-letter currency code, e.g. EUR.")
        return value

    def clean_default_language(self):
        value = (self.cleaned_data.get("default_language") or "").upper().strip()
        if not re.fullmatch(r"[A-Z]{2}", value):
            raise forms.ValidationError("Enter a two-letter language code, e.g. EN or EL.")
        return value

    def clean_schema_version(self):
        value = (self.cleaned_data.get("schema_version") or "").strip()
        if value not in self.SCHEMA_VERSIONS:
            raise forms.ValidationError("Enter 4.04 - the EU DAC6 XML Schema version the files are written in.")
        return value

    @staticmethod
    def _check_tokens(value):
        bad = sorted(set(_TOKEN.findall(value)) - _TOKENS_OK)
        if bad:
            raise forms.ValidationError(
                "Unknown placeholder(s): %s. Use %s." % (", ".join("[%s]" % b for b in bad),
                                                         ", ".join("[%s]" % t for t in sorted(_TOKENS_OK))))

    def clean_message_ref_id_template(self):
        value = (self.cleaned_data.get("message_ref_id_template") or "").strip()
        self._check_tokens(value)
        if not _MSGREF_CHARS.match(_TOKEN.sub("", value)):
            raise forms.ValidationError("Use only letters, digits and - _ : @ . between the placeholders.")
        return value

    def clean_output_filename_template(self):
        value = (self.cleaned_data.get("output_filename_template") or "").strip()
        self._check_tokens(value)
        if not value.lower().endswith(".xml"):
            raise forms.ValidationError("The file name must end in .xml.")
        return value

    def clean(self):
        data = super().clean()
        tpl, code = data.get("message_ref_id_template"), data.get("country_code") or self.instance.country_code
        if tpl and code and not (tpl.startswith("[TRANSMITTING_COUNTRY]") or tpl.startswith(code)):
            self.add_error("message_ref_id_template",
                           f"The Message Ref ID must start with the country code: begin it with "
                           f"[TRANSMITTING_COUNTRY] or {code}.")
        return data


class Dac6HallmarkForm(forms.ModelForm):
    class Meta:
        model = Dac6Hallmark
        fields = ["description", "is_active"]
        widgets = {
            "description": forms.Textarea(attrs={**_INPUT, "rows": 4}),
            "is_active":   forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
