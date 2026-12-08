"""fatca - FATCA Reporting (RA51, 8 Dec 2026).

The sister of crs: US accounts reported under FATCA, in the IRS FATCA XML
Schema v2.0.1. It shares crs's Reporting Financial Institutions and reuses
crs's screens and services; only FATCA's own rules and codes live here.
"""
from django.apps import AppConfig


class FatcaConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "fatca"
    verbose_name = "FATCA Reporting"
