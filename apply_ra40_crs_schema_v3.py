# -*- coding: utf-8 -*-
"""apply_ra40_crs_schema_v3.py - round RA40, 3 Dec 2026.

RELEASE RA40 - CRS: THE OECD v3.0 SCHEMA BUNDLED BESIDE v2.0.

    - NEW, shipped beside this file: test_ra40_crs_schema_v3.py and the
      official OECD v3.0 bundle in crs/schema/v3/ (five .xsd files).
    - crs/services/xml_validator.py: the file's root namespace picks the
      schema (v3.0 for urn:oecd:ties:crs:v3, otherwise v2.0).
    - seed_country_configs.py: Ireland EUR, Isle of Man GBP (were swapped).

Nothing changes for users yet: every country stays on 2.0.
Stands on RA39. Idempotent. Edits backed up to .bak_ra40. No migration.
    python apply_ra40_crs_schema_v3.py --check
    python apply_ra40_crs_schema_v3.py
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
SUFFIX = '.bak_ra40'
SHIPPED = ('test_ra40_crs_schema_v3.py',
           'crs/schema/v3/CrsXML_v3.0.xsd',
           'crs/schema/v3/CommonTypesFatcaCrs_v2.0.xsd',
           'crs/schema/v3/FatcaTypes_v1.2.xsd',
           'crs/schema/v3/isocrstypes_v1.1.xsd',
           'crs/schema/v3/oecdcrstypes_v5.0.xsd')
RETIRED = ()
# (file, the text it holds now, what it becomes) - exact, line endings
# included.
EDITS = json.loads('[["crs/services/xml_validator.py", "        schema = _get_schema()\\r\\n", "        schema = _get_schema(_version_of_root(doc))\\r\\n"], ["crs/services/xml_validator.py", "# Cached compiled schema; loaded on first use. Safe to share across threads\\r\\n# (lxml.etree.XMLSchema is read-only after construction).\\r\\n_schema_cache = None\\r\\n\\r\\n\\r\\ndef _get_schema():\\r\\n    \\"\\"\\"Load + cache the compiled XSD. Raises FileNotFoundError if the\\r\\n    main schema file isn\'t on disk; caller catches and surfaces.\\"\\"\\"\\r\\n    global _schema_cache\\r\\n    if _schema_cache is None:\\r\\n        if not MAIN_SCHEMA.exists():\\r\\n            raise FileNotFoundError(\\r\\n                f\\"OECD CRS schema not found at {MAIN_SCHEMA}. Extract the \\"\\r\\n                f\\"schema ZIP into crs/schema/ \\u2014 see xml_validator.py docstring \\"\\r\\n                f\\"for the file list.\\"\\r\\n            )\\r\\n        _schema_cache = etree.XMLSchema(etree.parse(str(MAIN_SCHEMA)))\\r\\n    return _schema_cache\\r\\n\\r\\n\\r\\ndef validate(xml_bytes):\\r\\n    \\"\\"\\"Validate XML bytes against the OECD CRS v2.0 schema.\\r\\n", "# Cached compiled schemas, one per version; loaded on first use. Safe to\\r\\n# share across threads (lxml.etree.XMLSchema is read-only after\\r\\n# construction).\\r\\n_schema_cache = {}\\r\\n\\r\\n\\r\\ndef _version_of_root(root):\\r\\n    \\"\\"\\"\'3.0\' for a urn:oecd:ties:crs:v3 root, otherwise \'2.0\'.\\"\\"\\"\\r\\n    tag = root.tag if isinstance(root.tag, str) else \\"\\"\\r\\n    ns = tag[1:].split(\\"}\\", 1)[0] if tag.startswith(\\"{\\") else \\"\\"\\r\\n    return NAMESPACES.get(ns, \\"2.0\\")\\r\\n\\r\\n\\r\\ndef schema_version_of(xml_bytes):\\r\\n    \\"\\"\\"The schema version a CRS file is written for, from its root\\r\\n    namespace; None if the bytes are not well-formed XML.\\"\\"\\"\\r\\n    try:\\r\\n        return _version_of_root(etree.fromstring(xml_bytes))\\r\\n    except etree.XMLSyntaxError:\\r\\n        return None\\r\\n\\r\\n\\r\\ndef _get_schema(version=\\"2.0\\"):\\r\\n    \\"\\"\\"Load + cache the compiled XSD for a version. Raises\\r\\n    FileNotFoundError if its main schema file isn\'t on disk; caller\\r\\n    catches and surfaces.\\"\\"\\"\\r\\n    if version not in _schema_cache:\\r\\n        main = SCHEMAS.get(version, MAIN_SCHEMA)\\r\\n        if not main.exists():\\r\\n            raise FileNotFoundError(\\r\\n                f\\"OECD CRS schema not found at {main}. Extract the \\"\\r\\n                f\\"schema ZIP into {main.parent} \\u2014 see xml_validator.py \\"\\r\\n                f\\"docstring for the file list.\\"\\r\\n            )\\r\\n        _schema_cache[version] = etree.XMLSchema(etree.parse(str(main)))\\r\\n    return _schema_cache[version]\\r\\n\\r\\n\\r\\ndef validate(xml_bytes):\\r\\n    \\"\\"\\"Validate XML bytes against the OECD CRS schema its root namespace\\r\\n    names (v2.0, or v3.0 for urn:oecd:ties:crs:v3).\\r\\n"], ["crs/services/xml_validator.py", "MAIN_SCHEMA = SCHEMA_DIR / \\"CrsXML_v2.0.xsd\\"\\r\\n", "MAIN_SCHEMA = SCHEMA_DIR / \\"CrsXML_v2.0.xsd\\"\\r\\nMAIN_SCHEMA_V3 = SCHEMA_DIR / \\"v3\\" / \\"CrsXML_v3.0.xsd\\"\\r\\n\\r\\n# Root namespace -> schema version -> main schema file.\\r\\nNAMESPACES = {\\r\\n    \\"urn:oecd:ties:crs:v2\\": \\"2.0\\",\\r\\n    \\"urn:oecd:ties:crs:v3\\": \\"3.0\\",\\r\\n}\\r\\nSCHEMAS = {\\r\\n    \\"2.0\\": MAIN_SCHEMA,\\r\\n    \\"3.0\\": MAIN_SCHEMA_V3,\\r\\n}\\r\\n"], ["crs/services/xml_validator.py", "crs.services.xml_validator \\u2014 XSD validation against the OECD CRS v2.0 schema.\\r\\n\\r\\nPublic surface:\\r\\n    validate(xml_bytes) -> XMLValidationResult\\r\\n\\r\\nLoads the bundled schema from crs/schema/ (lazily, once per process) and\\r\\n", "crs.services.xml_validator \\u2014 XSD validation against the OECD CRS schemas.\\r\\n\\r\\nPublic surface:\\r\\n    validate(xml_bytes) -> XMLValidationResult\\r\\n    schema_version_of(xml_bytes) -> \\"2.0\\" | \\"3.0\\" | None\\r\\n\\r\\nRA40, 3 Dec 2026 - two schemas are bundled: v2.0 (crs/schema/) and the\\r\\namended-CRS v3.0 (crs/schema/v3/, the official OECD ZIP, unchanged). The\\r\\nfile says which one it is: the root element\'s namespace picks the schema\\r\\n(urn:oecd:ties:crs:v3 -> v3.0, anything else -> v2.0), so callers do not\\r\\nchange. Two imported files share a name across the versions but not their\\r\\ncontent (CommonTypesFatcaCrs_v2.0.xsd adds OECD606 in v3), which is why\\r\\nv3 sits in its own folder.\\r\\n\\r\\nLoads the bundled schema (lazily, once per process and version) and\\r\\n"], ["crs/management/commands/seed_country_configs.py", "    dict(country_code=\\"IM\\", country_name=\\"Isle of Man\\", default_currency=\\"EUR\\",\\r\\n", "    dict(country_code=\\"IM\\", country_name=\\"Isle of Man\\", default_currency=\\"GBP\\",  # RA40: was EUR\\r\\n"], ["crs/management/commands/seed_country_configs.py", "    dict(country_code=\\"IE\\", country_name=\\"Ireland\\", default_currency=\\"GBP\\",\\r\\n", "    dict(country_code=\\"IE\\", country_name=\\"Ireland\\", default_currency=\\"EUR\\",  # RA40: was GBP\\r\\n"], ["alv_rounds.py", "    \'.bak_ra39\',\\n", "    \'.bak_ra39\',\\n    # RA40, 3 Dec 2026 - CRS: the OECD v3.0 schema bundled beside v2.0.\\n    \'.bak_ra40\',\\n"], ["Push-PendingChanges.ps1", "    \'test_ra39_lease_upload_reminder.py\'\\n", "    \'test_ra39_lease_upload_reminder.py\',\\n    # RA40, 3 Dec 2026 - CRS: the OECD v3.0 schema bundled beside v2.0.\\n    \'test_ra40_crs_schema_v3.py\'\\n"]]')


def refuse(msg):
    raise SystemExit('RA40 REFUSED: %s' % msg)


def load(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        raw = f.read()
    return raw.decode('utf-8-sig'), raw[:3] == b'\xef\xbb\xbf'


def main():
    check = '--check' in sys.argv[1:]
    ps1, _ = load('Push-PendingChanges.ps1')
    if "'test_ra40_crs_schema_v3.py'" in ps1:
        print('RA40 already applied.')
        return 0
    if "'test_ra39_lease_upload_reminder.py'" not in ps1:
        refuse('RA39 (apply_ra39_lease_upload_reminder.py) is not applied - '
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
            print('RA40 --check: %s would change' % rel)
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
            print('RA40 --check: %s would be moved to %s' % (rel, SUFFIX))
            continue
        if os.path.exists(p + SUFFIX):
            os.remove(p)
        else:
            os.rename(p, p + SUFFIX)
        print('  retired %s (kept as %s)' % (rel, SUFFIX))
    if not check:
        print('RA40 applied - CRS: the OECD v3.0 schema bundled beside v2.0. No migration.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
