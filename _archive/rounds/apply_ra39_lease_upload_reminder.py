# -*- coding: utf-8 -*-
"""apply_ra39_lease_upload_reminder.py - round RA39, 30 Nov 2026.

RELEASE RA39 - THE NEW-LEASE UPLOAD REMINDER: FIVE DAYS OUT, UNTIL UPLOADED.

    - NEW, shipped beside this file: test_ra39_lease_upload_reminder.py.
    - check_lease_renewal_and_invoices.py: a lease marked New Lease Signed
      is reminded every day from five days before it ends up to its end
      date, unless the property's next lease is captured with its signed
      agreement uploaded. The email says what is missing for each lease and
      gives today's steps (Add New, then Manage Lease Agreements).
    - Tenants help: what New Lease Signed sets off.

Stands on RA38. Idempotent. Edits backed up to .bak_ra39. No migration.
    python apply_ra39_lease_upload_reminder.py --check
    python apply_ra39_lease_upload_reminder.py
"""

# --- CONSOLE ENCODING ----------------------------------- 16 Sep 2026 --
# This file prints text it read out of the templates, and some of that
# text is not ASCII - projects/project_task_list.html carries a Greek
# heading behind the language switch, and it will not be the last. On
# Windows, Python writes stdout as cp1252 whenever it is not a UTF-8
# console, and cp1252 cannot encode Greek: the print itself raises
# UnicodeEncodeError and the run dies part-way through. A crash blocks a
# push exactly as hard as a failure and says far less about why.
#
# So keep the encoding the console really has - forcing UTF-8 only moves
# the problem to whoever decodes us - and change the ERROR HANDLER, so a
# character the console cannot draw arrives as a question mark instead of
# ending the run. stderr too, because a traceback is a print as well.
# Guarded, because stdout is not always a stream that can be told.
# See test_console_encoding.py.
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    try:
        _stream.reconfigure(errors='replace')
    except Exception:
        pass
# ------------------------------------------------------------------------




