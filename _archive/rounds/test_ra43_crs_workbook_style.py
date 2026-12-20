# -*- coding: utf-8 -*-
"""test_ra43_crs_workbook_style.py - round RA43, 4 Dec 2026.

RELEASE RA43 - CRS: DEMETRI'S RESTYLED BLANK WORKBOOK; THE SAMPLE REBUILT ON IT.

Demetri, 4 Dec 2026: "If I download the Blank Workbook and I then make some
cosmetic changes. Could you then upload it and make this the downloadable
workbook? Also, could you transfer the sample data to the new workbook for
the sample workbook on the system?" - "I have made just cosmetic changes,
centering, lines, etc."

    - crs_template.xlsx is his file, byte for byte.
    - crs_sample.xlsx is his file with the 20 sample accounts poured in as
      values only (his styling kept), column A widened so the scenario
      names read in full.
    - Nothing the upload relies on moved: sheet names, row-3 headings,
      drop-downs, named lists, number formats, panes. The sample reads
      exactly as before (20 accounts, 0 errors, 5 warnings, 3 left out).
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

import hashlib
import io
import os
import sys

ROOT = os.getcwd()
sys.path.insert(0, ROOT)

SUFFIX = '.bak_ra43'
ME = 'test_ra43_crs_workbook_style.py'
PATCHER = 'apply_ra43_crs_workbook_style.py'
PS1 = 'Push-PendingChanges.ps1'
J = os.path.join
TDIR = J(ROOT, 'crs/static/crs/templates')
BLANK, SAMPLE = J(TDIR, 'crs_template.xlsx'), J(TDIR, 'crs_sample.xlsx')
BLANK_SHA = '140c4f10c2c0e534'      # Demetri's file, with RA44's "Not known" taken out of four lists
# (was 3457b5bd3eef16b3 as he sent it, 4 Dec 2026)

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


def sha(p):
    with open(p, 'rb') as fh:
        return hashlib.sha1(fh.read()).hexdigest()[:16]


def load(p):
    from openpyxl import load_workbook
    with open(p, 'rb') as fh:
        return load_workbook(io.BytesIO(fh.read()))


head('1. THE BLANK WORKBOOK IS HIS')
from crs.services import parser as P                     # noqa: E402
from crs.services import xml_builder as XB               # noqa: E402
ok(sha(BLANK) == BLANK_SHA, 'crs_template.xlsx is Demetri\'s restyled file, byte for byte', sha(BLANK))
B = load(BLANK)
ok(B.sheetnames == ['Individual', 'Organisation', 'Lists'], 'the three sheets, named as the upload expects')
for s in ('Individual', 'Organisation'):
    L = P.Layout(s, '3')
    ok([str(B[s].cell(3, c).value or '').strip() for c in range(2, L.ncols + 1)] == L.headers[1:],
       '%s: row-3 headings are the v3 layout, in order' % s)
    ok(B[s].freeze_panes == 'C4' and not any(B[s].cell(r, c).value for r in range(4, 40) for c in range(1, L.ncols + 1)),
       '  panes at C4, no data rows')
ok(sum(len(B[s].data_validations.dataValidation) for s in ('Individual', 'Organisation')) == 27
   and len(B.defined_names) == 12, '27 drop-downs and the 12 named lists they read')
with open(BLANK, 'rb') as fh:
    r = P.parse(fh, schema_version='3.0', reporting_year=2026)
ok(r.template_version == '3' and not r.errors and not r.accounts, 'it reads as an empty template v3, no errors')

head('2. THE SAMPLE IS HIS STYLE WITH THE SAME DATA')
S = load(SAMPLE)
same_look = True
look = repr          # openpyxl's style proxies compare by identity; their repr is the value
for s in ('Individual', 'Organisation'):
    for row in B[s].iter_rows(min_row=1, max_row=3):
        for c in row:
            d = S[s][c.coordinate]
            if (c.value != d.value or look(c.font) != look(d.font) or look(c.fill) != look(d.fill)
                    or look(c.border) != look(d.border) or look(c.alignment) != look(d.alignment)):
                same_look = False
    for row in B[s].iter_rows(min_row=4, max_row=60, min_col=2):
        for c in row:
            d = S[s][c.coordinate]
            if (c.number_format != d.number_format or look(c.border) != look(d.border)
                    or look(c.alignment) != look(d.alignment) or look(c.font) != look(d.font)):
                same_look = False
ok(same_look, 'headings rows 1-3 and the data cells carry the Blank Workbook\'s styling')
ok(all(S[s].column_dimensions['A'].width >= 40 for s in ('Individual', 'Organisation')),
   'column A is wide enough for the scenario names (sample only)')
WAS = J(TDIR, 'crs_sample.xlsx' + SUFFIX)
if os.path.isfile(WAS):
    W = load(WAS)
    vals = lambda wb: [(s, c.coordinate, c.value) for s in ('Individual', 'Organisation')    # noqa: E731
                       for row in wb[s].iter_rows(min_row=4) for c in row if c.value is not None]
    # RA44 - these cells changed: "Not known" answers replaced and the rows
    # that broke the OECD cross-checks (60018, 60021) put right.
    RA44 = {('Individual', c) for c in ('A7', 'Z7', 'AA7', 'AB7', 'AC7', 'A8', 'N8')} | \
           {('Organisation', c) for c in ('A8', 'AH8', 'AL8', 'B7', 'C7', 'B10', 'C10')}
    keep = lambda v: [x for x in v if (x[0], x[1]) not in RA44]                  # noqa: E731
    ok(keep(vals(W)) == keep(vals(S)), 'every sample value is the one it was before, but RA44\'s (%d cells)' % len(vals(S)))
else:
    skip('the RA42 sample', 'no %s backup' % SUFFIX)
with open(SAMPLE, 'rb') as fh:
    R = P.parse(fh, schema_version='3.0', reporting_year=2026)
ok((len(R.accounts), len(R.errors), len(R.warnings), len(XB.excluded_people(R, 'CY'))) == (20, 0, 2, 3),
   'it reads as before: 20 accounts, 0 errors, 2 warnings (RA44: no Not known), 3 left out of the XML')

head('3. DRIVEN')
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
    from django.contrib.auth.models import Permission, User
    User.objects.exists()
    have_db = True
except Exception as e:                                       # noqa: BLE001
    have_db = False
    skip('section 3', 'Django or the database would not start: %s' % str(e).split('\n')[0][:80])


class Rollback(Exception):
    """Nothing this suite writes survives it."""


if have_db:
    try:
        with transaction.atomic():
            u = User.objects.create_user('ra43crs', 'ra43crs@example.com', 'pw')
            u.user_permissions.add(Permission.objects.get(codename='can_access_crs'))
            Cl = Client(SERVER_NAME='localhost')
            Cl.force_login(u)
            for name, path in (('crs:download_template', BLANK), ('crs:download_sample', SAMPLE)):
                d = Cl.get(reverse(name))
                data = b''.join(d.streaming_content) if getattr(d, 'streaming', False) else d.content
                with open(path, 'rb') as fh:
                    ok(d.status_code == 200 and data == fh.read(), '%s serves this file' % name.split(':')[1])
            raise Rollback
    except Rollback:
        pass

head('4. REGISTERED')
import alv_rounds as RR                                     # noqa: E402
ok(SUFFIX in RR.ROUNDS, '%s is in alv_rounds.ROUNDS' % SUFFIX)
ok("'%s'" % ME in read(J(ROOT, PS1)), 'on the push gate suite list')
ok(os.path.isfile(J(ROOT, PATCHER)), 'the patcher is on disk')

print('')
print('=' * 74)
print('%d passed, %d failed, %d skipped' % (passed, failed, skipped))
print('=' * 74)
sys.exit(1 if failed else 0)
