"""dac8_seed_countries - RA57, 8 Dec 2026.

Seeds the DAC8 (CARF) country configurations - Cyprus to start. A DRY RUN
unless --apply; running it again changes nothing.

    python manage.py dac8_seed_countries            # dry run
    python manage.py dac8_seed_countries --apply    # write
"""
from django.core.management.base import BaseCommand

from dac8.models import Dac8CountryConfiguration

COUNTRIES = [
    dict(
        country_code="CY", country_name="Cyprus", is_active=True,
        schema_version="1.4", receiving_country_strategy="split_by_residence",
        files_go_to="Cyprus Tax Department (system to be announced)",
        tin_regex="",
        message_ref_id_template="[SENDING_FI_IN].[YEAR]_[UUID]",
        fi_doc_ref_id_template="[SENDING_FI_IN].[YEAR]_[YYYYMMDDHHMM]_[UUID]",
        account_doc_ref_id_template="[SENDING_FI_IN].[YEAR]_[YYYYMMDDHHMM]_[UUID]",
        output_filename_template="[RECEIVING_COUNTRY]_[SENDING_FI_IN]_CARF_[YEAR].xml",
        default_currency="EUR", amount_decimals=2, one_upload_per_year=False,
        deadline_day=30, deadline_month=6,
        authority_notes=(
            "DAC8 Law of 2026 (in force April 2026): crypto-asset reporting by Reporting "
            "Crypto-Asset Service Providers (MiCA-licensed CASPs and crypto-asset operators "
            "with a Cyprus nexus) from 1 January 2026. First report: calendar year 2026, by "
            "30 June 2027. The Tax Department publishes the OECD CARF XML Schema and its "
            "July 2025 user guide; its submission system and technical specifications are "
            "still to be announced. One file per receiving country, as CRS - to be confirmed."),
    ),
]


class Command(BaseCommand):
    help = "Seed the DAC8 (CARF) country configurations (Cyprus). Dry run unless --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write the changes.")

    def handle(self, *args, **opts):
        apply = opts["apply"]
        changes = 0
        for cfg in COUNTRIES:
            code = cfg["country_code"]
            row = Dac8CountryConfiguration.objects.filter(country_code=code).first()
            if row is None:
                changes += 1
                self.stdout.write(f"  {code}: created" if apply else f"  {code}: would be created")
                if apply:
                    Dac8CountryConfiguration.objects.create(**cfg)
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
