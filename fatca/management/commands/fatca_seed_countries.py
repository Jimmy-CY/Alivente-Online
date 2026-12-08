"""fatca_seed_countries - RA51, 8 Dec 2026.

Seeds the FATCA country configurations - Cyprus only to start (Demetri,
8 Dec 2026: "At present, only Cyprus"). Idempotent (update_or_create).
RA53 - Cyprus's placeholder TIN codes (IRS Notice 2023-11).

A DRY RUN unless --apply: it prints what it would create or change.

    python manage.py fatca_seed_countries            # dry run
    python manage.py fatca_seed_countries --apply    # write
"""
from django.core.management.base import BaseCommand

from fatca.models import FatcaCountryConfiguration

COUNTRIES = [
    dict(
        country_code="CY", country_name="Cyprus", is_active=True,
        schema_version="2.0.1", iga_model="1",
        files_go_to="Cyprus Tax Department (FATCA/CRS e-service)",
        # RA53 - the IRS Notice 2023-11 codes, as the Tax Department published
        # them (20 Feb 2023); still in use for 2025-2027 (IRS Notice 2024-78).
        placeholder_tins=("000222111, 222222222, 333333333, 444444444, 555555555, "
                          "666666666, 777777777, 999999999"),
        tin_regex=r"^[0-9]{9}$",
        message_ref_id_template="[GIIN]_[YEAR]_[UUID]",
        fi_doc_ref_id_template="[GIIN].[UUID]",
        account_doc_ref_id_template="[GIIN].[UUID]",
        output_filename_template="[GIIN]_FATCA_[YEAR].xml",
        default_currency="EUR", amount_decimals=2, one_upload_per_year=False,
        deadline_day=30, deadline_month=6,
        authority_notes=(
            "Model 1 IGA: the FI uploads the XML to the Tax Department, which passes it "
            "to the IRS - no IDES packet. The GIIN identifies the FI. Deadline as CRS "
            "(30 June); confirm each year's announcement. Placeholder TIN codes: the IRS "
            "codes of Notice 2023-11, published by the Tax Department on 20 Feb 2023 and "
            "extended to 2025-2027 by IRS Notice 2024-78; only for pre-existing accounts "
            "(a new account without a US TIN uses 999999999), and a date of birth is "
            "required with a code."),
    ),
]


class Command(BaseCommand):
    help = "Seed the FATCA country configurations (Cyprus). Dry run unless --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write the changes.")

    def handle(self, *args, **opts):
        apply = opts["apply"]
        changes = 0
        for cfg in COUNTRIES:
            code = cfg["country_code"]
            row = FatcaCountryConfiguration.objects.filter(country_code=code).first()
            if row is None:
                changes += 1
                self.stdout.write(f"  {code}: would be created" if not apply else f"  {code}: created")
                if apply:
                    FatcaCountryConfiguration.objects.create(**cfg)
                continue
            diff = [k for k, v in cfg.items() if getattr(row, k) != v]
            if not diff:
                self.stdout.write(f"  {code}: already set - no change")
                continue
            changes += 1
            self.stdout.write(f"  {code}: {'updated' if apply else 'would update'} {', '.join(diff)}")
            if apply:
                for k in diff:
                    setattr(row, k, cfg[k])
                row.save()
        if apply:
            self.stdout.write(self.style.SUCCESS(f"Done. {changes} change(s) written."))
        else:
            self.stdout.write(f"Dry run - {changes} change(s) would be written. "
                              "Run again with --apply to write them.")
