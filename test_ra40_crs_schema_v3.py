# -*- coding: utf-8 -*-
"""test_ra40_crs_schema_v3.py - round RA40, 3 Dec 2026.

RELEASE RA40 - CRS: THE OECD v3.0 SCHEMA BUNDLED BESIDE v2.0.
The first of four releases moving the CRS module to the amended CRS (XML
Schema v3.0; plan: crs_module_reference_and_upgrade_plan_v2.1.docx,
section 10). Nothing changes for users: every country stays on 2.0 and the
builder still writes v2.0.

    - crs/schema/v3/: the official OECD ZIP (xml-schema-crs.zip), unchanged.
    - xml_validator: the file's root namespace picks the schema
      (urn:oecd:ties:crs:v3 -> v3.0, otherwise v2.0); schema_version_of().
    - seed_country_configs: Ireland EUR and Isle of Man GBP (were swapped).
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
import os
import sys

ROOT = os.getcwd()
sys.path.insert(0, ROOT)

SUFFIX = '.bak_ra40'
ME = 'test_ra40_crs_schema_v3.py'
PATCHER = 'apply_ra40_crs_schema_v3.py'
PS1 = 'Push-PendingChanges.ps1'
J = os.path.join

# sha1 (first 16) of each schema file, Windows line endings made plain.
# v2.0 must never change; v3 is the official OECD bundle as received.
PINS = {
    'crs/schema/CommonTypesFatcaCrs_v2.0.xsd': 'a045640b653aae56',
    'crs/schema/CrsXML_v2.0.xsd': '47b8ca66d4f842c2',
    'crs/schema/FatcaTypes_v1.2.xsd': 'd095b727cdb685ae',
    'crs/schema/isocrstypes_v1.1.xsd': 'eb00e5988a202272',
    'crs/schema/oecdcrstypes_v5.0.xsd': '12ca421ab436bef2',
    'crs/schema/v3/CommonTypesFatcaCrs_v2.0.xsd': 'f29e94b4b083beee',
    'crs/schema/v3/CrsXML_v3.0.xsd': '1f71e9d90a02bcdf',
    'crs/schema/v3/FatcaTypes_v1.2.xsd': 'dddd7a8a43502bf4',
    'crs/schema/v3/isocrstypes_v1.1.xsd': 'eb00e5988a202272',
    'crs/schema/v3/oecdcrstypes_v5.0.xsd': 'ed040cdd4634a314',
}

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


def sha(rel):
    with open(J(ROOT, rel), 'rb') as fh:
        return hashlib.sha1(fh.read().replace(b'\r\n', b'\n')).hexdigest()[:16]


def doc(ns, v3_fields=True, cp_type=True):
    """A one-account CRS file (an organisation with one controlling person)
    in the namespace given."""
    ah_extra = '<crs:SelfCert>CRS901</crs:SelfCert>' if v3_fields else ''
    cp_extra = '<crs:SelfCert>CRS1001</crs:SelfCert>' if v3_fields else ''
    ar_extra = ('<crs:DDProcedure>CRS1202</crs:DDProcedure>'
                '<crs:AccountType>CRS1101</crs:AccountType>') if v3_fields else ''
    cpt = '<crs:CtrlgPersonType>CRS801</crs:CtrlgPersonType>' if cp_type else ''
    ver = '3.0' if ns.endswith('v3') else '2.0'
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            '<crs:CRS_OECD xmlns:crs="%s" xmlns:cfc="urn:oecd:ties:commontypesfatcacrs:v2" '
            'xmlns:stf="urn:oecd:ties:crsstf:v5" version="%s">'
            '<crs:MessageSpec><crs:SendingCompanyIN>12345678X</crs:SendingCompanyIN>'
            '<crs:TransmittingCountry>CY</crs:TransmittingCountry><crs:ReceivingCountry>CY</crs:ReceivingCountry>'
            '<crs:MessageType>CRS</crs:MessageType><crs:MessageRefId>12345678X.2026_A</crs:MessageRefId>'
            '<crs:MessageTypeIndic>CRS701</crs:MessageTypeIndic><crs:ReportingPeriod>2026-12-31</crs:ReportingPeriod>'
            '<crs:Timestamp>2027-02-01T10:00:00</crs:Timestamp></crs:MessageSpec>'
            '<crs:CrsBody><crs:ReportingFI><crs:ResCountryCode>CY</crs:ResCountryCode><crs:IN>12345678X</crs:IN>'
            '<crs:Name>Test FI</crs:Name><crs:Address><cfc:CountryCode>CY</cfc:CountryCode>'
            '<cfc:AddressFree>Nicosia</cfc:AddressFree></crs:Address><crs:DocSpec>'
            '<stf:DocTypeIndic>OECD1</stf:DocTypeIndic><stf:DocRefId>FI1</stf:DocRefId></crs:DocSpec></crs:ReportingFI>'
            '<crs:ReportingGroup><crs:AccountReport><crs:DocSpec><stf:DocTypeIndic>OECD1</stf:DocTypeIndic>'
            '<stf:DocRefId>AR1</stf:DocRefId></crs:DocSpec>'
            '<crs:AccountNumber>CY001</crs:AccountNumber>'
            '<crs:AccountHolder>%s<crs:Organisation><crs:ResCountryCode>FR</crs:ResCountryCode>'
            '<crs:Name>Holding SA</crs:Name><crs:Address><cfc:CountryCode>FR</cfc:CountryCode>'
            '<cfc:AddressFree>Paris</cfc:AddressFree></crs:Address></crs:Organisation>'
            '<crs:AcctHolderType>CRS101</crs:AcctHolderType></crs:AccountHolder>'
            '<crs:ControllingPerson><crs:Individual><crs:ResCountryCode>FR</crs:ResCountryCode>'
            '<crs:Name><crs:FirstName>Anne</crs:FirstName><crs:LastName>Martin</crs:LastName></crs:Name>'
            '<crs:Address><cfc:CountryCode>FR</cfc:CountryCode><cfc:AddressFree>Paris</cfc:AddressFree></crs:Address>'
            '</crs:Individual>%s%s</crs:ControllingPerson>'
            '<crs:AccountBalance currCode="EUR">1000.00</crs:AccountBalance>%s'
            '</crs:AccountReport></crs:ReportingGroup></crs:CrsBody></crs:CRS_OECD>'
            % (ns, ver, ah_extra, cpt, cp_extra, ar_extra)).encode('utf-8')


V2 = 'urn:oecd:ties:crs:v2'
V3 = 'urn:oecd:ties:crs:v3'

head('1. THE SCHEMA FILES')
for rel, pin in PINS.items():
    if os.path.isfile(J(ROOT, rel)):
        ok(sha(rel) == pin, '%s is the file pinned' % rel, sha(rel))
    else:
        ok(False, '%s is on disk' % rel)
ok(PINS['crs/schema/isocrstypes_v1.1.xsd'] == PINS['crs/schema/v3/isocrstypes_v1.1.xsd'],
   '  isocrstypes_v1.1.xsd is the same in both versions')
ok(PINS['crs/schema/CommonTypesFatcaCrs_v2.0.xsd'] != PINS['crs/schema/v3/CommonTypesFatcaCrs_v2.0.xsd'],
   '  but CommonTypesFatcaCrs_v2.0.xsd is not (v3 adds OECD606) - hence the separate folder')
ok('OECD606' in read(J(ROOT, 'crs/schema/v3/CommonTypesFatcaCrs_v2.0.xsd'))
   and 'OECD606' not in read(J(ROOT, 'crs/schema/CommonTypesFatcaCrs_v2.0.xsd')),
   '  OECD606 (Specified Electronic Money Product) only in v3')

head('2. THE VALIDATOR PICKS THE SCHEMA FROM THE FILE')
from crs.services import xml_validator as XV                  # noqa: E402
ok(XV.schema_version_of(doc(V2, v3_fields=False)) == '2.0', 'a v2 file is read as 2.0')
ok(XV.schema_version_of(doc(V3)) == '3.0', 'a v3 file is read as 3.0')
ok(XV.schema_version_of(b'<not xml') is None, 'not XML: no version')
r = XV.validate(doc(V2, v3_fields=False))
ok(r.is_valid, 'a good v2.0 file passes (as before)', [e.message for e in r.errors][:2])
r = XV.validate(doc(V3))
ok(r.is_valid, 'a good v3.0 file passes against the v3.0 schema', [e.message for e in r.errors][:2])
r = XV.validate(doc(V3, v3_fields=False))
ok(not r.is_valid and any('DDProcedure' in e.message or 'SelfCert' in e.message for e in r.errors),
   'a v3 file missing the new fields fails - so it really is checked against v3.0',
   [e.message for e in r.errors][:2])
r = XV.validate(doc(V3, cp_type=False))
ok(not r.is_valid, 'v3.0: a controlling person with no CtrlgPersonType fails (now compulsory)')
r = XV.validate(doc(V2, v3_fields=False, cp_type=False))
ok(r.is_valid, '  v2.0: the same is still allowed', [e.message for e in r.errors][:2])
r = XV.validate(b'<crs:CRS_OECD')
ok(not r.is_valid and r.errors and r.errors[0].domain_name == 'XML', 'malformed XML still reported as XML')
ok(set(XV._schema_cache) == {'2.0', '3.0'}, 'each schema is compiled once and kept', sorted(XV._schema_cache))

head('3. NOTHING ELSE MOVES YET')
xb = read(J(ROOT, 'crs/services/xml_builder.py'))
ok('SCHEMA_LOCATION = "urn:oecd:ties:crs:v2 CrsXML_v2.0.xsd"' in xb, 'the builder still writes v2.0 (RA42 adds v3.0)')
seed = read(J(ROOT, 'crs/management/commands/seed_country_configs.py'))
ok('country_code="IE", country_name="Ireland", default_currency="EUR"' in seed, 'seed: Ireland EUR')
ok('country_code="IM", country_name="Isle of Man", default_currency="GBP"' in seed, 'seed: Isle of Man GBP')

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
