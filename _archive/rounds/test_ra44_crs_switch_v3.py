# -*- coding: utf-8 -*-
"""test_ra44_crs_switch_v3.py - round RA44, 4 Dec 2026.

RELEASE RA44 - CRS: EVERY COUNTRY ON v3.0; EACH AUTHORITY'S OWN RULES;
NO "NOT KNOWN"; THE OECD CROSS-CHECKS; REFUSED CHARACTERS; SCHEMA COLUMN.

Demetri, 4 Dec 2026: "We don't care about version 2 anymore." - "Decimal
amounts, let's add this to each countries configuration, but by defaults set
them to the OECD guide standard ... let's set up/configure rules per country"
- "But why do we give them this option on the spreadsheet then?" (Not known)
- "Should we then not just removes these characters from all countries??"
- "Can we also mark somewhere on the CRS Submissions Page the version that
the submission was made to."

    - crs_switch_v3: a dry run by default; --apply moves every country to
      v3.0 with 2 decimals, gives CY / GB / MU / VU their rules, fixes the
      IE / IM currencies. The seed no longer resets countries to 2.0.
    - Country settings: Amount Decimals (default 2), One Upload Per Year,
      Deadline Day / Month, Authority Notes; [TRANSMITTING_COUNTRY],
      [RECEIVING_COUNTRY] and [SEQ] in the reference templates.
    - "Not known" is out of every drop-down and refused on upload (the
      transitional codes are only for correcting a v2.0 report).
    - OECD 60017-60023 are upload errors; Equity roles only on CRS1104.
    - ' " * # < > & and a double dash are removed for every country.
    - Each submission records the schema it was generated in; the list
      shows it (existing ones: v2.0).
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
import re
import sys
from datetime import date
from types import SimpleNamespace as NS

ROOT = os.getcwd()
sys.path.insert(0, ROOT)

SUFFIX = '.bak_ra44'
ME = 'test_ra44_crs_switch_v3.py'
PATCHER = 'apply_ra44_crs_switch_v3.py'
PS1 = 'Push-PendingChanges.ps1'
J = os.path.join
TDIR = J(ROOT, 'crs/static/crs/templates')
BLANK, SAMPLE = J(TDIR, 'crs_template.xlsx'), J(TDIR, 'crs_sample.xlsx')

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
MODELS = read(J(ROOT, 'crs/models.py'))
MIG = read(J(ROOT, 'crs/migrations/0009_ra44_country_rules_schema_version.py'))
HELP = read(J(ROOT, 'pages/help_content/crs.html'))
LIST = read(J(ROOT, 'crs/templates/crs/submission_list.html'))
DET = read(J(ROOT, 'crs/templates/crs/submission_detail.html'))
CFORM = read(J(ROOT, 'crs/templates/crs/country_form.html'))
SEED = read(J(ROOT, 'crs/management/commands/seed_country_configs.py'))
VIEWS = read(J(ROOT, 'crs/views/submission.py'))
for f in ('amount_decimals', 'one_upload_per_year', 'deadline_month', 'deadline_day', 'authority_notes'):
    ok(f in MODELS and '"%s"' % f in MIG, 'the country has %s (model and migration)' % f)
ok('default="3.0"' in MODELS and 'name="schema_version"' in MIG and 'update(schema_version="2.0")' in MIG,
   'new countries default to 3.0; submissions record their schema, existing ones marked 2.0')
ok('<th style="width: 8%">Schema</th>' in LIST and 'data-label="Schema"' in LIST and 'vs_schema' in LIST,
   'the Submissions list has a Schema column (and the View pop-up a Schema row)')
ok('<dt>Schema</dt>' in DET and '<dt>Deadline</dt>' in DET and 'one_upload_per_year' in DET
   and 'authority_notes|linebreaksbr' in DET, 'the submission page shows schema, deadline, one-upload and notes')
ok('Authority Rules' in CFORM and '[SEQ]' in CFORM and '[RECEIVING_COUNTRY]' in CFORM,
   'the country form has the Authority Rules card and the new tokens')
ok('"oecd_version":                  "3.0"' in SEED and 'defaults.pop("oecd_version", None)' in SEED,
   'the seed starts new rows on 3.0 and leaves an existing row\'s version alone')
ok('schema_version = xml_builder.schema_for(cc).version' in VIEWS, 'generating the XML records its schema')
ok('No &ldquo;Not known&rdquo;' in HELP and 'Not known</em> is CRS800' not in HELP
   and 'accepted, but check them: Not known' not in HELP, 'HELP: Not known is refused (no longer a warning)')
ok('OECD cross-checks' in HELP and '60021' in HELP and '60018' in HELP, 'HELP: the OECD cross-checks')
ok('Authority Rules' in HELP and 'Each authority&rsquo;s rules' in HELP and 'crs_switch_v3' in HELP,
   'HELP: the country settings, each authority\'s rules and the switch command')
ok('tax portals refuse' in HELP and 'Schema</strong> column' in HELP, 'HELP: refused characters; the Schema column')

head('2. NOT KNOWN IS GONE')
from openpyxl import load_workbook                         # noqa: E402
from crs.services import parser as P                     # noqa: E402
from crs.services import reference_data as ref           # noqa: E402
from crs.services import normalize as N                  # noqa: E402
from crs.services import column_guide as CG              # noqa: E402
for path in (BLANK, SAMPLE):
    wb = load_workbook(io.BytesIO(open(path, 'rb').read()))
    lists = [c.value for row in wb['Lists'].iter_rows() for c in row]
    names = {n: wb.defined_names[n].attr_text for n in ('FinAccountTypes', 'DDProcedures', 'SelfCert', 'CtrlPersonTypes')}
    ok('Not known' not in lists and names == {'FinAccountTypes': 'Lists!$H$2:$H$5', 'DDProcedures': 'Lists!$I$2:$I$3',
                                              'SelfCert': 'Lists!$K$2:$K$3', 'CtrlPersonTypes': 'Lists!$F$2:$F$14'},
       '%s: no Not known in the lists; the four named lists end one row sooner' % os.path.basename(path), names)
for m in (ref.FIN_ACCOUNT_TYPES, ref.DD_PROCEDURES, ref.SELF_CERT, ref.CP_SELF_CERT, ref.CTRL_PERSON_TYPES_V3):
    ok(ref.NOT_KNOWN not in m and not set(m.values()) & ref.TRANSITIONAL_CODES,
       '  no transitional code in %s' % sorted(m)[0])
v, err, _c = N.normalize_mapped(' not KNOWN ', ref.SELF_CERT, 'Self-Certification Obtained')
ok(v is None and err == N.NOT_KNOWN_MESSAGE and "isn't accepted on a new report" in err,
   '"Not known", any capitals, is refused with the plain message', err)
v, err, _c = N.normalize_mapped('Maybe', ref.SELF_CERT, 'X')
ok('Not known' not in (err or ''), '  and the allowed list no longer offers it', err)
ok('Not known (warning)' not in repr(CG.build()) and 'not accepted on a new report' in repr(CG.build()),
   'the Column Guide says Not known is not accepted')


def edited(changes):
    """The Sample with (sheet, row, key, value) cells changed."""
    wb = load_workbook(io.BytesIO(open(SAMPLE, 'rb').read()))
    for sheet, row, key, value in changes:
        wb[sheet].cell(row, P.Layout(sheet, '3').col(key)).value = value
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return P.parse(out, schema_version='3.0', reporting_year=2026)


def errs(r, sheet, row, rule=None):
    return [e for e in r.errors if e.sheet == sheet and e.row == row and (rule is None or rule in e.reason)]


R = P.parse(SAMPLE, schema_version='3.0', reporting_year=2026)
ok(R.is_valid and len(R.accounts) == 20 and len(R.warnings) == 2,
   'the Sample: 20 accounts, no errors, 2 warnings (under 18, closed with a balance)',
   [(e.sheet, e.row, e.reason) for e in R.errors][:4])
for key, sheet in (('fin_type', 'Individual'), ('dd', 'Individual'), ('self_cert', 'Individual'),
                   ('cp_type1', 'Organisation'), ('cp_self_cert', 'Organisation')):
    row = 4 if sheet == 'Individual' else 7
    r = edited([(sheet, row, key, 'Not known')])
    ok(any("Not known isn't accepted" in e.reason for e in errs(r, sheet, row)),
       '  %s %s "Not known" is an upload error' % (sheet, key))
ok(not any(w.reason.startswith('Not known') for w in R.warnings), 'no Not known warning is ever raised')

head('3. THE OECD CROSS-CHECKS (60017-60023)')
cases = [
    ('60017', [('Individual', 12, 'fin_type', 'Custodial')], 'Individual', 12),
    ('60018', [('Individual', 4, 'fin_type', 'Custodial')], 'Individual', 4),
    ('60019', [('Organisation', 9, 'fin_type', 'Custodial')], 'Organisation', 9),
    ('60020', [('Individual', 10, 'acct_num_type', 'OBAN')], 'Individual', 10),
    ('60021', [('Individual', 4, 'pay_gp', 100), ('Individual', 4, 'pay_gp_c', 'EUR')], 'Individual', 4),
    ('60022', [('Individual', 11, 'pay_int', 5), ('Individual', 11, 'pay_int_c', 'EUR')], 'Individual', 11),
    ('60023', [('Individual', 10, 'pay_div', 5), ('Individual', 10, 'pay_div_c', 'EUR')], 'Individual', 10),
]
for rule, change, sheet, row in cases:
    r = edited(change)
    hit = errs(r, sheet, row, 'OECD rule %s' % rule)
    ok(hit and not [e for e in r.errors if e not in hit], '%s: refused, on its own, naming the rule' % rule,
       [(e.sheet, e.row, e.col, e.reason) for e in r.errors][:3])
r = edited([('Individual', 9, 'pay_int', 7), ('Individual', 9, 'pay_int_c', 'EUR')])
ok(r.is_valid, 'a Custodial account may report any payment')
r = edited([('Organisation', 9, 'fin_type', 'Not known')])
ok(not errs(r, 'Organisation', 9, '60019') and errs(r, 'Organisation', 9),
   '  an equity role on a Not known account: the Not known error, not a second one')
from crs.services.validation_summary import summarise    # noqa: E402
S = summarise(edited([('Individual', 4, 'fin_type', 'Custodial')]), [])
ok(any(k['label'].startswith('OECD cross-checks') for k in S['errors']) if S['errors'] and 'label' in S['errors'][0]
   else 'OECD cross-checks' in repr(S['errors']), 'the summary groups them as "OECD cross-checks"', S['errors'])

head('4. CHARACTERS TAX PORTALS REFUSE')
for raw, want in (("O'Brien", 'OBrien'), ('Apt #5, Nicosia--Engomi', 'Apt 5, Nicosia-Engomi'),
                  ('"Alpha" <Ltd>*', 'Alpha Ltd'), ('Smith & Co', 'Smith and Co'), ('O’Neill', 'ONeill')):
    v, err, c = N.normalize_string(raw, restrict_charset=True)
    ok(v == want and not err and c, 'name/address %r -> %r, listed as a correction' % (raw, want), (v, err, c))
for raw, want in (('CY#123*', 'CY123'), ('A--B', 'A-B'), ("12'34", '1234')):
    v, err, c = N.normalize_string(raw)
    ok(v == want and N.REFUSED_NOTE in (c or ''), 'TIN / account number %r -> %r' % (raw, want), (v, c))
v, err, c = N.normalize_string('Café Ltd', restrict_charset=True)
ok(v == 'Cafe Ltd' and 'accents' in c and N.REFUSED_NOTE not in c, '  accents still say "accents" only', c)
v, err, c = N.normalize_string('#*', restrict_charset=False)
ok(v is None and err, '  a value of nothing but refused characters is an error')

head('5. THE XML: DECIMALS, REFERENCES, FILE LAYOUT')
from lxml import etree                                    # noqa: E402
from crs.services import xml_builder as XB               # noqa: E402
from crs.services.xml_validator import validate          # noqa: E402
from crs.services import tokens as T                     # noqa: E402
NSV3 = {'crs': XB.NS_CRS_V3, 'stf': 'urn:oecd:ties:crsstf:v5'}


def sub(strategy='combined_domestic', decimals=2, msg='VU[YEAR][SENDING_FI_IN].[SEQ]',
        doc='VU[YEAR][SENDING_FI_IN].[SEQ]', fi='VU', ver='3.0'):
    cc = NS(oecd_version=ver, receiving_country_strategy=strategy, amount_decimals=decimals,
            fi_doc_ref_id_template=doc, account_doc_ref_id_template=doc)
    f = NS(res_country_code=fi,
           ins=NS(all=lambda: [NS(in_value='P12345', issued_by=fi, in_type='TIN')]),
           name='Example FI Ltd', name_type='legal', address_country_code=fi,
           address_free='Port Vila', address_type='business', contact=None)
    return NS(country_config=cc, reporting_fi=f, sending_company_in='P12345',
              transmitting_country=fi, receiving_country=fi, warning=None,
              message_ref_id=T.resolve_strict(msg, XB.start_context('P12345', 2026, fi)),
              message_type='CRS701', corr_message_ref_id=None,
              reporting_period=date(2026, 12, 31), document_type='OECD1', year=2026)


s = sub()
ok(s.message_ref_id == 'VU2026P12345.000001', 'Vanuatu MessageRefId: VU2026P12345.000001', s.message_ref_id)
files = XB.build_all(s, R)
ok(list(files) == ['VU'], 'one combined file, for VU', list(files))
X = etree.fromstring(files['VU'])
ok(X.findtext('.//crs:MessageRefId', namespaces=NSV3) == 'VU2026P12345.000001'
   and X.findtext('.//crs:TransmittingCountry', namespaces=NSV3) == 'VU'
   and X.findtext('.//crs:ReceivingCountry', namespaces=NSV3) == 'VU',
   '  its MessageRefId as minted (no _VU suffix); Transmitting = Receiving = VU')
docs = [e.text for e in X.iter('{urn:oecd:ties:crsstf:v5}DocRefId')]
want = ['VU2026P12345.%06d' % n for n in range(2, len(docs) + 2)]
ok(docs and docs == want, '  DocRefIds run on: .000002 for the FI, then one per account', docs[:3])
ok(validate(files['VU']).is_valid, '  and the file is valid against the official v3.0 schema')
amts = [e.text for e in X.iter('{%s}AccountBalance' % XB.NS_CRS_V3)]
ok(amts and all(re.fullmatch(r'\d+\.\d\d', a) for a in amts), 'Amount Decimals 2: 5000.00', amts[:3])
X0 = etree.fromstring(XB.build_all(sub(decimals=0), R)['VU'])
a0 = [e.text for e in X0.iter('{%s}AccountBalance' % XB.NS_CRS_V3)]
ok(a0 and all(re.fullmatch(r'\d+', a) for a in a0), 'Amount Decimals 0: whole units', a0[:3])
cy = XB.build_all(sub('split_by_residence', msg='[SENDING_FI_IN].[YEAR]_[UUID]',
                      doc='[TRANSMITTING_COUNTRY][YEAR][RECEIVING_COUNTRY][UUID]', fi='CY'), R)
refs = {rc: etree.fromstring(x).findtext('.//crs:MessageRefId', namespaces=NSV3) for rc, x in cy.items()}
ok(len(cy) > 1 and all(v.endswith('_' + rc) for rc, v in refs.items()),
   'a split file keeps the _RC suffix that makes each one unique', refs)
d = [e.text for e in etree.fromstring(cy['FR']).iter('{urn:oecd:ties:crsstf:v5}DocRefId')]
ok(d and all(x.startswith('CY2026FR') for x in d), '[TRANSMITTING_COUNTRY] and [RECEIVING_COUNTRY] resolve', d[:2])
ok(XB._format_amount(1234.5, XB.SCHEMA_V2, 2) == '1235', 'a v2.0 file still writes whole units')

head('6. DJANGO')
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
    skip('section 7', 'Django or the database would not start: %s' % str(e).split('\n')[0][:80])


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
    try:
        with transaction.atomic():
            # Never delete a country: a real database has submissions on them
            # (Submission.country_config is PROTECTED). Put every country back
            # to v2.0 instead, and make sure the four this suite uses exist.
            CC.objects.update(oecd_version='2.0')
            for code, name, cur in (('CY', 'Cyprus', 'EUR'), ('VU', 'Vanuatu', 'USD'),
                                    ('IE', 'Ireland', 'GBP'), ('AT', 'Austria', 'EUR')):
                CC.objects.update_or_create(country_code=code, defaults=dict(
                    country_name=name, default_currency=cur, oecd_version='2.0',
                    receiving_country_strategy='split_by_residence'))
            missing = sorted({'CY', 'GB', 'MU', 'VU'} - set(CC.objects.values_list('country_code', flat=True)))
            out = io.StringIO()
            call_command('crs_switch_v3', stdout=out)
            text = out.getvalue()
            ok('DRY RUN' in text and set(CC.objects.values_list('oecd_version', flat=True)) == {'2.0'},
               'crs_switch_v3 without --apply writes nothing')
            ok('oecd_version: 2.0  ->  3.0' in text
               and all('%s: not on this system' % c in text for c in missing)
               and 'default_currency: GBP  ->  EUR' in text, '  and lists every change, and the missing authorities')
            call_command('crs_switch_v3', '--apply', stdout=io.StringIO())
            vu = CC.objects.get(country_code='VU')
            ok(set(CC.objects.values_list('oecd_version', flat=True)) == {'3.0'}
               and set(CC.objects.values_list('amount_decimals', flat=True)) == {2},
               '--apply: every country on 3.0, 2 decimals')
            ok(vu.receiving_country_strategy == 'combined_domestic' and vu.deadline_for(2026) == date(2027, 5, 31)
               and vu.message_ref_id_template.endswith('.[SEQ]') and 'MDES' in vu.authority_notes,
               '  Vanuatu: combined, deadline 31 May 2027, MDES references, notes')
            ok(CC.objects.get(country_code='IE').default_currency == 'EUR'
               and CC.objects.get(country_code='AT').receiving_country_strategy == 'split_by_residence',
               '  Ireland EUR; a country with no rules keeps its layout')
            out = io.StringIO()
            call_command('crs_switch_v3', stdout=out)
            ok('0 countries would change' in out.getvalue(), '  run again: nothing left to change')
            call_command('seed_country_configs', stdout=io.StringIO())
            ok(CC.objects.get(country_code='VU').oecd_version == '3.0'
               and CC.objects.get(country_code='VU').receiving_country_strategy == 'combined_domestic'
               and CC.objects.get(country_code='MU').oecd_version == '3.0'
               and CC.objects.get(country_code='MU').one_upload_per_year,
               'the seed keeps 3.0 and the layout; a new row starts on 3.0 with its rules')

            f = CountryConfigurationForm(instance=vu, data=dict(
                country_code='VU', country_name='Vanuatu', is_active='on', oecd_version='3.0',
                receiving_country_strategy='combined_domestic', default_currency='USD', tin_regex='',
                message_ref_id_template='X', fi_doc_ref_id_template='X', account_doc_ref_id_template='X',
                output_filename_template='x.xml', amount_decimals='2', deadline_day='31', deadline_month=''))
            ok(not f.is_valid() and 'both the deadline day and month' in str(f.errors), 'the form wants both deadline parts')

            u = User.objects.create_user('ra44crs', 'ra44crs@example.com', 'pw')
            for cn in ('can_access_crs', 'can_edit_crs'):
                u.user_permissions.add(Permission.objects.get(codename=cn))
            Cl = Client(SERVER_NAME='localhost')
            Cl.force_login(u)
            fi = ReportingFI.objects.create(name='Example FI', res_country_code='VU',
                                            address_country_code='VU', address_free='Port Vila')
            fi.ins.create(in_value='P12345', issued_by='VU', in_type='TIN')
            old = Submission.objects.create(reporting_fi=fi, country_config=vu, year=2025,
                                            sending_company_in='P12345', transmitting_country='VU',
                                            receiving_country='VU', message_ref_id='OLD1',
                                            schema_version='2.0', created_by=u)
            draft = Submission.objects.create(reporting_fi=fi, country_config=vu, year=2026,
                                              sending_company_in='P12345', transmitting_country='VU',
                                              receiving_country='VU', message_ref_id='NEW1', created_by=u)
            page = Cl.get(reverse('crs:submission_list')).content.decode('utf-8')
            ok('<td data-label="Schema">v2.0</td>' in page and '<td data-label="Schema">v3.0</td>' in page,
               'the list: v2.0 for the old submission, v3.0 for the draft (its country\'s version)')
            det = Cl.get(reverse('crs:submission_detail', args=[draft.pk])).content.decode('utf-8')
            ok('31 May 2027' in det and 'MDES' in det and '<dt>Schema</dt>' in det,
               'the submission page shows the deadline, the notes and the schema')
            r = Cl.post(reverse('crs:submission_start'), {
                'reporting_fi': fi.pk, 'country_config': vu.pk, 'year': 2026,
                'sending_company_in': 'P12345'})
            new = (Submission.objects.filter(country_config=vu, reporting_fi=fi)
                   .exclude(pk__in=[old.pk, draft.pk]).first())
            ok(new is not None and new.message_ref_id == 'VU2026P12345.000001',
               'starting a Vanuatu submission mints VU2026P12345.000001',
               getattr(new, 'message_ref_id', r.status_code))
            raise Rollback
    except Rollback:
        pass

head('9. REGISTERED')
import alv_rounds as RR                                     # noqa: E402
ok(SUFFIX in RR.ROUNDS, '%s is in alv_rounds.ROUNDS' % SUFFIX)
ok("'%s'" % ME in read(J(ROOT, PS1)), 'on the push gate suite list')
ok(os.path.isfile(J(ROOT, PATCHER)), 'the patcher is on disk')

print('')
print('=' * 74)
print('%d passed, %d failed, %d skipped' % (passed, failed, skipped))
print('=' * 74)
sys.exit(1 if failed else 0)
