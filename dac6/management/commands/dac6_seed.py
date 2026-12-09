"""dac6_seed - RA62, 9 Dec 2026.

Seeds DAC6: the Cyprus country configuration and the 26 hallmarks the DAC6
XML Schema v4.04 codes (DAC6A1 to DAC6E3), described in plain words from the
EU's XSD User Guide. A DRY RUN unless --apply; running it again changes
nothing. Edits made on screen are kept: an existing hallmark is only
updated with --apply --reset.

    python manage.py dac6_seed            # dry run
    python manage.py dac6_seed --apply    # write
"""
from django.core.management.base import BaseCommand

from dac6.models import Dac6CountryConfiguration, Dac6Hallmark

COUNTRIES = [
    dict(
        country_code="CY", country_name="Cyprus", is_active=True, schema_version="4.04",
        files_go_to="Cyprus Tax Department - DAC6 service on Ariadni",
        message_ref_id_template="[TRANSMITTING_COUNTRY]_[SENDING_FI_IN]_[YYYYMMDDHHMM]_[UUID]",
        output_filename_template="[TRANSMITTING_COUNTRY]_[SENDING_FI_IN]_DAC6_[YYYYMMDDHHMM].xml",
        default_currency="EUR", default_language="EN", reporting_days=30, tin_regex="",
        authority_notes=(
            "DAC6 Law in force from 1 January 2021. Intermediaries (or the relevant taxpayer) file "
            "within 30 days of the arrangement being made available or ready for implementation, the "
            "first step, or aid/advice given; marketable arrangements also need a report every 3 "
            "months. Files go through the DAC6 service on Ariadni in the EU DAC6 XML Schema v4.04 "
            "(from 5 August 2021). On a first report the ArrangementID and DisclosureID are left "
            "empty; the Tax Department emails both IDs, used for corrections and later disclosures "
            "on the same arrangement. Queries: DAC6@tax.mof.gov.cy."),
    ),
]

