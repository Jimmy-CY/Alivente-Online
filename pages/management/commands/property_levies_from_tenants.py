"""property_levies_from_tenants - RA69, 11 Dec 2026.

Sets each property's Monthly Levy (props.prop_levies) from its current
lease: the lease covering today, else the next lease to start. A property
with no current or future lease is left empty. A DRY RUN unless --apply;
it only fills properties whose levy is still empty (--overwrite to replace).
Leases are not changed - they already hold these values.

    python manage.py property_levies_from_tenants            # dry run: the list
    python manage.py property_levies_from_tenants --apply    # write
"""
from datetime import date

from django.core.management.base import BaseCommand

from pages.models import props, tenant


class Command(BaseCommand):
    help = "Fill each property's Monthly Levy from its current lease. Dry run unless --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write the levies.")
        parser.add_argument("--overwrite", action="store_true",
                            help="Also replace a levy already set on a property.")

    def handle(self, *args, **opts):
        today = date.today()
        rows, changes = [], 0
        for p in props.objects.all().order_by("prop_country", "prop_name"):
            leases = list(tenant.objects.filter(prop=p))
            current = [l for l in leases if l.tenant_lease_start_date and l.tenant_lease_end_date
                       and l.tenant_lease_start_date <= today <= l.tenant_lease_end_date]
            future = [l for l in leases if l.tenant_lease_start_date and l.tenant_lease_start_date > today]
            src, how = None, ""
            if current:
                src, how = max(current, key=lambda l: l.tenant_lease_start_date), "current lease"
            elif future:
                src, how = min(future, key=lambda l: l.tenant_lease_start_date), "next lease"
            levy = (src.tenant_levies or 0) if src else None
            note = ""
            if src is None:
                note = "no current or future lease - left empty" if leases else "no leases (seasonal) - left empty"
            others = sorted({(l.tenant_levies or 0) for l in current + future if l is not src})
            others = [o for o in others if o != levy]
            if others:
                note = (note + "; " if note else "") + "other current/future lease(s) at " + ", ".join(
                    "EUR %s" % o for o in others) + " - they take this levy next time the property is saved"
            already = p.prop_levies
            action = "-"
            if levy is not None:
                if already is None or (opts["overwrite"] and already != levy):
                    action = "set" if opts["apply"] else "would set"
                    changes += 1
                    if opts["apply"]:
                        p.prop_levies = levy
                        p.save(update_fields=["prop_levies"])
                elif already != levy:
                    action = "kept EUR %s (use --overwrite)" % already
                else:
                    action = "already set"
            src_txt = ("%s, %s to %s" % (src.tenant_name, src.tenant_lease_start_date, src.tenant_lease_end_date)
                       if src else "")
            rows.append((p.prop_name or "Property %s" % p.prop_id, p.prop_country or "",
                         "EUR %s" % levy if levy is not None else "(empty)", how, src_txt, action, note))
        w = [max(len(str(r[i])) for r in rows + [("Property", "Country", "Levy", "From", "Lease", "Action", "")])
             for i in range(6)]
        head = ("Property", "Country", "Levy", "From", "Lease", "Action")
        self.stdout.write("  ".join(h.ljust(w[i]) for i, h in enumerate(head)))
        self.stdout.write("  ".join("-" * w[i] for i in range(6)))
        for r in rows:
            self.stdout.write("  ".join(str(r[i]).ljust(w[i]) for i in range(6)) + (("   NOTE: " + r[6]) if r[6] else ""))
        if opts["apply"]:
            self.stdout.write(self.style.SUCCESS("Done. %d propert%s updated." % (changes, "y" if changes == 1 else "ies")))
        else:
            self.stdout.write("Dry run - %d propert%s would be updated. Run again with --apply to write."
                              % (changes, "y" if changes == 1 else "ies"))