import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SUFFIX = '.bak_ra39'
SHIPPED = ('test_ra39_lease_upload_reminder.py',)
RETIRED = ()
# (file, the text it holds now, what it becomes) - exact, line endings
# included.
EDITS = json.loads('[["pages/management/commands/check_lease_renewal_and_invoices.py", "            # Create plain text version\\n            text_body = f\\"\\"\\"Dear User,\\n\\nNEW LEASE AGREEMENT UPLOAD REQUIRED:\\n\\nThe following {\\"lease has\\" if lease_count == 1 else \\"leases have\\"} ended today and {\\"a new lease agreement needs\\" if lease_count == 1 else \\"new lease agreements need\\"} to be uploaded to the system:\\n\\n\\"\\"\\"\\n\\n            for lease in new_leases_to_upload:\\n                text_body += f\\"\\"\\"\\n- {lease[\'prop_name\']} ({lease[\'prop_country\']})\\n  Tenant: {lease[\'tenant_name\']}\\n  Previous Lease End Date: {lease[\'lease_end_date\']}\\n  \\u26a0\\ufe0f NEW LEASE AGREEMENT MUST BE UPLOADED TODAY\\n\\n\\"\\"\\"\\n\\n            text_body += \\"\\"\\"ACTION REQUIRED:\\nPlease log into the Alivente Online System at alivente.online and upload the new lease agreement document(s) immediately.\\n\\nSteps to Upload:\\n1. Navigate to the Tenants section\\n2. Find the tenant listed above\\n3. Click on \\"Edit Tenant\\"\\n4. Update the Lease Start Date, Lease End Date, Deposit, Rental and Renewal Status\\n5. Save the changes\\n6. Upload the new lease agreement in the \\"Administration --> Manage Lease Agreements\\" module\\n\\nBest regards,\\nAlivente Property Management System\\nAutomated Lease Management\\"\\"\\"\\n", "            text_body = \\"Dear User,\\\\n\\\\nNEW LEASE AGREEMENT UPLOAD REQUIRED:\\\\n\\\\n\\" + intro + \\"\\\\n\\\\n\\"\\n            for lease in new_leases_to_upload:\\n                text_body += (f\\"- {lease[\'prop_name\']} ({lease[\'prop_country\']})\\\\n\\"\\n                              f\\"  Tenant: {lease[\'tenant_name\']}\\\\n\\"\\n                              f\\"  Current lease ends: {lease.get(\'ends_label\', lease[\'lease_end_date\'])} - {lease.get(\'when\', \'\')}\\\\n\\"\\n                              f\\"  {lease.get(\'state\', \'\')}\\\\n\\\\n\\")\\n            text_body += \\"ACTION REQUIRED:\\\\nPlease log into alivente.online:\\\\n\\"\\n            for i, s in enumerate(steps, 1):\\n                text_body += \\"%d. %s\\\\n\\" % (i, s.replace(\'&rarr;\', \'-->\'))\\n            text_body += \\"\\\\n\\" + tail + \\"\\\\n\\\\nBest regards,\\\\nAlivente Property Management System\\\\nAutomated Lease Management\\"\\n"], ["pages/management/commands/check_lease_renewal_and_invoices.py", "                <p>Please log into the Alivente Online System at <a href=\\"https://alivente.online\\">alivente.online</a> and upload the new lease agreement document(s) immediately.</p>\\n                <br>\\n                <p><b>Steps to Upload:</b></p>\\n                <ol>\\n                    <li>Navigate to the Tenants section</li>\\n                    <li>Find the tenant listed above</li>\\n                    <li>Click on \\"Edit Tenant\\"</li>\\n                    <li>Update the Lease Start Date, Lease End Date, Deposit, Rental and Renewal Status</li>            \\n                    <li>Save the changes</li>\\n                    <li>Upload the new lease agreement in the \\"Administration --> Manage Lease Agreements\\" module</li>\\n                </ol>\\n", "                <p>Please log into <a href=\\"https://alivente.online\\">alivente.online</a>:</p>\\n                <ol>\\"\\"\\" + \'\'.join(\'<li>%s</li>\' % s for s in steps) + \\"\\"\\"</ol>\\n                <br>\\n                <p>\\"\\"\\" + tail + \\"\\"\\"</p>\\n"], ["pages/management/commands/check_lease_renewal_and_invoices.py", "                    Previous Lease End Date: {lease[\'lease_end_date\']}<br>\\n                    <span class=\\"urgent\\">\\u26a0\\ufe0f NEW LEASE AGREEMENT MUST BE UPLOADED TODAY</span>\\n                </li>\\"\\"\\"\\n\\n", "                    Current lease ends: {lease.get(\'ends_label\', lease[\'lease_end_date\'])} - <span{cls}>{when}</span><br>\\n                    {lease.get(\'state\', \'\')}\\n                </li>\\"\\"\\"\\n"], ["pages/management/commands/check_lease_renewal_and_invoices.py", "                <p>The following {\\"lease has\\" if lease_count == 1 else \\"leases have\\"} ended today and {\\"a new lease agreement needs\\" if lease_count == 1 else \\"new lease agreements need\\"} to be uploaded to the system:</p>\\n                <br>\\n                <ul>\\"\\"\\"\\n\\n            for lease in new_leases_to_upload:\\n", "                <p>\\"\\"\\" + intro + \\"\\"\\"</p>\\n                <br>\\n                <ul>\\"\\"\\"\\n            for lease in new_leases_to_upload:\\n                when = lease.get(\'when\', \'\')\\n                cls = \' class=\\"urgent\\"\' if lease.get(\'days_left\', 0) <= 0 else \'\'\\n"], ["pages/management/commands/check_lease_renewal_and_invoices.py", "            # Determine correct grammar\\n            lease_word = \\"Lease\\" if lease_count == 1 else \\"Leases\\"\\n            agreement_word = \\"Agreement\\" if lease_count == 1 else \\"Agreements\\"\\n\\n            msg[\'Subject\'] = f\\"URGENT: Upload New {lease_word} {agreement_word} ({lease_count})\\"\\n\\n            # Build HTML email body\\n            html_body = f\\"\\"\\"\\n            <html>\\n            <head>\\n            <style>\\n            p {{ margin: 0; padding: 0; }}\\n            ul {{ margin: 0; padding: 0; padding-left: 20px; }}\\n            li {{ margin: 0; padding: 0; margin-bottom: 15px; }}\\n            .urgent {{ color: #cc0000; font-weight: bold; }}\\n", "            # RA39 - a reminder from five days out; URGENT on the last day.\\n            urgent = any(l.get(\'days_left\', 0) <= 0 for l in new_leases_to_upload)\\n            agreement_word = \\"Agreement\\" if lease_count == 1 else \\"Agreements\\"\\n            msg[\'Subject\'] = (f\\"{\'URGENT\' if urgent else \'Reminder\'}: Upload New Lease \\"\\n                              f\\"{agreement_word} ({lease_count})\\")\\n            these = \\"This lease ends\\" if lease_count == 1 else \\"These leases end\\"\\n            intro = (f\\"{these} within the next {self.UPLOAD_REMINDER_DAYS} days and \\"\\n                     f\\"{\'is\' if lease_count == 1 else \'are\'} marked New Lease Signed, but the \\"\\n                     f\\"new lease and its signed agreement are not in the system yet:\\")\\n            steps = [\\n                \'Go to Tenants and click Add New.\',\\n                \'Capture the new lease for the property: tenant, lease start and end dates, rent, deposit and renewal details. Save.\',\\n                \'Go to Administration &rarr; Manage Lease Agreements and upload the signed agreement to the new lease.\',\\n            ]\\n            tail = (\\"This reminder is sent every day until the new lease is captured and its \\"\\n                    \\"agreement uploaded, up to the day the current lease ends.\\")\\n\\n            html_body = \\"\\"\\"\\n            <html>\\n            <head>\\n            <style>\\n            p { margin: 0; padding: 0; }\\n            ul { margin: 0; padding: 0; padding-left: 20px; }\\n            li { margin: 0; padding: 0; margin-bottom: 15px; }\\n            .urgent { color: #cc0000; font-weight: bold; }\\n"], ["pages/management/commands/check_lease_renewal_and_invoices.py", "    def get_new_leases_to_upload(self):\\n        \\"\\"\\"Get tenants with renewal status \'new_lease_signed\' where lease end date is today\\"\\"\\"\\n        today = date.today()\\n\\n        try:\\n            with connection.cursor() as cursor:\\n                cursor.execute(\\"\\"\\"\\n                    SELECT prop.prop_name, prop.prop_country, tenant.tenant_name,\\n                           tenant.tenant_lease_end_date\\n                    FROM railway.tenant\\n                    JOIN railway.prop ON prop.prop_id = tenant.prop_id\\n                    WHERE tenant.tenant_current = \'Yes\'\\n                    AND tenant.tenant_renewal_status = \'new_lease_signed\'\\n                    AND tenant.tenant_lease_end_date = %s\\n                    ORDER BY prop.prop_country ASC, prop.prop_name ASC\\n                \\"\\"\\", [today])\\n\\n                lease_rows = cursor.fetchall()\\n\\n                leases_to_upload = []\\n                for row in lease_rows:\\n                    leases_to_upload.append({\\n                        \'prop_name\': row[0],\\n                        \'prop_country\': row[1],\\n                        \'tenant_name\': row[2],\\n                        \'lease_end_date\': row[3].strftime(\'%Y-%m-%d\')\\n                    })\\n\\n                self.stdout.write(f\'Found {len(leases_to_upload)} new lease(s) that need to be uploaded today\')\\n                return leases_to_upload\\n\\n", "    # RA39, 30 Nov 2026 - Demetri: \\"we can make it go out like 5 days\\n    # before the end of the period (every day), unless a new lease is\\n    # captured and a new lease agreement uploaded.\\" Until RA39 this read\\n    # only the ending lease, on its last day, and never looked for the\\n    # next one - so it went out for leases already renewed and uploaded.\\n    # A lease marked New Lease Signed is listed every day from five days\\n    # before it ends up to its end date (a lease ending 30 Nov: 25-30\\n    # Nov), unless the same property has a lease starting on or after\\n    # that end date with its signed agreement uploaded.\\n    UPLOAD_REMINDER_DAYS = 5\\n\\n    def get_new_leases_to_upload(self, today=None):\\n        \\"\\"\\"Leases marked New Lease Signed that end within the next\\n        UPLOAD_REMINDER_DAYS days (or today) and whose next lease is not\\n        yet captured with its agreement uploaded.\\"\\"\\"\\n        from pages.models import tenant as Tenant\\n        today = today or date.today()\\n        last = today + timedelta(days=self.UPLOAD_REMINDER_DAYS)\\n        try:\\n            ending = (Tenant.objects.select_related(\'prop\')\\n                      .filter(tenant_renewal_status=\'new_lease_signed\',\\n                              tenant_lease_end_date__gte=today,\\n                              tenant_lease_end_date__lte=last)\\n                      .order_by(\'prop__prop_country\', \'prop__prop_name\',\\n                                \'tenant_lease_end_date\'))\\n            leases_to_upload = []\\n            for t in ending:\\n                end = t.tenant_lease_end_date\\n                nxt = list(Tenant.objects\\n                           .filter(prop_id=t.prop_id,\\n                                   tenant_lease_start_date__gte=end)\\n                           .exclude(pk=t.pk)\\n                           .order_by(\'tenant_lease_start_date\'))\\n                if any(n.tenant_lease_agreement for n in nxt):\\n                    continue          # captured and uploaded - nothing to do\\n                days = (end - today).days\\n                if nxt:\\n                    n = nxt[0]\\n                    state = (\'New lease captured (%s to %s) - the signed \'\\n                             \'agreement is not uploaded yet\' % (\\n                                 n.tenant_lease_start_date.strftime(\'%d %b %Y\') if n.tenant_lease_start_date else \'?\',\\n                                 n.tenant_lease_end_date.strftime(\'%d %b %Y\') if n.tenant_lease_end_date else \'?\'))\\n                else:\\n                    state = (\'New lease not captured yet, and its signed \'\\n                             \'agreement not uploaded\')\\n                leases_to_upload.append({\\n                    \'prop_name\': t.prop.prop_name if t.prop_id else \'\',\\n                    \'prop_country\': t.prop.prop_country if t.prop_id else \'\',\\n                    \'tenant_name\': t.tenant_name,\\n                    \'lease_end_date\': end.strftime(\'%Y-%m-%d\'),\\n                    \'ends_label\': end.strftime(\'%d %b %Y\'),\\n                    \'days_left\': days,\\n                    \'when\': (\'ENDS TODAY\' if days == 0 else\\n                             \'ends tomorrow\' if days == 1 else\\n                             \'ends in %d days\' % days),\\n                    \'state\': state,\\n                })\\n            self.stdout.write(f\'Found {len(leases_to_upload)} lease(s) ending within \'\\n                              f\'{self.UPLOAD_REMINDER_DAYS} days without their new lease uploaded\')\\n            return leases_to_upload\\n"], ["pages/management/commands/check_lease_renewal_and_invoices.py", "     only, per workspace), new leases to upload, today\'s celebrations, and\\n", "     only, per workspace), new leases to upload (daily from 5 days before\\n     the lease ends, until the next one is uploaded - RA39), today\'s\\n     celebrations, and\\n"], ["pages/help_content/operational.html", "      <li><strong>Renewal Status = Pending is a to-do flag</strong> &mdash; means you haven\'t yet heard back or decided. Flip to Accepted or Declined once you know, so the Lease Renewals report stays clean.</li>\\n", "      <li><strong>Renewal Status = Pending is a to-do flag</strong> &mdash; means you haven\'t yet heard back or decided. Flip to Accepted or Declined once you know, so the Lease Renewals report stays clean.</li>\\n      <li><strong>New Lease Signed starts the upload reminder</strong> &mdash; from five days before the current lease ends, up to its last day, the daily email reminds you to add the new lease (Add New) and upload its signed agreement in <em>Administration &rarr; Manage Lease Agreements</em>. It stops as soon as the new lease is in with its agreement.</li>\\n"], ["alv_rounds.py", "    \'.bak_ra38\',\\n", "    \'.bak_ra38\',\\n    # RA39, 30 Nov 2026 - the new-lease upload reminder: 5 days out, until uploaded.\\n    \'.bak_ra39\',\\n"], ["Push-PendingChanges.ps1", "    \'test_ra38_fresh_script.py\'\\n", "    \'test_ra38_fresh_script.py\',\\n    # RA39, 30 Nov 2026 - the new-lease upload reminder: 5 days out, until uploaded.\\n    \'test_ra39_lease_upload_reminder.py\'\\n"]]')


