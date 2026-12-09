"""dac6 - DAC6 Reporting (RA62, 9 Dec 2026).

The fourth Compliance module beside CRS, FATCA and DAC8: mandatory disclosure
of reportable cross-border arrangements under DAC6 (Directive 2018/822/EU),
in the EU DAC6 XML Schema (v4.04, the version Cyprus's Ariadni portal takes
since 5 August 2021). Unlike the others it is one arrangement per file, not
a year of accounts: an intermediary fills one workbook per arrangement.

The intermediaries are crs.ReportingFI - the one shared list.
"""
from django.apps import AppConfig


class Dac6Config(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "dac6"
    verbose_name = "DAC6 Reporting"
