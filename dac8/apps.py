"""dac8 - DAC8 (CARF) Reporting (RA57, 8 Dec 2026).

The third Compliance module beside CRS and FATCA: crypto-asset reporting
under DAC8, the EU's version of the OECD Crypto-Asset Reporting Framework,
in the OECD CARF XML Schema (v1.4 files). Built as FATCA was: it shares
crs's Reporting FI list (the Reporting Crypto-Asset Service Providers) and
reuses crs's screens and services; only DAC8's own rules live here.
"""
from django.apps import AppConfig


class Dac8Config(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "dac8"
    verbose_name = "DAC8 (CARF) Reporting"
