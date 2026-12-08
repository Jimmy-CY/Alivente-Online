"""
crs.forms — Forms for the CRS module.

CountryConfigurationForm    — Add/Edit for Country Configurations.
ReportingFIForm + FormSet   — Add/Edit for Reporting FIs.
SubmissionStartForm         — Create a new draft Submission.
SubmissionHeaderForm        — Edit Message Header fields on a draft.
SubmissionExcelUploadForm   — Upload (or replace) the customer-data Excel.
"""
import re

from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory

from crs.models import (
    CountryConfiguration,
    ReportingFI,
    ReportingFIIN,
    Submission,
)


_INPUT     = {"class": "form-control"}
_INPUT_2CH = {"class": "form-control", "maxlength": "2",
              "style": "text-transform: uppercase;"}
_INPUT_3CH = {"class": "form-control", "maxlength": "3",
              "style": "text-transform: uppercase;"}


# ---------------------------------------------------------------------------
# CountryConfiguration
# ---------------------------------------------------------------------------
class CountryConfigurationForm(forms.ModelForm):
    class Meta:
        model = CountryConfiguration
        fields = [
            "country_code", "country_name", "is_active",
            "oecd_version", "receiving_country_strategy",
            "default_currency", "tin_regex",
            "message_ref_id_template", "fi_doc_ref_id_template",
            "account_doc_ref_id_template", "output_filename_template",
            # RA44 - the authority's own rules
            "amount_decimals", "one_upload_per_year",
            "deadline_day", "deadline_month", "authority_notes",
        ]
        widgets = {
            "country_code":               forms.TextInput(attrs={**_INPUT_2CH, "placeholder": "e.g. CY"}),
            "country_name":               forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. Cyprus"}),
            "is_active":                  forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "oecd_version":               forms.TextInput(attrs={**_INPUT, "placeholder": "2.0 or 3.0"}),
            "receiving_country_strategy": forms.Select(attrs=_INPUT),
            "default_currency":           forms.TextInput(attrs={**_INPUT_3CH, "placeholder": "e.g. EUR"}),
            "tin_regex":                  forms.TextInput(attrs={**_INPUT, "placeholder": "Optional"}),
            "message_ref_id_template":     forms.TextInput(attrs=_INPUT),
            "fi_doc_ref_id_template":      forms.TextInput(attrs=_INPUT),
            "account_doc_ref_id_template": forms.TextInput(attrs=_INPUT),
            "output_filename_template":    forms.TextInput(attrs=_INPUT),
            "amount_decimals":             forms.Select(attrs=_INPUT),
            "one_upload_per_year":         forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "deadline_day":                forms.NumberInput(attrs={**_INPUT, "min": 1, "max": 31, "placeholder": "e.g. 30"}),
            "deadline_month":              forms.NumberInput(attrs={**_INPUT, "min": 1, "max": 12, "placeholder": "e.g. 6"}),
            "authority_notes":             forms.Textarea(attrs={**_INPUT, "rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # RA42 - say what the two values do (form text, so no migration).
        self.fields["oecd_version"].help_text = (
            "2.0 or 3.0 - the CRS XML Schema this country's files are written in. "
            "3.0 is the amended CRS (every authority from January 2027)."
        )
        if self.instance and self.instance.pk:
            self.fields["country_code"].disabled = True
            self.fields["country_code"].help_text = (
                "Country code cannot be changed after creation."
            )

    def clean_country_code(self):
        value = self.cleaned_data.get("country_code", "")
        if self.instance and self.instance.pk:
            return self.instance.country_code
        return value.upper().strip()

    def clean(self):
        """RA44 - a deadline needs both parts, and a real date."""
        data = super().clean()
        d, m = data.get("deadline_day"), data.get("deadline_month")
        if (d is None) != (m is None):
            raise forms.ValidationError("Give both the deadline day and month, or neither.")
        if d is not None:
            import datetime as _dt
            try:
                _dt.date(2027, m, d)
            except ValueError:
                raise forms.ValidationError("The deadline day and month aren't a real date.")
        return data

    def clean_default_currency(self):
        return self.cleaned_data.get("default_currency", "").upper().strip()

    # RA42, 3 Dec 2026 - the version picks the XML the builder writes, so
    # only the two it can write are accepted ("2" and "3" are read as such).
    OECD_VERSIONS = ("2.0", "3.0")

    def clean_oecd_version(self):
        value = (self.cleaned_data.get("oecd_version") or "").strip()
        value = {"2": "2.0", "3": "3.0"}.get(value, value)
        if value not in self.OECD_VERSIONS:
            raise forms.ValidationError(
                "Enter 2.0 (CRS XML Schema v2.0) or 3.0 (the amended CRS, Schema v3.0).")
        return value


# ---------------------------------------------------------------------------
# ReportingFI + ReportingFIIN
# ---------------------------------------------------------------------------
class ReportingFIForm(forms.ModelForm):
    class Meta:
        model = ReportingFI
        fields = [
            "name", "name_type",
            "res_country_code",
            "address_country_code", "address_type",
            # RA60 - the address in parts; address_free is built from them on
            # save (CRS and FATCA write it; DAC8 writes the parts).
            "addr_street", "addr_building", "addr_more", "addr_postcode", "addr_city",
            "contact",
            "is_active",
        ]
        widgets = {
            "name":                 forms.TextInput(attrs={**_INPUT, "placeholder": "Legal name of the FI"}),
            "name_type":            forms.Select(attrs=_INPUT),
            "res_country_code":     forms.TextInput(attrs={**_INPUT_2CH, "placeholder": "e.g. CY"}),
            "address_country_code": forms.TextInput(attrs={**_INPUT_2CH, "placeholder": "e.g. CY"}),
            "address_type":         forms.Select(attrs=_INPUT),
            "addr_street":          forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. Kalimnou"}),
            "addr_building":        forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. 1"}),
            "addr_more":            forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. Q Merito Building, Office 601"}),
            "addr_postcode":        forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. 6037"}),
            "addr_city":            forms.TextInput(attrs={**_INPUT, "placeholder": "e.g. Larnaca"}),
            "contact":              forms.Textarea(attrs={**_INPUT, "rows": 2,
                                                          "placeholder": "Name, email, phone of CRS contact (optional)"}),
            "is_active":            forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_res_country_code(self):
        return self.cleaned_data.get("res_country_code", "").upper().strip()

    def clean_address_country_code(self):
        return self.cleaned_data.get("address_country_code", "").upper().strip()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # RA60 - the city is what every module needs; saving the form is
        # what converts an older FI to the parts.
        self.fields["addr_city"].required = True
        self.fields["addr_city"].error_messages["required"] = (
            "Enter the city - press Split address to fill the parts from the old address.")

    def save(self, commit=True):
        """RA60 - build the one-line address CRS and FATCA write from the parts."""
        fi = super().save(commit=False)
        fi.address_free = fi.compose_address()
        if commit:
            fi.save()
        return fi


class ReportingFIINForm(forms.ModelForm):
    class Meta:
        model = ReportingFIIN
        fields = ["in_type", "in_value", "issued_by"]
        widgets = {
            "in_type":   forms.Select(attrs=_INPUT),
            "in_value":  forms.TextInput(attrs={**_INPUT, "placeholder": "IN value"}),
            "issued_by": forms.TextInput(attrs={**_INPUT_2CH, "placeholder": "e.g. CY"}),
        }

    def clean_issued_by(self):
        return self.cleaned_data.get("issued_by", "").upper().strip()

    def clean(self):
        # RA52, 8 Dec 2026 - a GIIN (the IRS number FATCA needs) has one
        # shape: XXXXXX.XXXXX.XX.XXX - letters and digits, then a 2-letter
        # category, then 3 digits. Stored in capitals.
        data = super().clean()
        if data.get("in_type") == "GIIN" and data.get("in_value"):
            v = data["in_value"].strip().upper()
            if not GIIN_RE.match(v):
                self.add_error("in_value", "A GIIN looks like 98Q96B.00000.LE.250 "
                                           "(6 letters or digits, 5, 2 letters, 3 digits, with dots).")
            else:
                data["in_value"] = v
        return data


GIIN_RE = re.compile(r"^[A-Z0-9]{6}\.[A-Z0-9]{5}\.[A-Z]{2}\.[0-9]{3}$")


class BaseReportingFIINFormSet(BaseInlineFormSet):
    """RA52 - at most one GIIN per FI: FATCA files under exactly one."""

    def clean(self):
        super().clean()
        giins = [f for f in self.forms
                 if getattr(f, "cleaned_data", None) and not f.cleaned_data.get("DELETE")
                 and f.cleaned_data.get("in_type") == "GIIN" and f.cleaned_data.get("in_value")]
        if len(giins) > 1:
            raise forms.ValidationError("An FI has one GIIN - remove the extra one.")


ReportingFIINFormSet = inlineformset_factory(
    ReportingFI,
    ReportingFIIN,
    form=ReportingFIINForm,
    formset=BaseReportingFIINFormSet,
    extra=1,
    can_delete=True,
)


# ---------------------------------------------------------------------------
# Submission — start
# ---------------------------------------------------------------------------
class SubmissionStartForm(forms.Form):
    """Create a draft Submission. The IN dropdown is populated client-side
    based on the selected FI's TINs; server-side validation here ensures
    the submitted IN value is in fact one of that FI's registered TINs."""

    reporting_fi = forms.ModelChoiceField(
        queryset=ReportingFI.objects.filter(is_active=True).order_by("name"),
        widget=forms.Select(attrs={**_INPUT, "id": "id_fi"}),
        empty_label="— Select FI —",
        label="Reporting FI",
    )
    country_config = forms.ModelChoiceField(
        queryset=CountryConfiguration.objects.filter(is_active=True).order_by("country_code"),
        widget=forms.Select(attrs=_INPUT),
        empty_label="— Select Country —",
        label="Country",
    )
    year = forms.IntegerField(
        min_value=2014, max_value=2099,
        label="Reporting Year",
    )
    sending_company_in = forms.CharField(
        max_length=200,
        widget=forms.Select(attrs={**_INPUT, "id": "id_sending_in"}),
        label="Sending Company IN (TIN)",
    )
    is_nil_return = forms.BooleanField(
        required=False,
        label="Nil return — no accounts to report",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input",
                                          "id": "id_is_nil_return"}),
    )

    def clean(self):
        cleaned = super().clean()
        fi = cleaned.get("reporting_fi")
        in_value = cleaned.get("sending_company_in")
        if fi and in_value:
            valid_tins = list(
                fi.ins.filter(in_type="TIN").values_list("in_value", flat=True)
            )
            if not valid_tins:
                raise forms.ValidationError(
                    f"FI '{fi.name}' has no TIN registered. CRS requires a TIN — "
                    f"please add one to the FI before starting a submission."
                )
            if in_value not in valid_tins:
                raise forms.ValidationError(
                    "Selected IN is not a registered TIN of the chosen FI."
                )
        return cleaned


# ---------------------------------------------------------------------------
# Submission — edit Message Header
# ---------------------------------------------------------------------------
class _SelectWithDisabledChoices(forms.Select):
    """Select widget that renders specific option values with `disabled=disabled`
    so they appear in the dropdown (greyed-out, not clickable) but cannot be
    submitted. Used to keep future-MVP options visible in the UI while limiting
    selectable values to what the current iteration supports."""

    def __init__(self, *args, disabled_values=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.disabled_values = set(disabled_values)

    def create_option(self, name, value, label, selected, index,
                      subindex=None, attrs=None):
        option = super().create_option(
            name, value, label, selected, index,
            subindex=subindex, attrs=attrs,
        )
        if str(value) in self.disabled_values:
            option["attrs"]["disabled"] = "disabled"
        return option


class SubmissionHeaderForm(forms.ModelForm):
    """Editable Message Header fields. message_ref_id is intentionally
    excluded — it's minted at draft creation and immutable per spec."""

    class Meta:
        model = Submission
        # NOTE: `warning` is intentionally omitted from the UI for now. The
        # model field remains on Submission so the XML generator can still
        # emit a <Warning> element if a value is set programmatically; it's
        # just not editable from this form.
        fields = [
            "transmitting_country",
            "receiving_country",
            "document_type",
            "message_type",
            "corr_message_ref_id",
        ]
        widgets = {
            "transmitting_country": forms.TextInput(attrs=_INPUT_2CH),
            "receiving_country":    forms.TextInput(attrs=_INPUT_2CH),
            # MVP supports only OECD1; OECD0/2/3 are shown greyed-out to signal
            # they exist in the spec but aren't selectable in this iteration.
            "document_type":        _SelectWithDisabledChoices(
                                        attrs=_INPUT,
                                        disabled_values=["OECD0", "OECD2", "OECD3"]),
            # MVP supports only CRS701; CRS702/703 shown greyed-out for the
            # same reason.
            "message_type":         _SelectWithDisabledChoices(
                                        attrs=_INPUT,
                                        disabled_values=["CRS702", "CRS703"]),
            "corr_message_ref_id":  forms.TextInput(attrs={**_INPUT,
                                                           "placeholder": "Only used for CRS702 corrections — leave empty for CRS701"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Transmitting Country is always the FI's residence country (set at
        # draft creation in submission_start). Lock it from edits.
        self.fields["transmitting_country"].disabled = True

        # Receiving Country behavior follows the country's filing strategy:
        #   combined_domestic → mirrors Transmitting, locked but visible.
        #   split_by_residence → removed entirely; XML generator sets RC per
        #     file based on each account holder's tax residence.
        strategy = "combined_domestic"
        if self.instance and self.instance.country_config_id:
            strategy = self.instance.country_config.receiving_country_strategy

        if strategy == "split_by_residence":
            del self.fields["receiving_country"]
        else:
            self.fields["receiving_country"].disabled = True
        # Nil returns are CRS703 by definition — lock the indicator so it can't
        # be switched away from the value set at draft creation. Disabled
        # ModelForm fields keep their initial (model) value, so save() won't
        # clobber it.
        if self.instance and self.instance.is_nil_return:
            self.fields["message_type"].disabled = True
            self.fields["document_type"].disabled = True   # nil is always OECD1

    def clean_transmitting_country(self):
        return self.cleaned_data.get("transmitting_country", "").upper().strip()

    def clean_receiving_country(self):
        return self.cleaned_data.get("receiving_country", "").upper().strip()


# ---------------------------------------------------------------------------
# Submission — Excel upload
# ---------------------------------------------------------------------------
class SubmissionExcelUploadForm(forms.ModelForm):
    """Upload the customer-data Excel file. Validated for type + size."""

    MAX_BYTES = 25 * 1024 * 1024  # 25 MB

    class Meta:
        model = Submission
        fields = ["uploaded_excel"]
        widgets = {
            "uploaded_excel": forms.FileInput(attrs={
                "class": "form-control-file",
                "accept": ".xlsx,.xls",
            }),
        }

    def clean_uploaded_excel(self):
        f = self.cleaned_data.get("uploaded_excel")
        if f and hasattr(f, "name"):
            if not f.name.lower().endswith((".xlsx", ".xls")):
                raise forms.ValidationError("File must be a .xlsx or .xls spreadsheet.")
            if f.size > self.MAX_BYTES:
                raise forms.ValidationError(
                    f"File too large ({f.size // (1024*1024)} MB) — max 25 MB."
                )
        return f