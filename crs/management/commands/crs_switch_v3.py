"""
RA44, 4 Dec 2026 - switch every country to CRS XML Schema v3.0 and apply
each authority's own rules.

    python manage.py crs_switch_v3            # dry run: lists every change
    python manage.py crs_switch_v3 --apply    # makes them

Every country goes to v3.0 with amounts in 2 decimals (the OECD standard);
the full country list is kept. The four authorities we report to also get
their file layout, references, deadline and notes (researched Dec 2026 -
see Help, "Each authority's rules"). A field is only changed when it
differs, and nothing is changed without --apply.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from crs.models import CountryConfiguration


EVERY_COUNTRY = {
    "oecd_version": "3.0",
    "amount_decimals": 2,
}

# The authorities' own rules.
AUTHORITY_RULES = {
    "CY": dict(
        receiving_country_strategy="split_by_residence",
        deadline_day=30, deadline_month=6,
        authority_notes=(
            "Tax Department: one file per receiving country. v2.0 accepted until "
            "13 Dec 2026; the service is off 14 Dec 2026 - 17 Jan 2027; v3.0 only "
            "from 18 Jan 2027. MessageRefId TIN.YYYY_serial, unique across years. "
            "A TIN is required for new accounts."),
    ),
    "GB": dict(
        receiving_country_strategy="combined_domestic",
        deadline_day=31, deadline_month=5,
        authority_notes=(
            "HMRC: one return per FI, amended (v3.0) schema only. The old service "
            "closed 15 Dec 2026; the new service opens in 2027 - its file rules "
            "were not yet published (Dec 2026), so references use the OECD default."),
    ),
    "MU": dict(
        receiving_country_strategy="combined_domestic",
        one_upload_per_year=True,
        authority_notes=(
            "MRA: one file with every jurisdiction, one upload a year. Refuses "
            "' * -- # & \" < > (removed for every country since RA44). The TAN is "
            "probably the SendingCompanyIN (not confirmed). Deadline not confirmed."),
    ),
    "VU": dict(
        receiving_country_strategy="combined_domestic",
        deadline_day=31, deadline_month=5,
        message_ref_id_template="VU[YEAR][SENDING_FI_IN].[SEQ]",
        fi_doc_ref_id_template="VU[YEAR][SENDING_FI_IN].[SEQ]",
        account_doc_ref_id_template="VU[YEAR][SENDING_FI_IN].[SEQ]",
        authority_notes=(
            "MDES: one combined file, Transmitting = Receiving = VU. "
            "SendingCompanyIN must be the TIN of the entity logged in. "
            "MessageRefId and DocRefIds: VU + year + TIN + '.' + running number "
            "(VU2026P12345.000001). Only partner jurisdictions are accepted. "
            "Registration 1 Feb - 31 Mar."),
    ),
}

# Fixes to live data found on the way.
CURRENCY_FIXES = {"IE": "EUR", "IM": "GBP"}


def target_for(code):
    """Every setting `code` should end up with."""
    want = dict(EVERY_COUNTRY)
    want.update(AUTHORITY_RULES.get(code, {}))
    if code in CURRENCY_FIXES:
        want["default_currency"] = CURRENCY_FIXES[code]
    return want


def changes_for(cfg):
    """[(field, old, new)] for the fields that differ."""
    out = []
    for name, new in target_for(cfg.country_code).items():
        old = getattr(cfg, name)
        if old != new:
            out.append((name, old, new))
    return out


def _show(v):
    s = repr(v) if not isinstance(v, str) else v
    return s if len(s) <= 60 else s[:57] + "..."


class Command(BaseCommand):
    help = "Switch every country to CRS XML v3.0 and apply each authority's rules (dry run unless --apply)."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true",
                            help="Make the changes. Without it nothing is written.")

    def handle(self, *args, **options):
        apply = options["apply"]
        countries = list(CountryConfiguration.objects.order_by("country_code"))
        changed = 0
        self.stdout.write(("APPLYING" if apply else "DRY RUN - nothing is written") +
                          f" - {len(countries)} countries\n")
        with transaction.atomic():
            for cfg in countries:
                diff = changes_for(cfg)
                if not diff:
                    self.stdout.write(f"  {cfg.country_code}  {cfg.country_name}: already set")
                    continue
                changed += 1
                self.stdout.write(f"  {cfg.country_code}  {cfg.country_name}:")
                for name, old, new in diff:
                    self.stdout.write(f"      {name}: {_show(old)}  ->  {_show(new)}")
                if apply:
                    for name, _old, new in diff:
                        setattr(cfg, name, new)
                    cfg.save()
        missing = sorted(set(AUTHORITY_RULES) - {c.country_code for c in countries})
        for code in missing:
            self.stdout.write(f"  {code}: not on this system - add it, then run this again")
        verb = "changed" if apply else "would change"
        self.stdout.write(self.style.SUCCESS(f"\n{changed} countr{'y' if changed == 1 else 'ies'} {verb}."))
