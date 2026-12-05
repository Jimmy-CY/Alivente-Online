# -*- coding: utf-8 -*-
"""test_ra42_crs_xml_v3.py - round RA42, 3 Dec 2026.

RELEASE RA42 - CRS: THE XML BUILDER WRITES SCHEMA v3.0.
The third of four releases moving the CRS module to the amended CRS.

    - The country's Schema Version picks the file: "3.0" writes CRS XML
      Schema v3.0 (urn:oecd:ties:crs:v3), anything else v2.0 exactly as
      before. Every country stays on 2.0 until RA43 switches it.
    - v3.0 adds, in the schema's order: EquityInterestType and SelfCert in
      AccountHolder; every CtrlgPersonType (CRS800 for not known) and a
      SelfCert in ControllingPerson; DDProcedure, AccountType and
      JointAccount/Number after the payments; OECD606 for an E-money
      Product; amounts with two decimals.
    - A v2.0 file is unchanged, except an E-money Product is now typed
      OECD605 (Other) rather than carrying no type.
    - Schema Version accepts only 2.0 or 3.0; the XSD banner names the
      file's own version; Number of Holders is capped at 200 (the schema's).
    - Every file built from the Sample Workbook passes the official OECD
      schema of its version.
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

SUFFIX = '.bak_ra42'
ME = 'test_ra42_crs_xml_v3.py'
PATCHER = 'apply_ra42_crs_xml_v3.py'
PS1 = 'Push-PendingChanges.ps1'
J = os.path.join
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
XB_SRC = read(J(ROOT, 'crs/services/xml_builder.py'))
HELP = read(J(ROOT, 'pages/help_content/crs.html'))
DET = read(J(ROOT, 'crs/templates/crs/submission_detail.html'))
FORMS = read(J(ROOT, 'crs/forms.py'))
ok('NS_CRS_V3 = "urn:oecd:ties:crs:v3"' in XB_SRC and 'def schema_for(country_config)' in XB_SRC,
   'the builder knows both schemas and picks one per country')
ok('SCHEMA_LOCATION = "urn:oecd:ties:crs:v2 CrsXML_v2.0.xsd"' in XB_SRC, '  v2.0 is still there, unchanged')
ok('conforms to the OECD CRS Schema v{{ v.schema }}' in DET and 'Schema v2.0.' not in DET,
   'the XSD banner names the file\'s own schema version')
ok('def clean_oecd_version' in FORMS, 'Schema Version accepts only 2.0 or 3.0')
ok('What a v3.0 file adds' in HELP and 'schema v4.0' not in HELP and 'reported (not yet confirmed)' in HELP,
   'HELP: what v3.0 adds; the old "schema v4.0" claim is gone; Cyprus dates marked unconfirmed')
ok('<code>2.0</code> or <code>3.0</code>' in HELP, 'HELP: Schema Version explains both values')

head('2. EVERY FILE PASSES ITS OFFICIAL SCHEMA')
from lxml import etree                                    # noqa: E402
from crs.services import parser as P                     # noqa: E402
from crs.services import xml_builder as XB               # noqa: E402
from crs.services.xml_validator import validate, schema_version_of  # noqa: E402


def sub(ver, strategy='split_by_residence'):
    cc = NS(oecd_version=ver, receiving_country_strategy=strategy,
            fi_doc_ref_id_template='[SENDING_FI_IN][YEAR]FI',
            account_doc_ref_id_template='[SENDING_FI_IN][YEAR][UUID]')
    fi = NS(res_country_code='CY',
            ins=NS(all=lambda: [NS(in_value='HE12345', issued_by='CY', in_type='BRN')]),
            name='Example FI Ltd', name_type='legal', address_country_code='CY',
            address_free='Nicosia', address_type='business', contact=None)
    return NS(country_config=cc, reporting_fi=fi, sending_company_in='12345678X',
              transmitting_country='CY', warning=None, message_ref_id='CY2026TEST',
              message_type='CRS701', corr_message_ref_id=None,
              reporting_period=date(2026, 12, 31), document_type='OECD1', year=2026)


def parse(ver):
    with open(SAMPLE, 'rb') as fh:
        return P.parse(fh, schema_version=ver, reporting_year=2026)


PR = {v: parse(v) for v in ('2.0', '3.0')}
ok(all(PR[v].is_valid for v in PR), 'the Sample Workbook parses for both versions')
for ver in ('2.0', '3.0'):
    for strat in ('split_by_residence', 'combined_domestic'):
        files = XB.build_all(sub(ver, strat), PR[ver])
        bad = []
        for rc, x in files.items():
            r = validate(x)
            if not r.is_valid or schema_version_of(x) != ver:
                bad.append((rc, schema_version_of(x), [e.message[:120] for e in r.errors[:2]]))
        ok(files and not bad, 'v%s %s: %d file(s), every one valid against the official v%s schema'
           % (ver, strat.split('_')[0], len(files), ver), bad)
    nil = list(XB.build_nil(sub(ver)).values())[0]
    ok(validate(nil).is_valid and schema_version_of(nil) == ver, 'v%s nil return: valid' % ver)
ok(XB.schema_for(NS(oecd_version=' 3.0 ')) is XB.SCHEMA_V3 and XB.schema_for(NS(oecd_version='2.0')) is XB.SCHEMA_V2
   and XB.schema_for(NS(oecd_version='')) is XB.SCHEMA_V2, 'only "3.0" picks v3.0; anything else stays on v2.0')

head('3. WHAT A v3.0 FILE SAYS')
N3 = {'crs': XB.NS_CRS_V3, 'cfc': XB.NS_CFC}
X3 = etree.fromstring(XB.build_all(sub('3.0', 'combined_domestic'), PR['3.0'])['CY'])
reps = X3.findall('.//crs:AccountReport', N3)
local = lambda e: etree.QName(e).localname              # noqa: E731
ok(X3.get('version') == '3.0' and 'CrsXML_v3.0.xsd' in X3.get('{http://www.w3.org/2001/XMLSchema-instance}schemaLocation'),
   'root: version 3.0 and the v3.0 schemaLocation')
ok(all([local(c) for c in r][-3:-1] == ['DDProcedure', 'AccountType'] or
       [local(c) for c in r][-2:] == ['DDProcedure', 'AccountType'] for r in reps),
   'every report ends DDProcedure, AccountType (then JointAccount when joint)')
joint = [r for r in reps if r.find('crs:JointAccount', N3) is not None]
ok(joint and all(r.findtext('crs:JointAccount/crs:Number', namespaces=N3) == '2' for r in joint)
   and local(joint[0][-1]) == 'JointAccount', 'a joint account carries JointAccount/Number, last')
holders = [r.find('crs:AccountHolder', N3) for r in reps]
ok(all([local(c) for c in h if local(c) != 'EquityInterestType'][0] == 'SelfCert' for h in holders),
   'AccountHolder: SelfCert before the Individual / Organisation (after any EquityInterestType)')
eq = [h for h in holders if h.find('crs:EquityInterestType', N3) is not None]
ok(eq and local(eq[0][0]) == 'EquityInterestType', '  an equity holder\'s role comes first')
cps = X3.findall('.//crs:ControllingPerson', N3)
ok(cps and all(local(cp[0]) == 'Individual' and local(cp[-1]) == 'SelfCert'
               and all(local(c) == 'CtrlgPersonType' for c in cp[1:-1]) and len(cp) >= 3 for cp in cps),
   'ControllingPerson: Individual, one or more CtrlgPersonType, then SelfCert')
ok(any(len(cp.findall('crs:CtrlgPersonType', N3)) > 1 for cp in cps), '  a person with two roles has both')
# RA44 - no transitional code on a new report ("Not known" is refused).
ok(not any(e.text in ('CRS800', 'CRS900', 'CRS1000', 'CRS1100', 'CRS1200') for e in X3.iter()),
   '  no transitional "not reported" code anywhere (RA44)')
ok(any(r.find('crs:AccountNumber', N3).get('AcctNumberType') == 'OECD606' for r in reps), 'E-money Product: OECD606')
amts = [e.text for e in X3.iter('{%s}AccountBalance' % XB.NS_CRS_V3)] + \
       [e.text for e in X3.iter('{%s}PaymentAmnt' % XB.NS_CRS_V3)]
ok(amts and all(re.fullmatch(r'\d+\.\d\d', a) for a in amts), 'amounts have two decimals', amts[:4])

head('4. A v2.0 FILE IS AS IT WAS')
X2 = etree.fromstring(XB.build_all(sub('2.0', 'combined_domestic'), PR['2.0'])['CY'])
N2 = {'crs': XB.NS_CRS}
ok(not any(etree.QName(e).localname in ('SelfCert', 'DDProcedure', 'AccountType', 'JointAccount', 'EquityInterestType')
           for e in X2.iter()), 'no v3.0 element in a v2.0 file')
a2 = [e.text for e in X2.iter('{%s}AccountBalance' % XB.NS_CRS)]
ok(a2 and all(re.fullmatch(r'\d+', a) for a in a2), 'amounts in whole units, as before', a2[:4])
ok(not any(e.text == 'CRS800' for e in X2.iter('{%s}CtrlgPersonType' % XB.NS_CRS)), '"Not known" CP type is left out (v2.0 has no CRS800)')
em = [r for r in X2.iter('{%s}AccountNumber' % XB.NS_CRS) if r.text.startswith('EMONEY')]
ok(em and em[0].get('AcctNumberType') == 'OECD605', 'E-money Product: OECD605 (Other)')
# THE CONTROL: the RA41 builder, on the same data, writes the same file apart
# from the timestamp, the random DocRefIds and that E-money type.
import importlib.util                                       # noqa: E402
_was = J(ROOT, 'crs/services/xml_builder.py' + SUFFIX)
if os.path.isfile(_was):
    import importlib.machinery                              # noqa: E402
    spec = importlib.util.spec_from_file_location(
        'xb_was', _was, loader=importlib.machinery.SourceFileLoader('xb_was', _was))
    XW = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(XW)

    def norm(b):
        s = b.decode('utf-8')
        s = re.sub(r'<crs:Timestamp>[^<]*</crs:Timestamp>', '', s)
        s = re.sub(r'<stf:DocRefId>[^<]*</stf:DocRefId>', '', s)
        # RA44 - a combined file no longer adds _CY to its MessageRefId.
        s = re.sub(r'(<crs:MessageRefId>[^<]*?)_[A-Z]{2}(</crs:MessageRefId>)', r'\1\2', s)
        return s.replace(' AcctNumberType="OECD605" ClosedAccount="false" UndocumentedAccount="false" DormantAccount="false">EMONEY',
                         ' ClosedAccount="false" UndocumentedAccount="false" DormantAccount="false">EMONEY')
    same = []
    for strat in ('split_by_residence', 'combined_domestic'):
        now = XB.build_all(sub('2.0', strat), PR['2.0'])
        was = XW.build_all(sub('2.0', strat), PR['2.0'])
        same.append(sorted(now) == sorted(was) and all(norm(now[k]) == norm(was[k]) for k in now))
    ok(all(same), 'CONTROL: every v2.0 file matches the RA41 builder\'s, but for the E-money type')
else:
    skip('the RA41 control', 'no %s backup' % SUFFIX)

head('5. MISSING v3.0 DATA IS SAID PLAINLY')
pr = parse('3.0')
pr.accounts[0].self_cert = None
try:
    XB.build_all(sub('3.0'), pr)
    ok(False, 'an account with no Self-Certification is refused')
except ValueError as e:
    ok('Self-Certification is missing' in str(e) and 'row' in str(e), 'an account with no Self-Certification is refused, naming the row', str(e))
pr = parse('3.0')
pr.accounts[0].dd_procedure = None
try:
    XB.build_all(sub('3.0'), pr)
    ok(False, 'no Due Diligence is refused')
except ValueError as e:
    ok('Due Diligence is missing' in str(e), '  and one with no Due Diligence', str(e))
from crs.services import normalize as N                   # noqa: E402
ok(N.normalize_count('200')[0] == 200 and N.normalize_count('201')[1], 'Number of Holders: 200 at most (the schema\'s cap)')
from crs.services import column_guide as CG              # noqa: E402
ok('from 2 to 200' in CG.GUIDE['joint_n']['what'] and any(i == '201' for i, _w in CG.GUIDE['joint_n']['fail'])
   and 'from 2 to 200' in HELP, '  the Column Guide and Help say so')

head('6. DRIVEN')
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
    from crs.forms import CountryConfigurationForm
    from crs.models import CountryConfiguration, ReportingFI, Submission
    User.objects.exists()
    have_db = True
except Exception as e:                                       # noqa: BLE001
    skip('section 6', 'Django or the database would not start: %s' % str(e).split('\n')[0][:80])


class Rollback(Exception):
    """Nothing this suite writes survives it."""


if have_db:
    for raw, want in (('3', '3.0'), ('2.0', '2.0'), (' 3.0 ', '3.0')):
        f = CountryConfigurationForm()
        f.cleaned_data = {'oecd_version': raw}
        ok(f.clean_oecd_version() == want, 'form: Schema Version %r is kept as %s' % (raw, want))
    f = CountryConfigurationForm()
    f.cleaned_data = {'oecd_version': '4.0'}
    try:
        f.clean_oecd_version()
        ok(False, 'form: 4.0 is refused')
    except Exception as e:                                   # noqa: BLE001
        ok('2.0' in str(e) and '3.0' in str(e), 'form: 4.0 is refused, saying what is allowed')
    saved = []
    try:
        with transaction.atomic():
            u = User.objects.create_user('ra42crs', 'ra42crs@example.com', 'pw')
            for c in ('can_access_crs', 'can_edit_crs'):
                u.user_permissions.add(Permission.objects.get(codename=c))
            Cl = Client(SERVER_NAME='localhost')
            Cl.force_login(u)
            cc = CountryConfiguration.objects.create(
                country_code='ZY', country_name='Test land', default_currency='EUR', oecd_version='3.0',
                receiving_country_strategy='combined_domestic')
            fi = ReportingFI.objects.create(name='RA42 Test FI', res_country_code='CY',
                                            address_country_code='CY', address_free='Nicosia')
            s = Submission.objects.create(reporting_fi=fi, country_config=cc, year=2026,
                                          sending_company_in='12345678X', message_ref_id='RA42-T',
                                          transmitting_country='CY', created_by=u)
            s.uploaded_excel.save('ra42_sample.xlsx', ContentFile(open(SAMPLE, 'rb').read()), save=True)
            saved.append(s.uploaded_excel)
            g = Cl.post(reverse('crs:submission_generate_xml', args=[s.pk]))
            files = list(s.xml_files.all())
            saved.extend(x.file for x in files)
            data = files[0].file.open('rb').read() if files else b''
            ok(g.status_code == 302 and len(files) == 1 and schema_version_of(data) == '3.0' and validate(data).is_valid,
               'Generate XML on a 3.0 country writes one valid v3.0 file', (g.status_code, len(files)))
            ok(files and files[0].account_count == len(etree.fromstring(data).findall('.//crs:AccountReport', N3)),
               '  and counts its accounts')
            p = Cl.get(reverse('crs:submission_detail', args=[s.pk]))
            ok('conforms to the OECD CRS Schema v3.0' in p.content.decode('utf-8', 'replace'),
               '  the page says it conforms to Schema v3.0')
            raise Rollback
    except Rollback:
        pass
    finally:
        for f in saved:
            try:
                f.storage.delete(f.name)
            except Exception:                               # noqa: BLE001
                pass

head('7. REGISTERED')
import alv_rounds as RR                                     # noqa: E402
ok(SUFFIX in RR.ROUNDS, '%s is in alv_rounds.ROUNDS' % SUFFIX)
ok("'%s'" % ME in read(J(ROOT, PS1)), 'on the push gate suite list')
ok(os.path.isfile(J(ROOT, PATCHER)), 'the patcher is on disk')

print('')
print('=' * 74)
print('%d passed, %d failed, %d skipped' % (passed, failed, skipped))
print('=' * 74)
sys.exit(1 if failed else 0)
