# -*- coding: utf-8 -*-
"""test_ra41_crs_workbooks.py - round RA41, 3 Dec 2026.

RELEASE RA41 - CRS: TEMPLATE v3, THE WORKBOOKS AND A CLEARER VALIDATION.
The second of four releases moving the CRS module to the amended CRS (plan:
crs_module_reference_and_upgrade_plan_v2.1.docx, section 10). The builder
still writes v2.0 (RA42); this release is about the workbook and the page.

    - Template v3: the Excel workbook gains the amended-CRS columns
      (Account Number Type, Financial Account Type, Due Diligence, Joint,
      Self-Certification, Equity Interest roles, up to three Controlling
      Person types, CP Self-Certification). "Not known" is accepted, with
      a warning. A v2 workbook still parses; a v3.0 country refuses it.
    - CRS -> Workbooks: a Blank Workbook and a Sample Workbook (dummy data,
      every scenario, names it in column A), both downloadable.
    - Checks: under 18 at 31 Dec of the reporting year (warning); a closed
      account with a balance is set to 0.00 (warning); amounts to 2 decimals.
    - Excel Validation on the submission page: one status line, five
      counts, each kind of problem once (count, example, its cells beneath),
      and the people left out of the XML, each with the reason.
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

SUFFIX = '.bak_ra41'
ME = 'test_ra41_crs_workbooks.py'
PATCHER = 'apply_ra41_crs_workbooks.py'
PS1 = 'Push-PendingChanges.ps1'
J = os.path.join
TPL = J(ROOT, 'crs/static/crs/templates/crs_template.xlsx')
SAMPLE = J(ROOT, 'crs/static/crs/templates/crs_sample.xlsx')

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
DET = read(J(ROOT, 'crs/templates/crs/submission_detail.html'))
IDX = read(J(ROOT, 'crs/templates/crs/index.html'))
VIEW = read(J(ROOT, 'crs/views/submission.py'))
HELP = read(J(ROOT, 'pages/help_content/crs.html'))
ok(os.path.isfile(TPL) and os.path.isfile(SAMPLE), 'the Blank and Sample workbooks are bundled')
ok('data-target="#crsWorkbooksModal"' in IDX and 'id="crsWorkbooksModal"' in IDX,
   'the CRS hub has a Workbooks tile that opens its window')
ok("{% url 'crs:download_template' %}" in IDX and "{% url 'crs:download_sample' %}" in IDX,
   '  with the Blank and Sample downloads')
GUIDE_T = read(J(ROOT, 'crs/templates/crs/_column_guide.html'))
import re as _re                                            # noqa: E402
_st = GUIDE_T[GUIDE_T.index('<style>'):GUIDE_T.index('</style>')]
ok(not _re.findall(r'#[0-9a-fA-F]{3,6}\b|rgb\(', _st) and 'style="' not in GUIDE_T,
   'the Column Guide partial uses house tokens only (the colour censuses skip partials)')
ok('{% include "crs/_column_guide.html" %}' in IDX and '{% include "crs/_column_guide.html" %}' in DET,
   '  and is included on the CRS page and the submission page')
ok('vsum.headline' in DET and 'vs-tiles' in DET and 'Left out of the XML' in DET
   and 'Tidied for you' in DET, 'the Excel Validation section is the summarised one')
ok(DET.count('crs:submission_fix_cell') == 1, '  the Apply fix form is kept')
ok('.validation-group-count' in DET, '  .validation-group-count is kept (test_pair_contrast pins it)')
ok('{#' not in DET[DET.index('Excel Validation</h3>'):DET.index('Generated XML files')],
   '  no {# #} comment spanning lines (Django prints those)')
ok('"vsum": summarise_validation(parse_result, excluded)' in VIEW, 'the view builds the summary')
ok(VIEW.count('reporting_year=submission.year') == 2, '  both parses measure ages at the reporting year')
ok('data-tab-slug="crs-workbooks"' in HELP, 'HELP: the Workbooks article')
ok('rounded to 2 decimal places' in HELP and 'whole integers' not in HELP, 'HELP: amounts to 2 decimals (no longer integers)')
ok('Warnings (accepted &mdash; please check)' in HELP and 'Template v3 rules' in HELP,
   'HELP: Validation Rules lists the warnings and the v3 rules')
ok(HELP.count('Left out of the XML') >= 4, 'HELP: the people left out are explained where exclusions are')
ok('click <strong>Apply</strong>' in HELP and 'Nothing partial is saved' not in HELP,
   'HELP: Fixing Problems describes Apply and the kept draft')
ok('intentionally include domestic' not in HELP and 'Domestic residents are always dropped' in HELP,
   'HELP: domestic residents are left out in both strategies (as the builder does)')
ok("TIN regex, so" not in HELP and 'Uploads don&rsquo;t check TINs' in HELP, 'HELP: TINs are not pattern-checked')
ok('CRS102</strong> &mdash; a reportable entity with no controlling persons' in HELP,
   'HELP: CRS101 / CRS102 / CRS103 described as the parser and builder treat them')
ok(HELP.count('Column Guide') >= 3 and 'ELOT 743' in HELP and 'A comma for decimals' in HELP,
   'HELP: the Column Guide, Greek and Cyrillic names, and the comma rule')

head('2. THE WORKBOOKS')
from openpyxl import load_workbook                        # noqa: E402
from crs.services import parser as P                     # noqa: E402
from crs.services import xml_builder as XB               # noqa: E402
from crs.services.validation_summary import summarise    # noqa: E402

wb = load_workbook(TPL)
ok(set(['Individual', 'Organisation', 'Lists']) <= set(wb.sheetnames), 'blank: Individual, Organisation and Lists sheets')
ok(wb['Individual'].cell(3, 3).value == P.V3_MARKER, 'blank: template v3 (Account Number Type in C3)')
ok(all(wb[s].max_row <= 3 or not any(wb[s].cell(r, 2).value for r in range(4, wb[s].max_row + 1))
       for s in ('Individual', 'Organisation')), 'blank: no data rows')
ok(len(wb['Individual'].data_validations.dataValidation) >= 5, 'blank: drop-downs on the Individual sheet')
ok(wb['Individual'].freeze_panes == 'C4', 'blank: panes frozen at C4')

for s in ('Individual', 'Organisation'):
    L = P.Layout(s, '3')
    hdr = [wb[s].cell(3, c).value for c in range(1, L.ncols + 1)]
    ok([str(h or '').strip() for h in hdr[1:]] == [h for h in L.headers[1:]] or
       [str(h or '').strip() for h in hdr] == L.headers,
       'blank: %s headings match the v3 layout' % s, hdr[:6])


def parse_bytes(data, schema='3.0', year=2026):
    return P.parse(io.BytesIO(data), schema_version=schema, reporting_year=year)


SAMPLE_BYTES = open(SAMPLE, 'rb').read()
R = parse_bytes(SAMPLE_BYTES)
ok(R.template_version == '3', 'sample: read as template v3')
ok(not R.errors, 'sample: no errors', [(e.sheet, e.row, e.field, e.reason) for e in R.errors][:4])
ok(len(R.accounts) == 20, 'sample: 20 accounts', len(R.accounts))
# RA44 - "Not known" is refused on a new report; the Sample gives real answers.
ok(len(R.warnings) == 2, 'sample: 2 warnings (under 18, closed with a balance)',
   [(w.row, w.field, w.reason) for w in R.warnings])
EX = XB.excluded_people(R, 'CY')
ok(len(EX) == 3 and sorted(x['residence'] for x in EX) == ['CY', 'CY', 'US'],
   'sample: 3 people left out (2 CY, 1 US), each with a reason', EX)
ok(all(x['reason'] for x in EX), '  each has a reason')
R2 = parse_bytes(SAMPLE_BYTES, schema='2.0')
ok(not R2.errors, 'a v3 workbook is also fine for a country still on 2.0')

head('3. THE PARSER RULES')


def edited(changes, src=SAMPLE_BYTES):
    """changes: [(sheet, row, key, value)] -> workbook bytes."""
    w = load_workbook(io.BytesIO(src))
    for sheet, row, key, value in changes:
        # .value, not cell(r, c, value): openpyxl ignores a None there.
        w[sheet].cell(row, P.Layout(sheet, '3').col(key)).value = value
    out = io.BytesIO()
    w.save(out)
    return out.getvalue()


def errs_at(res, sheet, row, key):
    from openpyxl.utils import get_column_letter
    col = get_column_letter(P.Layout(sheet, '3').col(key))
    return [e for e in res.errors if e.sheet == sheet and e.row == row and e.col == col]


r = parse_bytes(edited([('Individual', 4, 'joint', 'Yes'), ('Individual', 4, 'joint_n', None)]))
ok(errs_at(r, 'Individual', 4, 'joint_n'), 'Joint Yes with no Number of Holders is an error')
r = parse_bytes(edited([('Individual', 4, 'joint', 'Yes'), ('Individual', 4, 'joint_n', 1)]))
ok(errs_at(r, 'Individual', 4, 'joint_n'), '  and a Number of Holders under 2')
r = parse_bytes(edited([('Individual', 4, 'joint_n', 2)]))
ok(errs_at(r, 'Individual', 4, 'joint_n'), 'Joint No with a Number of Holders is an error')
r = parse_bytes(edited([('Individual', 4, 'eq1', 'Trust - Settlor')]))
ok(errs_at(r, 'Individual', 4, 'eq1'), 'an Equity Interest role on a Depository account is an error',
   [(e.col, e.reason) for e in r.errors])
r = parse_bytes(edited([('Individual', 11, 'eq2', None)]))
ok(not r.errors, '  allowed on a Debt or Equity Interest account', [(e.col, e.reason) for e in r.errors])
r = parse_bytes(edited([('Individual', 11, 'eq2', 'Trust - Beneficiary'), ('Individual', 11, 'eq1', 'Trust - Beneficiary')]))
ok(errs_at(r, 'Individual', 11, 'eq2'), 'the same Equity Interest role twice is an error')
r = parse_bytes(edited([('Individual', 4, 'fin_type', 'depository')]))
ok(not r.errors and any("matched to 'Depository'" in c.reason for c in r.corrections),
   'drop-down answers are matched ignoring case, with a correction', [(c.field, c.reason) for c in r.corrections][:3])
r = parse_bytes(edited([('Individual', 4, 'fin_type', 'Savings')]))
ok(errs_at(r, 'Individual', 4, 'fin_type'), 'a Financial Account Type not on the list is an error')
r = parse_bytes(edited([('Individual', 4, 'self_cert', None)]))
ok(errs_at(r, 'Individual', 4, 'self_cert'), 'Self-Certification is required in v3')
r = parse_bytes(edited([('Organisation', 7, 'cp_type2', 'CRS804')]))
ok(errs_at(r, 'Organisation', 7, 'cp_type2'), 'the same Controlling Person type twice is an error',
   [(e.col, e.reason) for e in r.errors])
r = parse_bytes(edited([('Organisation', 4, 'cp_type2', 'Not known')]))
ok(errs_at(r, 'Organisation', 4, 'cp_type2'), '"Not known" with another CP type is an error')
r = parse_bytes(edited([('Organisation', 4, 'cp_type1', None)]))
ok(errs_at(r, 'Organisation', 4, 'cp_type1'), 'CP type 1 is required in v3')
r = parse_bytes(edited([('Organisation', 4, 'cp_self_cert', None)]))
ok(errs_at(r, 'Organisation', 4, 'cp_self_cert'), 'CP Self-Certification is required in v3')
cps = [cp for a in R.accounts for cp in a.controlling_persons if a.row_number == 7 and a.sheet == 'Organisation']
ok(cps and cps[0].cp_types and len(cps[0].cp_types) == 2 and cps[0].cp_type == cps[0].cp_types[0],
   'a CP with two roles keeps both; cp_type is the first', [(c.cp_types, c.cp_type) for c in cps])
# RA44 - "Not known" is an error now (was CRS800 with a warning).
r = parse_bytes(edited([('Organisation', 8, 'cp_type1', 'Not known')]))
ok(errs_at(r, 'Organisation', 8, 'cp_type1'), '"Not known" CP type is an error (RA44)')

head('4. AGES, CLOSED ACCOUNTS, AMOUNTS')
r = parse_bytes(SAMPLE_BYTES, year=2032)
ok(not any('under 18' in w.reason for w in r.warnings), 'under-18 is measured at 31 Dec of the reporting year (none by 2032)')
r = parse_bytes(edited([('Individual', 4, 'birth', '2027-01-05')]))
ok(any(w.row == 4 and 'born after the end of the reporting year' in w.reason for w in r.warnings),
   'born after the reporting year is flagged', [(w.row, w.reason) for w in r.warnings])
cl = [a for a in R.accounts if a.sheet == 'Individual' and a.row_number == 15]
ok(cl and str(cl[0].balance) in ('0.00', '0'), 'closed with a balance: set to 0.00', [str(a.balance) for a in cl])
ok(any(w.row == 15 and 'Closed account' in (w.field + w.reason) or (w.row == 15 and 'closed' in w.reason.lower())
       for w in R.warnings), '  with a warning')
r = parse_bytes(edited([('Individual', 4, 'balance', '1,234.567')]))
a4 = [a for a in r.accounts if a.sheet == 'Individual' and a.row_number == 4]
ok(a4 and str(a4[0].balance) == '1234.57', 'amounts are kept to 2 decimal places', [str(a.balance) for a in a4])

head('5. THE OLD TEMPLATE')
from openpyxl import Workbook                              # noqa: E402
old = Workbook()
old.remove(old.active)
for s in ('Individual', 'Organisation'):
    ws = old.create_sheet(s)
    for c, h in enumerate(P.Layout(s, '2').headers, start=1):
        ws.cell(3, c, h)
buf = io.BytesIO(); old.save(buf); OLD = buf.getvalue()
r = parse_bytes(OLD, schema='2.0')
ok(r.template_version == '2' and not r.errors, 'a v2 workbook still reads for a country on 2.0',
   [(e.field, e.reason) for e in r.errors][:3])
r = parse_bytes(OLD, schema='3.0')
ok(any(P.OLD_TEMPLATE_MESSAGE in e.reason for e in r.errors), '  a country on 3.0 refuses it, saying what to do')
mixed = load_workbook(io.BytesIO(SAMPLE_BYTES))
del mixed['Organisation']
ws = mixed.create_sheet('Organisation')
for c, h in enumerate(P.Layout('Organisation', '2').headers, start=1):
    ws.cell(3, c, h)
buf = io.BytesIO(); mixed.save(buf)
r = parse_bytes(buf.getvalue())
ok(any('different template versions' in e.reason for e in r.errors), 'sheets from two template versions are refused')

head('5b. NAMES: GREEK, CYRILLIC, &; AMOUNTS WITH COMMAS')
from crs.services import normalize as N                   # noqa: E402
for raw, want in (('Γιώργος', 'Giorgos'),
                  ('Παπαδόπουλος', 'Papadopoulos'),
                  ('ΘΕΟΔΩΡΟΣ', 'THEODOROS'),
                  ('Ευάγγελος', 'Evangelos'),
                  ('Ευθύμιος', 'Efthymios'),
                  ('Μπάμπης', 'Bampis'),
                  ('Ντίνος', 'Dinos'),
                  ('Μαΐου', 'Maiou'),
                  ('Иван Петров', 'Ivan Petrov'),
                  ('ЩЕРБАКОВ', 'SHCHERBAKOV'),
                  ('Smith & Partners Ltd', 'Smith and Partners Ltd'),
                  ('José Müller-Øst', 'Jose Muller-Ost')):
    v, err, c = N.normalize_string(raw, restrict_charset=True)
    ok(v == want and not err and c, 'names: -> %s, listed as tidied' % want, (v, err, c))
v, err, c = N.normalize_string('李小龍', restrict_charset=True)
ok(v is None and err and 'Latin letters' in err, 'a name with no Latin letters left is an error, not a blank', (v, err))
v, err, c = N.normalize_string('Γιώργος')
ok(v == 'Γιώργος', '  TINs and account numbers are not converted (only names and addresses)')
r = parse_bytes(edited([('Individual', 4, 'first', 'Γιώργος'),
                        ('Individual', 4, 'balance', '1,5')]))
a4 = [a for a in r.accounts if a.sheet == 'Individual' and a.row_number == 4]
ok(errs_at(r, 'Individual', 4, 'balance') and not a4, "amounts: '1,5' is an error (it used to become 15.00)")
S = summarise(r, [])
ok(any(k['label'] == "Values that can't be read" for k in S['errors']), "  grouped with values that can't be read",
   [k['label'] for k in S['errors']])
ok(any(k['label'].startswith('Greek written in Latin') for k in S['corrections']),
   '  and the Greek name is listed under Tidied for you', [k['label'] for k in S['corrections']])
for raw in ('1.234,56', '1,23'):
    ok(N.normalize_amount(raw)[1], "amounts: '%s' is refused, not guessed" % raw)
ok(str(N.normalize_amount('12,345,678.5')[0]) == '12345678.50', '  a real thousands comma still works')

head('5c. THE COLUMN GUIDE')
from openpyxl.utils import get_column_letter              # noqa: E402
from crs.services import column_guide as CG              # noqa: E402
from crs.services import reference_data as ref           # noqa: E402
keys = set(k for s in ('Individual', 'Organisation') for k, _h in P.LAYOUTS[(s, '3')] if k)
ok(keys == set(CG.GUIDE), 'every template v3 column has an entry, and no entry is for a column that is not there',
   sorted(keys ^ set(CG.GUIDE)))
for s in CG.build():
    L = P.Layout(s['sheet'], '3')
    cols = [c for g in s['groups'] for c in g['columns']]
    ok([(c['letter'], c['heading']) for c in cols] ==
       [(get_column_letter(L.col(c['key'])), L.headers[L.col(c['key']) - 1]) for c in cols]
       and len(cols) == L.ncols - 1,
       "%s: letters and headings are the workbook's own" % s['sheet'])
    ok(all(c['need'] and c['what'] and (c['ok'] or c['fail']) for c in cols),
       '  each says whether it is required, what to enter, and gives examples')
S_ = lambda **k: (N.normalize_string, k)                  # noqa: E731
M = lambda m: (N.normalize_mapped, dict(mapping=m, label='x'))  # noqa: E731
NORM = {'acct_num': S_(max_length=200), 'tin': S_(), 'in': S_(), 'cp_tin': S_(),
        'acct_num_type': (N.normalize_choice, dict(valid_set=ref.ACCOUNT_TYPES_V3, label='x')),
        'holder_type': (N.normalize_choice, dict(valid_set=ref.ACCT_HOLDER_TYPES, label='x')),
        'in_type': (N.normalize_choice, dict(valid_set=ref.IN_TYPES, label='x')),
        'fin_type': M(ref.FIN_ACCOUNT_TYPES), 'dd': M(ref.DD_PROCEDURES), 'joint': M(ref.JOINT),
        'self_cert': M(ref.SELF_CERT), 'cp_self_cert': M(ref.CP_SELF_CERT),
        'eq1': M(ref.EQUITY_ROLES), 'eq2': M(ref.EQUITY_ROLES),
        'cp_type1': M(ref.CTRL_PERSON_TYPES_V3), 'cp_type2': M(ref.CTRL_PERSON_TYPES_V3),
        'cp_type3': M(ref.CTRL_PERSON_TYPES_V3), 'joint_n': (N.normalize_count, {}),
        'birth': (N.normalize_date, {}), 'cp_birth': (N.normalize_date, {})}
for k in ('closed', 'dormant', 'undoc'):
    NORM[k] = (N.normalize_boolean, {})
for k in ('first', 'last', 'name', 'cp_first', 'cp_last'):
    NORM[k] = S_(restrict_charset=True)
for k in ('addr_free', 'cp_addr_free'):
    NORM[k] = S_(max_length=4000, restrict_charset=True)
for k in ('tax_res', 'tin_issuer', 'in_issuer', 'addr_cc', 'cp_tax_res', 'cp_tin_issuer', 'cp_addr_cc'):
    NORM[k] = (N.normalize_country, {})
for k in ('bal_curr', 'pay_div_c', 'pay_int_c', 'pay_gp_c', 'pay_oth_c'):
    NORM[k] = (N.normalize_currency, {})
for k in ('balance', 'pay_div', 'pay_int', 'pay_gp', 'pay_oth'):
    NORM[k] = (N.normalize_amount, {})


def literal(s):
    # "(empty)" and descriptions of a situation are not cell values.
    return s != '(empty)' and not any(w in s for w in (' with ', 'the same', 'any role', 'Joint ='))


def shown(k, v):
    if k == 'joint':
        return 'Yes' if v else 'No'
    if isinstance(v, bool):
        return 'TRUE' if v else 'FALSE'
    if NORM[k][0] is N.normalize_mapped:
        return {code: label for label, code in NORM[k][1]['mapping'].items()}.get(v, v)
    return str(v)


wrong = []
for k, e in CG.GUIDE.items():
    fn, kw = NORM[k]
    for i, o in e.get('ok', []):
        if not literal(i):
            continue
        v, err, _c = fn(i, **kw)
        want = i.strip() if o == 'unchanged' else o
        if err or shown(k, v) != want:
            wrong.append(('accepted', k, i, o, shown(k, v), err))
    for i, why in e.get('fail', []):
        if literal(i) and not fn(i, **kw)[1]:
            wrong.append(('fails', k, i, why))
ok(not wrong, 'every "accepted" example is accepted as shown and every "fails" example fails - '
   'checked with the same cleaning code the upload uses', wrong[:5])

head('6. THE SUMMARY')
S = summarise(R, EX)
ok(S['status'] != 'error' and S['counts'] == {'accounts': 20, 'errors': 0, 'warnings': 2,
   'corrections': len(R.corrections), 'excluded': 3}, 'sample: status and the five counts', S['counts'])
ok(sum(k['count'] for k in S['warnings']) == 2 and sum(k['count'] for k in S['excluded']) == 3,
   '  each warning and each person is in exactly one kind')
bad = parse_bytes(edited([('Individual', 4, 'first', None), ('Individual', 5, 'first', None),
                          ('Individual', 6, 'fin_type', 'Savings')]))
S = summarise(bad, [])
labels = [k['label'] for k in S['errors']]
ok(S['status'] == 'error' and S['counts']['errors'] == len(bad.errors), 'errors: status error, all counted')
ok('Required cells left empty' in labels and 'Values not on the allowed list' in labels,
   '  grouped by kind of problem', labels)
ok(sum(k['count'] for k in S['errors']) == len(bad.errors), '  no error lost or counted twice')
ok(all(k['example'] for k in S['errors']), '  each kind shows an example')

head('7. DRIVEN')
os.environ.setdefault('SECRET_KEY', 'test-only-not-a-secret')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
have_db = False
try:
    import django
    django.setup()
    from django.conf import settings as _dj
    if 'testserver' not in _dj.ALLOWED_HOSTS and '*' not in _dj.ALLOWED_HOSTS:
        _dj.ALLOWED_HOSTS = list(_dj.ALLOWED_HOSTS) + ['testserver']
    from django.db import transaction
    from django.test import Client
    from django.urls import reverse
    from django.contrib.auth.models import Permission, User
    from django.core.files.base import ContentFile
    from crs.models import CountryConfiguration, ReportingFI, Submission
    User.objects.exists()
    have_db = True
except Exception as e:                                       # noqa: BLE001
    skip('section 7', 'Django or the database would not start: %s' % str(e).split('\n')[0][:80])


class Rollback(Exception):
    """Nothing this suite writes survives it."""


if have_db:
    saved = []
    try:
        with transaction.atomic():
            u = User.objects.create_user('ra41crs', 'ra41crs@example.com', 'pw')
            for c in ('can_access_crs', 'can_edit_crs'):
                u.user_permissions.add(Permission.objects.get(codename=c))
            Cl = Client(SERVER_NAME='localhost')
            Cl.force_login(u)
            h = Cl.get(reverse('crs:index'))
            body = h.content.decode('utf-8', 'replace')
            ok(h.status_code == 200 and 'crsWorkbooksModal' in body and 'Sample Workbook' in body,
               'the hub shows the Workbooks tile and window', h.status_code)
            for name, fname in (('crs:download_template', 'CRS_Workbook_v3.xlsx'),
                                ('crs:download_sample', 'CRS_Workbook_v3_Sample.xlsx')):
                d = Cl.get(reverse(name))
                data = b''.join(d.streaming_content) if getattr(d, 'streaming', False) else d.content
                ok(d.status_code == 200 and fname in d.get('Content-Disposition', '') and data[:2] == b'PK',
                   '%s downloads as %s' % (name.split(':')[1], fname), (d.status_code, d.get('Content-Disposition')))
            anon = Client(SERVER_NAME='localhost').get(reverse('crs:download_sample'))
            ok(anon.status_code in (302, 403), '  signed out: no download', anon.status_code)

            cy, _ = CountryConfiguration.objects.get_or_create(
                country_code='ZZ', defaults={'country_name': 'Test land', 'default_currency': 'EUR'})
            fi = ReportingFI.objects.create(name='RA41 Test FI', res_country_code='CY',
                                            address_country_code='CY', address_free='Nicosia')
            s = Submission.objects.create(reporting_fi=fi, country_config=cy, year=2026,
                                          sending_company_in='12345678X', message_ref_id='RA41-T', created_by=u)
            s.uploaded_excel.save('ra41_sample.xlsx', ContentFile(SAMPLE_BYTES), save=True)
            saved.append(s.uploaded_excel)
            p = Cl.get(reverse('crs:submission_detail', args=[s.pk]))
            page = p.content.decode('utf-8', 'replace')
            ok(p.status_code == 200, 'the submission page opens with the sample uploaded', p.status_code)
            ok('Ready to build the XML' in page and 'warnings to check' in page,
               '  the status line and the counts', page[page.find('Excel Validation'):][:200])
            ok('Left out of the XML' in page and 'FATCA' in page, '  the people left out, with the reason')
            ok('Under 18 at the end of the reporting year' in page, '  the under-18 warning')
            ok('RA41, 3 Dec 2026' not in page, '  no template comment leaks onto the page')
            ok(page.count('id="crsColumnGuideModal"') == 1 and page.count('data-target="#crsColumnGuideModal"') == 2,
               '  the Column Guide is on the page, opened from the Excel card and from Excel Validation')
            ok('Account Number Type' in page and 'Ctrl. Person Type 2' in page and 'Fails' in page,
               "  with both sheets' columns and their examples")
            ok(body.count('id="crsColumnGuideModal"') == 1 and 'id="crsOpenColumnGuide"' in body,
               'the hub has the Column Guide, opened from the Workbooks window')
            raise Rollback
    except Rollback:
        pass
    finally:
        for f in saved:
            try:
                f.storage.delete(f.name)
            except Exception:                               # noqa: BLE001
                pass

head('8. REGISTERED')
import alv_rounds as RR                                     # noqa: E402
ok(SUFFIX in RR.ROUNDS, '%s is in alv_rounds.ROUNDS' % SUFFIX)
ok("'%s'" % ME in read(J(ROOT, PS1)), 'on the push gate suite list')
ok(os.path.isfile(J(ROOT, PATCHER)), 'the patcher is on disk')

print('')
print('=' * 74)
print('%d passed, %d failed, %d skipped' % (passed, failed, skipped))
print('=' * 74)
sys.exit(1 if failed else 0)
