# -*- coding: utf-8 -*-
"""test_ra52_fatca_workbooks.py - round RA52, 8 Dec 2026.

RELEASE RA52 - FATCA REPORTING: THE GIIN AND THE WORKBOOKS.

Demetri, 8 Dec 2026: "I agree to add the GIIN Column to CRS" - "we must add a
column called GIIN - and a "Yes or No" type answer showing if there is a GIIN
specifically for that Institution" (and keep the INs column).

    - the GIIN is the FI's Identification Number of type GIIN (no new field):
      its format is checked (XXXXXX.XXXXX.XX.XXX), it is stored in capitals,
      and an FI has one at most.
    - the shared FI list: a GIIN column, Yes / No, beside INs.
    - FATCA home: the FI tile counts FIs with a GIIN; the Workbooks tile
      opens the CRS Workbooks window with FATCA's blank and sample workbooks
      and Column Guide (fatca.services.workbook builds all three from one
      list of columns, in the CRS workbook's look).
    - crs/_column_guide.html takes a title and the two links, so FATCA uses
      it as it is; CRS passes none and is unchanged.
    - Help: CRS Reporting FIs (GIIN), FATCA (Reporting FIs, Workbooks).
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
import datetime as dt
from types import SimpleNamespace as NS

ROOT = os.getcwd()
sys.path.insert(0, ROOT)

SUFFIX = '.bak_ra52'
ME = 'test_ra52_fatca_workbooks.py'
PATCHER = 'apply_ra52_fatca_workbooks.py'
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
for f in ('fatca/services/__init__.py', 'fatca/services/workbook.py'):
    ok(os.path.isfile(J(ROOT, f)), 'shipped: %s' % f)
FL = read(J(ROOT, 'crs/templates/crs/fi_list.html'))
th = re.findall(r'<th[^>]*>([^<]*)</th>', FL[:FL.index('</thead>')])
ok(th[:6] == ['Name', 'Residence', 'INs', 'GIIN', 'Status', 'Last Updated'],
   'FI LIST: the INs column kept, GIIN beside it', th)
ok(sum(int(w) for w in re.findall(r'width: (\d+)%', FL[:FL.index('</thead>')])) == 100, '  the widths still add to 100%')
ok('<td data-label="GIIN">{% if fi.giin %}<span class="alv-pill alv-pill-good"' in FL and '>No</span>' in FL,
   '  Yes or No, as Status is shown')
V = read(J(ROOT, 'crs/views/fi.py'))
ok('giin=Max("ins__in_value", filter=Q(ins__in_type="GIIN"))' in V, '  the GIIN is the FI\'s IN of type GIIN')
G = read(J(ROOT, 'crs/templates/crs/_column_guide.html'))
ok('{{ cg_title|default:"template v3" }}' in G and "{% else %}{% url 'crs:download_template' %}{% endif %}" in G,
   'COLUMN GUIDE: one pop-up for both; CRS gets its own title and links by default')
FI = read(J(ROOT, 'fatca/templates/fatca/index.html'))
ok('data-target="#fatcaWorkbooksModal"' in FI and '{% include "crs/_column_guide.html" %}' in FI
   and "{% url 'fatca:download_template' %}" in FI and "{% url 'fatca:download_sample' %}" in FI,
   'FATCA HOME: Workbooks opens - blank, sample and the Column Guide')
ok('{{ giin_count }} with a GIIN' in FI and FI.count('class="crs-btn coming-soon"') == 1,
   '  the FI tile counts GIINs; only Submissions is still to come')
H = read(J(ROOT, 'pages/help_content/fatca.html'))
ok('data-tab-slug="fatca-workbooks"' in H and 'FATCA101&ndash;105' in H and 'FATCA101&ndash;106' not in H,
   'HELP (FATCA): a Workbooks tab; holder types 101-105')
ok('GIIN and FATCA' in read(J(ROOT, 'pages/help_content/crs.html')), 'HELP (CRS): the GIIN on an FI')

os.environ.setdefault('SECRET_KEY', 'test-only-not-a-secret')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django                                                 # noqa: E402
django.setup()

head('2. THE GIIN')
from crs.forms import ReportingFIINForm, GIIN_RE              # noqa: E402
f = ReportingFIINForm(dict(in_type='GIIN', in_value=' 98q96b.00000.le.250 ', issued_by='us'))
ok(f.is_valid() and f.cleaned_data['in_value'] == '98Q96B.00000.LE.250' and f.cleaned_data['issued_by'] == 'US',
   'a GIIN in small letters is stored in capitals', getattr(f, 'errors', ''))
for bad in ('98Q96B00000LE250', '98Q96B.00000.LE.25', '98Q96B.00000.L1.250', '98Q96B.0000.LE.250'):
    f = ReportingFIINForm(dict(in_type='GIIN', in_value=bad, issued_by='US'))
    ok(not f.is_valid() and 'in_value' in f.errors, 'refused: %s' % bad)
f = ReportingFIINForm(dict(in_type='TIN', in_value='12345678X', issued_by='CY'))
ok(f.is_valid(), 'a TIN is not held to the GIIN shape')

head('3. THE WORKBOOKS')
from openpyxl import load_workbook                            # noqa: E402
from fatca.services import workbook as W                      # noqa: E402
from crs.services import reference_data as ref                # noqa: E402
blank = load_workbook(io.BytesIO(W.build()))
ok(blank.sheetnames == ['Individual', 'Organisation', 'Lists'], 'three sheets, as CRS', blank.sheetnames)
crs = load_workbook(J(ROOT, 'crs/static/crs/templates/crs_template.xlsx'))
for s in ('Individual', 'Organisation'):
    ws, cw = blank[s], crs[s]
    ok(ws.freeze_panes == cw.freeze_panes == 'C4', '%s: panes frozen at C4' % s)
    ok(ws['B1'].value.endswith('Template v1 (FATCA XML Schema v2.0.1)') and ws['B1'].font.bold and ws['B1'].font.size == cw['B1'].font.size,
       '%s: the title row, in the CRS font' % s)
    ok(ws['B3'].fill.fgColor.rgb == cw['B3'].fill.fgColor.rgb and ws['B3'].border.left.style == cw['B3'].border.left.style
       and ws.row_dimensions[3].height == cw.row_dimensions[3].height, '%s: headings styled as CRS' % s)
    ok(ws['B2'].value == 'ACCOUNT' and ws['B2'].fill.fgColor.rgb == cw['B2'].fill.fgColor.rgb, '%s: the ACCOUNT band in CRS blue' % s)
    heads = [h for _l, _k, h in W.layout(s)]
    ok([ws.cell(3, i + 2).value for i in range(len(heads))] == heads and ws.max_row == 3, '%s: headings only, no data' % s)
    crs_heads = [cw.cell(3, i).value for i in range(2, cw.max_column + 1)]
    ok(heads[:3] == crs_heads[:3] == ['Account Number', 'Account Number Type', 'Closed'], '%s: starts as the CRS sheet' % s)
    ok(len(ws.data_validations.dataValidation) >= 4, '%s: drop-downs' % s)
ind = [h for _l, _k, h in W.layout('Individual')]
org = [h for _l, _k, h in W.layout('Organisation')]
ok('US TIN' in ind and 'Nationality' in ind and 'Dormant' not in ind and 'Due Diligence' not in ind,
   'Individual: US TIN and Nationality; no CRS-only columns')
ok('Account Holder Type' in org and org.count('US TIN') == 1 and org[-9] == 'First Name', 'Organisation: substantial owner columns at the end')
L = blank['Lists']
names = dict(blank.defined_names.items())
ok(set(names) == {'Countries', 'Currencies', 'AccountTypes', 'Booleans', 'AcctHolderTypes', 'YesNo'},
   'the named lists behind the drop-downs', sorted(names))
ah = [L.cell(r, 5).value for r in range(2, 8)]
ok(ah[:5] == ['FATCA101', 'FATCA102', 'FATCA103', 'FATCA104', 'FATCA105'] and ah[5] is None,
   'holder types FATCA101-105 - never FATCA106 (US Government use only)', ah)
ok(names['Countries'].attr_text == 'Lists!$A$2:$A$%d' % (len(ref.COUNTRIES) + 1), 'Countries covers the whole list')

sample = load_workbook(io.BytesIO(W.build(sample=True)))
si, so = sample['Individual'], sample['Organisation']
ok(si.max_row == 3 + len(W.SAMPLE['Individual']) and so.max_row == 3 + len(W.SAMPLE['Organisation']), 'SAMPLE: every scenario row')
ok(all(si.cell(r, 1).value for r in range(4, si.max_row + 1)) and all(so.cell(r, 1).value for r in range(4, so.max_row + 1)),
   '  column A names each scenario, as CRS')
col = {k: i + 2 for i, (k, _h, _b, _w) in enumerate(W.COLUMNS['Individual'])}
tins = [si.cell(r, col['tin']).value for r in range(4, si.max_row + 1)]
ok(all(re.match(r'^000\d{6}$', t) for t in tins), '  made-up US TINs only (they start 000)', tins)
hold = {so.cell(r, [k for k, *_ in W.COLUMNS['Organisation']].index('holder_type') + 2).value for r in range(4, so.max_row + 1)}
ok({'FATCA101', 'FATCA102', 'FATCA103', 'FATCA104'} <= hold and 'FATCA106' not in hold, '  organisations: FATCA101 to 104', hold)

guide = W.column_guide()
ok([g['sheet'] for g in guide] == ['Individual', 'Organisation'], 'GUIDE: both sheets')
allc = [c for g in guide for gr in g['groups'] for c in gr['columns']]
ok(all(c['what'] and c['need'] and c['letter'] for c in allc), '  every column has what, need and its letter')
ok(sum(len(gr['columns']) for gr in guide[1]['groups']) == len(W.COLUMNS['Organisation']), '  every Organisation column')
ok(any(c['key'] == 'holder_type' and 'FATCA106' in str(c['fail']) for c in allc), '  FATCA106 shown as failing')

head('4. DRIVEN')
have_db = False
try:
    from django.db import transaction
    from django.test import Client
    from django.contrib.auth.models import User, Permission
    from pages.models import UserProfile
    from pages.workspace import ensure_workspace
    from crs.models import ReportingFI, ReportingFIIN
    ReportingFI.objects.exists()
    have_db = True
except Exception as e:                                        # noqa: BLE001
    skip('section 4', 'the database would not start: %s' % str(e).split('\n')[0][:80])


class Rollback(Exception):
    """Nothing this suite writes survives it."""


if have_db:
    from django.conf import settings as _dj
    if 'testserver' not in _dj.ALLOWED_HOSTS and '*' not in _dj.ALLOWED_HOSTS:
        _dj.ALLOWED_HOSTS = list(_dj.ALLOWED_HOSTS) + ['testserver']
    try:
        with transaction.atomic():
            acc = Permission.objects.get(codename='can_access_crs', content_type__app_label='auth')
            edit = Permission.objects.get(codename='can_edit_crs', content_type__app_label='auth')
            u = User.objects.create_user('ra52fatca', 'ra52fatca@example.com', 'x')
            u.user_permissions.add(acc, edit)
            UserProfile.objects.update_or_create(user=u, defaults={'workspace': ensure_workspace(u)})
            A = Client(SERVER_NAME='localhost')
            A.force_login(u)
            n = User.objects.create_user('ra52none', 'ra52none@example.com', 'x')
            UserProfile.objects.update_or_create(user=n, defaults={'workspace': ensure_workspace(n)})
            N = Client(SERVER_NAME='localhost')
            N.force_login(n)

            before = ReportingFI.objects.filter(is_active=True, ins__in_type='GIIN').distinct().count()
            fa = ReportingFI.objects.create(name='RA52 Test Bank A', res_country_code='CY', address_country_code='CY', address_free='x')
            ReportingFIIN.objects.create(fi=fa, in_type='TIN', in_value='RA52TIN1', issued_by='CY')
            ReportingFIIN.objects.create(fi=fa, in_type='GIIN', in_value='RA52AA.00000.LE.196', issued_by='US')
            fb = ReportingFI.objects.create(name='RA52 Test Bank B', res_country_code='CY', address_country_code='CY', address_free='x')
            ReportingFIIN.objects.create(fi=fb, in_type='TIN', in_value='RA52TIN2', issued_by='CY')
            h = A.get('/crs/fis/').content.decode('utf-8')
            ra = h[h.index('RA52 Test Bank A'):h.index('RA52 Test Bank A') + 2500]
            rb = h[h.index('RA52 Test Bank B'):h.index('RA52 Test Bank B') + 2500]
            ok('title="RA52AA.00000.LE.196">Yes</span>' in ra and '>2</span>' in ra, 'LIST: Bank A - GIIN Yes, 2 INs')
            ok('alv-pill-neutral">No</span>' in rb[:rb.index('data-label="Status"')] and '>1</span>' in rb, 'LIST: Bank B - GIIN No, 1 IN')
            h = A.get('/fatca/').content.decode('utf-8')
            ok('%d with a GIIN' % (before + 1) in h, 'FATCA HOME: the GIIN count')
            ok('fatcaWorkbooksModal' in h and 'Column Guide &middot; FATCA template v1' in h and 'US TIN' in h
               and '/fatca/workbooks/blank/' in h and 'crs/workbooks' not in h.lower().replace('crs-wb', ''),
               '  Workbooks window and FATCA Column Guide')
            h = A.get('/crs/').content.decode('utf-8')
            ok('Column Guide &middot; template v3' in h and 'FATCA template' not in h, 'CRS HOME: its own Column Guide, unchanged')
            r = A.get('/fatca/workbooks/blank/')
            ok(r.status_code == 200 and 'FATCA_Workbook_v1.xlsx' in r['Content-Disposition']
               and load_workbook(io.BytesIO(r.content)).sheetnames[0] == 'Individual', 'DOWNLOAD: the blank workbook')
            r = A.get('/fatca/workbooks/sample/')
            ok(r.status_code == 200 and 'FATCA_Workbook_v1_Sample.xlsx' in r['Content-Disposition'], 'DOWNLOAD: the sample')
            r = N.get('/fatca/workbooks/blank/')
            ok(r.status_code in (302, 403), 'without CRS access, no download (%s)' % r.status_code)

            data = {'name': 'RA52 Test Bank A', 'name_type': fa.name_type or '', 'res_country_code': 'CY',
                    'address_country_code': 'CY', 'address_type': fa.address_type or '', 'address_free': 'x',
                    'contact': '', 'is_active': 'on',
                    'ins-TOTAL_FORMS': '3', 'ins-INITIAL_FORMS': '0', 'ins-MIN_NUM_FORMS': '0', 'ins-MAX_NUM_FORMS': '1000',
                    'ins-0-in_type': 'GIIN', 'ins-0-in_value': 'RA52BB.00000.LE.196', 'ins-0-issued_by': 'US',
                    'ins-1-in_type': 'GIIN', 'ins-1-in_value': 'RA52CC.00000.LE.196', 'ins-1-issued_by': 'US',
                    'ins-2-in_type': '', 'ins-2-in_value': '', 'ins-2-issued_by': ''}
            from crs.forms import ReportingFIINFormSet               # noqa: E402
            fs = ReportingFIINFormSet(data, instance=ReportingFI(), prefix='ins')
            ok(not fs.is_valid() and 'one GIIN' in str(fs.non_form_errors()), 'FORM: two GIINs on one FI refused')
            data['ins-1-in_type'] = 'TIN'
            fs = ReportingFIINFormSet(data, instance=ReportingFI(), prefix='ins')
            ok(fs.is_valid(), 'FORM: a GIIN and a TIN together are fine', fs.errors)
            raise Rollback
    except Rollback:
        pass

head('5. REGISTERED')
import alv_rounds as RR                                       # noqa: E402
ok(SUFFIX in RR.ROUNDS, '%s is in alv_rounds.ROUNDS' % SUFFIX)
ok("'%s'" % ME in read(J(ROOT, PS1)), 'on the push gate suite list')
ok(os.path.isfile(J(ROOT, PATCHER)), 'the patcher is on disk')

print('')
print('=' * 74)
print('%d passed, %d failed, %d skipped' % (passed, failed, skipped))
print('=' * 74)
sys.exit(1 if failed else 0)
