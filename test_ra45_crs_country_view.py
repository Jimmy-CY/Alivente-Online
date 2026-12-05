# -*- coding: utf-8 -*-
"""test_ra45_crs_country_view.py - round RA45, 5 Dec 2026.

RELEASE RA45 - CRS: THE COUNTRY VIEW POP-UP SHOWS THE NEW SETTINGS.

Demetri, 5 Dec 2026: "Can we update this view to show all new fields??"

    - Country Configurations, eye icon: a new "Authority Rules" section with
      Amount Decimals, One Upload Per Year, Deadline and Authority Notes;
      Default Currency under Basic.
    - The old "Notes" row is gone: it read country.notes, a field that does
      not exist, so it always said "(none)".
    - CountryConfiguration.deadline_label - "31 May (following year)".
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

import io
import os
import sys

ROOT = os.getcwd()
sys.path.insert(0, ROOT)

SUFFIX = '.bak_ra45'
ME = 'test_ra45_crs_country_view.py'
PATCHER = 'apply_ra45_crs_country_view.py'
PS1 = 'Push-PendingChanges.ps1'
J = os.path.join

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



head('1. ON DISK')
T = read(J(ROOT, 'crs/templates/crs/country_list.html'))
for vid, label in (('vc_currency', 'Default Currency'), ('vc_decimals', 'Amount Decimals'),
                   ('vc_one_upload', 'One Upload Per Year'), ('vc_deadline', 'Deadline'),
                   ('vc_auth_notes', 'Authority Notes')):
    ok('<label>%s:</label> <span id="%s"></span>' % (label, vid) in T
       and "getElementById('%s')" % vid in T, 'the pop-up shows %s' % label)
ok('<div class="view-section-h">Authority Rules</div>' in T, 'under a new "Authority Rules" heading')
ok('vc_notes' not in T and 'country.notes' not in T, 'the dead "Notes" row (country.notes - no such field) is gone')
ok('get_amount_decimals_display' in T and 'deadline_label' in T and 'one_upload_per_year|yesno' in T,
   'the data comes from the real fields')
ok("c.deadline || 'Not set'" in T, 'a country with no deadline says "Not set"')
H = read(J(ROOT, 'pages/help_content/crs.html'))
ok('the <strong>Authority Rules</strong> (amount decimals, one upload per year, deadline, authority notes)' in H,
   'HELP: the detail view lists the Authority Rules')

head('2. DRIVEN')
os.environ.setdefault('SECRET_KEY', 'test-only-not-a-secret')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
try:
    import django
    django.setup()
    from django.conf import settings as _dj
    if 'testserver' not in _dj.ALLOWED_HOSTS and '*' not in _dj.ALLOWED_HOSTS:
        _dj.ALLOWED_HOSTS = list(_dj.ALLOWED_HOSTS) + ['testserver']
    from django.db import transaction
    from django.test import Client
    from django.urls import reverse
    from django.core.management import call_command
    from django.contrib.auth.models import Permission, User
    from crs.models import CountryConfiguration as CC, ReportingFI, Submission
    from crs.forms import CountryConfigurationForm
    User.objects.exists()
    have_db = True
except Exception as e:                                       # noqa: BLE001
    have_db = False
    skip('section 2', 'Django or the database would not start: %s' % str(e).split('\n')[0][:80])


head('7. THE SWITCH COMMAND AND THE SEED')
if have_db:
    from crs.management.commands import crs_switch_v3 as SW  # noqa: E402
    ok(SW.EVERY_COUNTRY == {'oecd_version': '3.0', 'amount_decimals': 2}, 'every country: 3.0, 2 decimals')
    ok(SW.AUTHORITY_RULES['CY']['receiving_country_strategy'] == 'split_by_residence'
       and (SW.AUTHORITY_RULES['CY']['deadline_day'], SW.AUTHORITY_RULES['CY']['deadline_month']) == (30, 6),
       'Cyprus: split by residence, 30 June')
    ok(SW.AUTHORITY_RULES['GB']['receiving_country_strategy'] == 'combined_domestic'
       and SW.AUTHORITY_RULES['GB']['deadline_month'] == 5, 'UK: combined, 31 May')
    ok(SW.AUTHORITY_RULES['MU']['one_upload_per_year'] and 'deadline_month' not in SW.AUTHORITY_RULES['MU'],
       'Mauritius: one upload a year, deadline left empty')
    ok(SW.AUTHORITY_RULES['VU']['message_ref_id_template'] == 'VU[YEAR][SENDING_FI_IN].[SEQ]',
       'Vanuatu: the MDES reference format')
    ok(SW.CURRENCY_FIXES == {'IE': 'EUR', 'IM': 'GBP'}, 'Ireland EUR, Isle of Man GBP')

head('8. DRIVEN')
class Rollback(Exception):
    """Nothing this suite writes survives it."""


if have_db:
    from crs.models import CountryConfiguration as CC
    try:
        with transaction.atomic():
            vu, _ = CC.objects.update_or_create(country_code='VU', defaults=dict(
                country_name='Vanuatu', default_currency='USD', oecd_version='3.0',
                amount_decimals=2, one_upload_per_year=False, deadline_day=31, deadline_month=5,
                authority_notes='MDES: one combined file, "VU" both ways.'))
            mu, _ = CC.objects.update_or_create(country_code='MU', defaults=dict(
                country_name='Mauritius', default_currency='MUR', oecd_version='3.0',
                amount_decimals=0, one_upload_per_year=True, deadline_day=None, deadline_month=None,
                authority_notes=''))
            ok(vu.deadline_label == '31 May (following year)' and mu.deadline_label == '',
               'deadline_label: "31 May (following year)", empty when not set')
            u = User.objects.create_user('ra45crs', 'ra45crs@example.com', 'pw')
            u.user_permissions.add(Permission.objects.get(codename='can_access_crs'))
            Cl = Client(SERVER_NAME='localhost')
            Cl.force_login(u)
            r = Cl.get(reverse('crs:country_list'))
            page = r.content.decode('utf-8')
            ok(r.status_code == 200, 'Country Configurations opens', r.status_code)
            i = page.index('"%d": {' % vu.pk)
            blk = page[i:page.index('}', i)]
            ok('currency:       "USD"' in blk and 'decimals:       "2 decimals (OECD standard)"' in blk
               and 'one_upload:     "No"' in blk and 'deadline:       "31 May (following year)"' in blk
               and 'auth_notes:     "MDES: one combined file, \\u0022VU\\u0022 both ways."' in blk,
               'Vanuatu: USD, 2 decimals, No, 31 May, its notes (quotes made safe)', blk)
            i = page.index('"%d": {' % mu.pk)
            blk = page[i:page.index('}', i)]
            ok('decimals:       "Whole units"' in blk and 'one_upload:     "Yes"' in blk
               and 'deadline:       ""' in blk and 'auth_notes:     ""' in blk,
               'Mauritius: whole units, Yes, no deadline, no notes', blk)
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