def refuse(msg):
    raise SystemExit('RA39 REFUSED: %s' % msg)


def load(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        raw = f.read()
    return raw.decode('utf-8-sig'), raw[:3] == b'\xef\xbb\xbf'


def main():
    check = '--check' in sys.argv[1:]
    ps1, _ = load('Push-PendingChanges.ps1')
    if "'test_ra39_lease_upload_reminder.py'" in ps1:
        print('RA39 already applied.')
        return 0
    if "'test_ra38_fresh_script.py'" not in ps1:
        refuse('RA38 (apply_ra38_fresh_script.py) is not applied - '
               'this round registers after it.')
    for rel in SHIPPED:
        if not os.path.isfile(os.path.join(ROOT, *rel.split('/'))):
            refuse('%s is not in place - it ships with this patcher; copy it '
                   'in first.' % rel)
    # A file's edits are made one after another on the same text, in the
    # order listed; every anchor must be found exactly once when its turn
    # comes, or nothing at all is written.
    texts, order = {}, []
    for rel, old, new in EDITS:
        if rel not in texts:
            texts[rel] = list(load(rel))
            order.append(rel)
        text = texts[rel][0]
        if text.count(old) != 1:
            refuse('%s: the anchor is found %d time(s), not once'
                   % (rel, text.count(old)))
        texts[rel][0] = text.replace(old, new)
    plan = [(rel, texts[rel][0], texts[rel][1]) for rel in order]
    for rel, text, bom in plan:
        if check:
            print('RA39 --check: %s would change' % rel)
            continue
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p + SUFFIX):
            shutil.copy2(p, p + SUFFIX)
        with open(p, 'wb') as f:
            f.write((b'\xef\xbb\xbf' if bom else b'') + text.encode('utf-8'))
        print('  changed %s' % rel)
    for rel in RETIRED:
        p = os.path.join(ROOT, *rel.split('/'))
        if not os.path.isfile(p):
            continue
        if check:
            print('RA39 --check: %s would be moved to %s' % (rel, SUFFIX))
            continue
        if os.path.exists(p + SUFFIX):
            os.remove(p)
        else:
            os.rename(p, p + SUFFIX)
        print('  retired %s (kept as %s)' % (rel, SUFFIX))
    if not check:
        print('RA39 applied - the new-lease upload reminder: five days out, until uploaded. No migration.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