# code, label, category, needs main benefit test, needs explanation, description
HALLMARKS = [
    ("DAC6A1", "A1", "A", True, False,
     "The taxpayer or a participant agrees to keep confidential how the arrangement could secure a "
     "tax advantage, from other intermediaries or the tax authorities."),
    ("DAC6A2a", "A2a", "A", True, False,
     "The intermediary's fee (or interest or other charges) is set by the amount of the tax advantage."),
    ("DAC6A2b", "A2b", "A", True, False,
     "The intermediary's fee depends on whether a tax advantage is actually obtained - including "
     "refunding fees if it is not."),
    ("DAC6A3", "A3", "A", True, False,
     "Substantially standardised documentation or structure, available to more than one taxpayer "
     "without substantial customisation."),
    ("DAC6B1", "B1", "B", True, False,
     "Buying a loss-making company, stopping its main activity and using its losses to reduce tax."),
    ("DAC6B2", "B2", "B", True, False,
     "Converting income into capital, gifts or other revenue taxed lower or exempt."),
    ("DAC6B3", "B3", "B", True, False,
     "Circular transactions that round-trip funds through interposed entities, or transactions that "
     "offset or cancel each other."),
    ("DAC6C1a", "C1a", "C", False, False,
     "Deductible cross-border payments between associated enterprises where the recipient is not tax "
     "resident anywhere."),
    ("DAC6C1bi", "C1b(i)", "C", True, False,
     "Deductible cross-border payments between associated enterprises where the recipient's country "
     "has no corporate tax or a zero or almost-zero rate."),
    ("DAC6C1bii", "C1b(ii)", "C", False, False,
     "Deductible cross-border payments between associated enterprises where the recipient's country "
     "is on the EU or OECD list of non-cooperative jurisdictions."),
    ("DAC6C1c", "C1c", "C", True, False,
     "Deductible cross-border payments between associated enterprises fully exempt from tax where the "
     "recipient is resident."),
    ("DAC6C1d", "C1d", "C", True, False,
     "Deductible cross-border payments between associated enterprises under a preferential tax regime "
     "where the recipient is resident."),
    ("DAC6C2", "C2", "C", False, False,
     "Depreciation on the same asset claimed in more than one country."),
    ("DAC6C3", "C3", "C", False, False,
     "Relief from double taxation on the same income or capital claimed in more than one country."),
    ("DAC6C4", "C4", "C", False, False,
     "Transfers of assets with a material difference in the price treated as payable in the countries involved."),
    ("DAC6D1a", "D1a", "D", False, False,
     "Using an account, product or investment that is not (or claims not to be) a Financial Account "
     "but works like one, to avoid CRS-type reporting."),
    ("DAC6D1b", "D1b", "D", False, False,
     "Moving Financial Accounts or assets to, or using, countries that don't exchange Financial "
     "Account information with the taxpayer's country."),
    ("DAC6D1c", "D1c", "D", False, False,
     "Reclassifying income and capital into products or payments outside automatic exchange of information."),
    ("DAC6D1d", "D1d", "D", False, False,
     "Transferring or converting a Financial Institution, Financial Account or its assets into one not "
     "reported under automatic exchange."),
    ("DAC6D1e", "D1e", "D", False, False,
     "Using entities, arrangements or structures that remove, or claim to remove, the reporting of "
     "Account Holders or Controlling Persons."),
    ("DAC6D1f", "D1f", "D", False, False,
     "Undermining or exploiting weak due diligence by Financial Institutions, including countries with "
     "weak anti-money-laundering enforcement or transparency."),
    ("DAC6D1Other", "D1 Other", "D", False, True,
     "Another arrangement undermining automatic exchange of information or beneficial ownership not "
     "listed under D1 - explain it in 'D1 other information'."),
    ("DAC6D2", "D2", "D", False, False,
     "A non-transparent legal or beneficial ownership chain: structures without real economic activity "
     "(D2a), set up outside the beneficial owners' country (D2b), or whose beneficial owners are made "
     "unidentifiable (D2c)."),
    ("DAC6E1", "E1", "E", False, False, "Using unilateral safe harbour rules."),
    ("DAC6E2", "E2", "E", False, False,
     "Transferring hard-to-value intangibles between associated enterprises - no reliable comparables "
     "(E2a) or highly uncertain projections (E2b)."),
    ("DAC6E3", "E3", "E", False, False,
     "An intragroup cross-border transfer of functions, risks or assets where the transferor's projected "
     "EBIT over the next three years falls below 50% of what it would have been."),
]


class Command(BaseCommand):
    help = "Seed DAC6: Cyprus and the 26 hallmarks. Dry run unless --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write the changes.")
        parser.add_argument("--reset", action="store_true",
                            help="Also overwrite hallmarks edited on screen with the seed text.")

    def _upsert(self, model, key, cfg, apply, overwrite=True):
        row = model.objects.filter(**{key: cfg[key]}).first()
        if row is None:
            self.stdout.write(f"  {cfg[key]}: {'created' if apply else 'would be created'}")
            if apply:
                model.objects.create(**cfg)
            return 1
        diff = [k for k, v in cfg.items() if getattr(row, k) != v]
        if not diff or not overwrite:
            return 0
        self.stdout.write(f"  {cfg[key]}: {'updated' if apply else 'would update'} {', '.join(diff)}")
        if apply:
            for k in diff:
                setattr(row, k, cfg[k])
            row.save()
        return 1

    def handle(self, *args, **opts):
        apply, reset = opts["apply"], opts["reset"]
        changes = 0
        self.stdout.write("Countries:")
        for cfg in COUNTRIES:
            changes += self._upsert(Dac6CountryConfiguration, "country_code", cfg, apply)
        self.stdout.write("Hallmarks:")
        for i, (code, label, cat, mbt, expl, desc) in enumerate(HALLMARKS, start=1):
            cfg = dict(code=code, label=label, category=cat, needs_main_benefit=mbt,
                       needs_explanation=expl, description=desc, sort_order=i * 10)
            changes += self._upsert(Dac6Hallmark, "code", cfg, apply, overwrite=reset)
        if apply:
            self.stdout.write(self.style.SUCCESS(f"Done. {changes} change(s) written."))
        else:
            self.stdout.write(f"Dry run - {changes} change(s) would be written. "
                              "Run again with --apply to write them.")
