# -*- coding: utf-8 -*-
"""apply_ra43_crs_workbook_style.py - round RA43, 4 Dec 2026.

RELEASE RA43 - CRS: DEMETRI'S RESTYLED BLANK WORKBOOK; THE SAMPLE REBUILT ON IT.

    - crs/static/crs/templates/crs_template.xlsx: Demetri's restyled Blank
      Workbook (cosmetic only - centring, lines). Shipped whole; checked
      by its sha1 below. The RA42 one is kept as crs_template.xlsx.bak_ra43.
    - crs/static/crs/templates/crs_sample.xlsx: his workbook with the same
      20 sample accounts poured in (values only); column A widened for the
      scenario names. The RA42 one is kept as crs_sample.xlsx.bak_ra43.
    - NEW, shipped beside this file: test_ra43_crs_workbook_style.py.

Stands on RA42. Idempotent. Edits backed up to .bak_ra43. No migration.
    python apply_ra43_crs_workbook_style.py --check
    python apply_ra43_crs_workbook_style.py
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
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SUFFIX = '.bak_ra43'
SHIPPED = ('test_ra43_crs_workbook_style.py',
           'crs/static/crs/templates/crs_sample.xlsx',
           'crs/static/crs/templates/crs_template.xlsx.bak_ra43',
           'crs/static/crs/templates/crs_sample.xlsx.bak_ra43')
# The blank workbook is a binary file: it is shipped whole, and this is the
# sha1 (first 16) of Demetri's restyled one.
TEMPLATE = 'crs/static/crs/templates/crs_template.xlsx'
TEMPLATE_SHA = '3457b5bd3eef16b3'
RETIRED = ()
# (file, the text it holds now, what it becomes) - exact, line endings
# included.
EDITS = json.loads('[["alv_rounds.py", "    \'.bak_ra42\',\\n", "    \'.bak_ra42\',\\n    # RA43, 4 Dec 2026 - CRS: Demetri\'s restyled Blank Workbook; the Sample rebuilt on it.\\n    \'.bak_ra43\',\\n"], ["Push-PendingChanges.ps1", "    \'test_ra42_crs_xml_v3.py\'\\n", "    \'test_ra42_crs_xml_v3.py\',\\n    # RA43, 4 Dec 2026 - CRS: Demetri\'s restyled Blank Workbook; the Sample rebuilt on it.\\n    \'test_ra43_crs_workbook_style.py\'\\n"]]')


def refuse(msg):
    raise SystemExit('RA43 REFUSED: %s' % msg)


def load(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        raw = f.read()
    return raw.decode('utf-8-sig'), raw[:3] == b'\xef\xbb\xbf'


def main():
    check = '--check' in sys.argv[1:]
    ps1, _ = load('Push-PendingChanges.ps1')
    if "'test_ra43_crs_workbook_style.py'" in ps1:
        print('RA43 already applied.')
        return 0
    if "'test_ra42_crs_xml_v3.py'" not in ps1:
        refuse('RA42 (apply_ra42_crs_xml_v3.py) is not applied - '
               'this round registers after it.')
    for rel in SHIPPED:
        if not os.path.isfile(os.path.join(ROOT, *rel.split('/'))):
            refuse('%s is not in place - it ships with this patcher; copy it '
                   'in first.' % rel)
    with open(os.path.join(ROOT, *TEMPLATE.split('/')), 'rb') as fh:
        if hashlib.sha1(fh.read()).hexdigest()[:16] != TEMPLATE_SHA:
            refuse('%s is not the restyled Blank Workbook - it ships with this '
                   'patcher; copy it in first.' % TEMPLATE)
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
            print('RA43 --check: %s would change' % rel)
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
            print('RA43 --check: %s would be moved to %s' % (rel, SUFFIX))
            continue
        if os.path.exists(p + SUFFIX):
            os.remove(p)
        else:
            os.rename(p, p + SUFFIX)
        print('  retired %s (kept as %s)' % (rel, SUFFIX))
    if not check:
        print('RA43 applied - CRS: the restyled Blank Workbook, and the Sample rebuilt on it. No migration.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
