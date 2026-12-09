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


# ---------------------------------------------------------------------------
# RA64, 9 Dec 2026 - DAC6 Disclosures.
# ---------------------------------------------------------------------------
from crs.models import ReportingFI                                   # noqa: E402
from dac6.models import DAC6_KIND_CHOICES, Dac6Disclosure            # noqa: E402

_ARR_ID = re.compile(r"^[A-Z]{2}A\d{8}[A-Z0-9]{6}$")
_DIS_ID = re.compile(r"^[A-Z]{2}D\d{8}[A-Z0-9]{6}$")


def clean_arrangement_id(value):
    v = (value or "").strip().upper()
    if v and not _ARR_ID.match(v):
        raise forms.ValidationError("An ArrangementID is 17 characters: country, A, the date, then 6 letters or "
                                    "digits - e.g. CYA20261105ABC123.")
    return v


def clean_disclosure_id(value):
    v = (value or "").strip().upper()
    if v and not _DIS_ID.match(v):
        raise forms.ValidationError("A DisclosureID is 17 characters: country, D, the date, then 6 letters or "
                                    "digits - e.g. CYD20261105XYZ789.")
    return v


class Dac6DisclosureStartForm(forms.Form):
    """Start a draft disclosure. The intermediary is a Reporting FI with a TIN
    and its address in parts; the IDs come from an earlier disclosure or are
    typed from the Tax Department's email."""

    reporting_fi = forms.ModelChoiceField(
        queryset=ReportingFI.objects.filter(is_active=True).order_by("name"),
        widget=forms.Select(attrs={**_INPUT, "id": "id_fi"}),
        empty_label="— Select Intermediary —", label="Reporting Intermediary")
    country_config = forms.ModelChoiceField(
        queryset=Dac6CountryConfiguration.objects.filter(is_active=True).order_by("country_code"),
        widget=forms.Select(attrs=_INPUT), empty_label="— Select Country —", label="Country")
    sending_company_in = forms.CharField(
        max_length=200, widget=forms.Select(attrs={**_INPUT, "id": "id_sending_in"}),
        label="Intermediary's TIN")
    kind = forms.ChoiceField(choices=DAC6_KIND_CHOICES, initial="new", widget=forms.RadioSelect,
                             label="What is being reported")
    based_on = forms.ModelChoiceField(
        queryset=Dac6Disclosure.objects.exclude(arrangement_id="", received_arrangement_id="")
        .select_related("reporting_fi").order_by("-created_at"),
        required=False, widget=forms.Select(attrs={**_INPUT, "id": "id_based_on"}),
        empty_label="— None - type the IDs —", label="Follows Disclosure")
    arrangement_id = forms.CharField(max_length=17, required=False, label="ArrangementID",
                                     widget=forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. CYA20261105ABC123",
                                                                   "style": "text-transform: uppercase;"}))
    disclosure_id = forms.CharField(max_length=17, required=False, label="DisclosureID",
                                    widget=forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. CYD20261105XYZ789",
                                                                  "style": "text-transform: uppercase;"}))
    trigger_date = forms.DateField(required=False, label="Trigger Date",
                                   widget=forms.DateInput(attrs={**_INPUT, "type": "date"}),
                                   help_text="When the arrangement was made available or ready, its first step "
                                             "was made, or the advice was given. The deadline is counted from it.")

    def clean_arrangement_id(self):
        return clean_arrangement_id(self.cleaned_data.get("arrangement_id"))

    def clean_disclosure_id(self):
        return clean_disclosure_id(self.cleaned_data.get("disclosure_id"))

    def clean(self):
        cleaned = super().clean()
        fi, in_value = cleaned.get("reporting_fi"), cleaned.get("sending_company_in")
        if fi:
            tins = list(fi.ins.filter(in_type="TIN").values_list("in_value", flat=True))
            if not tins:
                raise forms.ValidationError(f"{fi.name} has no TIN registered - add one to it first.")
            if in_value and in_value not in tins:
                raise forms.ValidationError("The selected TIN is not one of the intermediary's.")
            if not fi.address_is_split:
                raise forms.ValidationError(f"{fi.name}'s address has no City yet - edit it, complete the "
                                            f"address and save.")
        kind, based = cleaned.get("kind"), cleaned.get("based_on")
        arr, dis = cleaned.get("arrangement_id") or "", cleaned.get("disclosure_id") or ""
        if based:
            arr = arr or based.known_arrangement_id
            if kind == "correction":
                dis = dis or based.known_disclosure_id
        if kind == "new":
            arr, dis = "", ""
            cleaned["based_on"] = None
        elif kind == "subsequent":
            dis = ""
            if not arr:
                self.add_error("arrangement_id", "Give the ArrangementID - or pick the disclosure it follows.")
        elif kind == "correction":
            if not arr:
                self.add_error("arrangement_id", "Give the ArrangementID - or pick the disclosure it corrects.")
            if not dis:
                self.add_error("disclosure_id", "Give the DisclosureID of the disclosure being corrected.")
        cleaned["arrangement_id"], cleaned["disclosure_id"] = arr, dis
        return cleaned


class Dac6WorkbookUploadForm(forms.Form):
    workbook = forms.FileField(label="DAC6 workbook (.xlsx)",
                               widget=forms.FileInput(attrs={"class": "form-control-file", "accept": ".xlsx"}))  # RA66 - as CRS

    def clean_workbook(self):
        f = self.cleaned_data["workbook"]
        if not f.name.lower().endswith(".xlsx"):
            raise forms.ValidationError("Upload the .xlsx workbook.")
        if f.size > 10 * 1024 * 1024:
            raise forms.ValidationError("The workbook is over 10 MB.")
        return f


class Dac6RecordIdsForm(forms.Form):
    """The IDs from the Tax Department's email."""
    arrangement_id = forms.CharField(max_length=17, label="ArrangementID",
                                     widget=forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. CYA20261105ABC123",
                                                                   "style": "text-transform: uppercase;"}))
    disclosure_id = forms.CharField(max_length=17, label="DisclosureID",
                                    widget=forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. CYD20261105XYZ789",
                                                                  "style": "text-transform: uppercase;"}))
    notes = forms.CharField(required=False, label="Notes", widget=forms.Textarea(attrs={**_INPUT, "rows": 2}))  # logged, not replaced (RA66)

    def clean_arrangement_id(self):
        v = clean_arrangement_id(self.cleaned_data.get("arrangement_id"))
        if not v:
            raise forms.ValidationError("Required.")
        return v

    def clean_disclosure_id(self):
        v = clean_disclosure_id(self.cleaned_data.get("disclosure_id"))
        if not v:
            raise forms.ValidationError("Required.")
        return v
