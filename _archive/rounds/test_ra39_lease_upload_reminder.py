# -*- coding: utf-8 -*-
"""test_ra39_lease_upload_reminder.py - round RA39, 30 Nov 2026.

RELEASE RA39 - THE NEW-LEASE UPLOAD REMINDER: FIVE DAYS OUT, UNTIL UPLOADED.
Demetri, 30 Nov: the 08:00 "URGENT: Upload New Leases Agreements (2)" named
Eleftheroupoleos and Athens - Third Floor, though both new leases were
already captured with their agreements. It read only the ending lease, on
its last day. His rule: "5 days before the end of the period (every day),
unless a new lease is captured and a new lease agreement uploaded" - a
lease ending 30 Nov is reminded on 25, 26, 27, 28, 29 and 30 Nov.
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




















import datetime as dt
import os
import sys

ROOT = os.getcwd()
sys.path.insert(0, ROOT)

SUFFIX = '.bak_ra39'
ME = 'test_ra39_lease_upload_reminder.py'
PATCHER = 'apply_ra39_lease_upload_reminder.py'
PS1 = 'Push-PendingChanges.ps1'
J = os.path.join
CHECK = J(ROOT, 'pages', 'management', 'commands', 'check_lease_renewal_and_invoices.py')
HELP = J(ROOT, 'pages', 'help_content', 'operational.html')

passed = failed = skipped = 0


def ok(cond, msg, detail=''):
    global passed, failed
    if cond:
        passed += 1
        print('  ok   %s' % msg)
    else:
        failed += 1
        print('  FAIL %s' % msg)
        if detail:
            for line in str(detail).split('\n')[:8]:
                print('         %s' % line)
    return bool(cond)


def skip(msg, why):
    global skipped
    skipped += 1
    print('  --   %s  (%s)' % (msg, why))


def read(p):
    if not os.path.isfile(p):
        return ''
    with open(p, encoding='utf-8-sig', errors='replace') as f:
        return f.read().replace('\r\n', '\n')


def head(t):
    print('')
    print('=' * 74)
    print(t)
    print('=' * 74)


def between(s, a, b):
    i = s.find(a)
    j = s.find(b, i + 1) if i >= 0 else -1
    return s[i:j] if i >= 0 and j > i else ''


head('1. THE SOURCE')
ck = read(CHECK)
q = between(ck, 'def get_new_leases_to_upload(', '\n    def ')
up = between(ck, 'def send_new_lease_upload_reminder(', '\n    def ')
ok('UPLOAD_REMINDER_DAYS = 5' in ck, 'the reminder starts five days before the lease ends')
ok('tenant_lease_end_date__gte=today' in q and 'tenant_lease_end_date__lte=last' in q,
   '  and runs up to the end date, not after it')
ok('tenant_lease_start_date__gte=end' in q and 'tenant_lease_agreement' in q,
   'it looks for the NEXT lease on the property and its uploaded agreement')
ok("tenant_current = 'Yes'" not in q and 'AND tenant.tenant_lease_end_date = %s' not in q,
   '  the old last-day-only query is gone')
ok('Edit Tenant' not in up and 'MUST BE UPLOADED TODAY' not in up
   and 'Manage Lease Agreements' in up and 'Add New' in up,
   'the steps say how a new lease is added now (Add New, then Manage Lease Agreements)')
ok(up.count("get_email_recipients('new_lease_upload')") == 1
   and 'self._send_email_with_retry(' in up,
   'still the one recipients lookup and the retrying sender (LS-1)')
ok('New Lease Signed starts the upload reminder' in read(HELP),
   'the Tenants help explains the reminder')

head('2. DRIVEN')
django_up = False
try:
    import django
    from django.conf import settings as dj
    if not dj.configured:
        os.environ.setdefault('SECRET_KEY', 'test-only-not-a-secret')
        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
        django.setup()
    from django.db import connection, transaction
    import pages.models as M
    from pages.management.commands.check_lease_renewal_and_invoices import Command
    django_up = True
except Exception as e:                                       # noqa: BLE001
    skip('section 2', 'Django would not start: %s' % str(e).split('\n')[0][:90])


class Rollback(Exception):
    """Nothing this suite writes survives it."""


have_db = False
if django_up:
    try:
        connection.ensure_connection()
        M.tenant.objects.exists()
        have_db = True
    except Exception as _e:                                   # noqa: BLE001
        skip('section 2', 'no database: %s' % str(_e).split('\n')[0][:70])

if have_db:
    import io
    D = dt.date
    try:
        with transaction.atomic():
            M.tenant.objects.filter(tenant_renewal_status='new_lease_signed').update(
                tenant_renewal_status='pending')     # only this suite's leases count

            def lease(prop, name, start, end, status='pending', pdf=False):
                t = M.tenant.objects.create(
                    prop=prop, tenant_type='Individual', tenant_name=name,
                    tenant_lease_start_date=start, tenant_lease_end_date=end,
                    tenant_current='No', tenant_renewal_status=status)
                if pdf:
                    M.tenant.objects.filter(pk=t.pk).update(
                        tenant_lease_agreement='lease_agreements/ra39-%d.pdf' % t.pk)
                return t

            def prop(name, country='Cyprus'):
                return M.props.objects.create(prop_name=name, prop_country=country)

            pa = prop('RA39 Today None')
            lease(pa, 'RA39 Ana', D(2025, 12, 1), D(2026, 11, 30), 'new_lease_signed')
            pb = prop('RA39 Captured No PDF')
            lease(pb, 'RA39 Ben', D(2025, 12, 4), D(2026, 12, 3), 'new_lease_signed')
            lease(pb, 'RA39 Ben', D(2026, 12, 4), D(2027, 12, 3))
            pc = prop('RA39 Done')
            lease(pc, 'RA39 Cleo', D(2025, 12, 3), D(2026, 12, 2), 'new_lease_signed', pdf=True)
            lease(pc, 'RA39 Cleo', D(2026, 12, 3), D(2027, 12, 2), pdf=True)
            pd = prop('RA39 Six Days')
            lease(pd, 'RA39 Dan', D(2025, 12, 7), D(2026, 12, 6), 'new_lease_signed')
            pe = prop('RA39 Yesterday')
            lease(pe, 'RA39 Eve', D(2025, 11, 30), D(2026, 11, 29), 'new_lease_signed')
            pf = prop('RA39 Pending')
            lease(pf, 'RA39 Fay', D(2025, 12, 1), D(2026, 11, 30), 'pending')
            pg = prop('RA39 Earlier Row Has PDF')
            lease(pg, 'RA39 Gus', D(2024, 12, 1), D(2025, 11, 30), pdf=True)
            lease(pg, 'RA39 Gus', D(2025, 12, 1), D(2026, 11, 30), 'new_lease_signed', pdf=True)

            cmd = Command(stdout=io.StringIO())

            def names(day):
                return [l['prop_name'] for l in cmd.get_new_leases_to_upload(today=day)]

            got = names(D(2026, 11, 30))
            ok('RA39 Today None' in got, 'ends today, no new lease: listed')
            ok('RA39 Captured No PDF' in got, 'new lease captured but no agreement: listed')
            ok('RA39 Done' not in got,
               'THE CASE OF 30 NOV: new lease captured WITH its agreement - not listed')
            ok('RA39 Six Days' not in got, 'six days out: not yet')
            ok('RA39 Yesterday' not in got, 'ended yesterday: no more reminders')
            ok('RA39 Pending' not in got, 'Pending (not New Lease Signed): left to the main report')
            ok('RA39 Earlier Row Has PDF' in got,
               "the ENDING lease's own agreement does not count - only the next one's")
            ok('RA39 Six Days' in names(D(2026, 12, 1)), '  and the six-days one starts the next day')

            # his example: a lease ending 30 Nov, nothing uploaded
            days = [d for d in range(20, 32) if d <= 30 and
                    'RA39 Today None' in names(D(2026, 11, d))]
            ok(days == [25, 26, 27, 28, 29, 30],
               'a lease ending 30 Nov is reminded on 25-30 Nov, every day', days)
            ok('RA39 Today None' not in names(D(2026, 12, 1)), '  and not on 1 Dec')

            rows = {l['prop_name']: l for l in cmd.get_new_leases_to_upload(today=D(2026, 11, 30))}
            ok(rows['RA39 Today None']['when'] == 'ENDS TODAY'
               and 'not captured yet' in rows['RA39 Today None']['state'],
               'each lease says when it ends and what is missing')
            ok(rows['RA39 Captured No PDF']['when'] == 'ends in 3 days'
               and 'New lease captured (04 Dec 2026 to 03 Dec 2027)' in rows['RA39 Captured No PDF']['state'],
               '  a captured one names its dates and says the agreement is missing')

            sent = []
            cmd._send_email_with_retry = lambda msg, *a, **k: sent.append(msg) or True
            old_pw = os.environ.get('EMAIL_PASSWORD')
            os.environ['EMAIL_PASSWORD'] = 'test-only'
            try:
                cmd.send_new_lease_upload_reminder(cmd.get_new_leases_to_upload(today=D(2026, 11, 30)))
                cmd.send_new_lease_upload_reminder(cmd.get_new_leases_to_upload(today=D(2026, 11, 28)))
            finally:
                if old_pw is None:
                    os.environ.pop('EMAIL_PASSWORD', None)
                else:
                    os.environ['EMAIL_PASSWORD'] = old_pw
            ok(len(sent) == 2, 'the email is built and handed to the sender', len(sent))
            if len(sent) == 2:
                s1, s2 = sent[0]['Subject'], sent[1]['Subject']
                ok(s1 == 'URGENT: Upload New Lease Agreements (3)', 'last day: URGENT', s1)
                ok(s2.startswith('Reminder: Upload New Lease Agreement'), 'before that: Reminder', s2)
                html = sent[0].get_payload()[1].get_payload(decode=True).decode('utf-8')
                text = sent[0].get_payload()[0].get_payload(decode=True).decode('utf-8')
                for w in ('RA39 Today None', 'ENDS TODAY', 'Manage Lease Agreements', 'Add New'):
                    ok(w in html and w in text, '  the email says %r (HTML and text)' % w)
                ok('RA39 Done' not in html, '  and leaves out the lease already done')
            raise Rollback
    except Rollback:
        pass

head('3. REGISTERED')
import alv_rounds as RR                                     # noqa: E402
ok(SUFFIX in RR.ROUNDS, '%s is in alv_rounds.ROUNDS' % SUFFIX)
ok("'%s'" % ME in read(J(ROOT, PS1)), 'on the push gate suite list')
ok(os.path.isfile(J(ROOT, PATCHER)), 'the patcher is on disk')

print('')
print('=' * 74)
print('%d passed, %d failed, %d skipped' % (passed, failed, skipped))
print('=' * 74)
sys.exit(1 if failed else 0)
