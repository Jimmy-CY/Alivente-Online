# -*- coding: utf-8 -*-
"""apply_ra45_crs_country_view.py - round RA45, 5 Dec 2026.

RELEASE RA45 - CRS: THE COUNTRY VIEW POP-UP SHOWS THE NEW SETTINGS.

    - Country Configurations, eye icon: a new "Authority Rules" section -
      Amount Decimals, One Upload Per Year, Deadline, Authority Notes - and
      Default Currency under Basic.
    - The old "Notes" row is gone: it read country.notes, a field that does
      not exist, so it always said "(none)".
    - crs/models.py: CountryConfiguration.deadline_label (a property - no
      migration).
    - Help: the detail view lists the Authority Rules.
    - NEW, shipped beside this file: test_ra45_crs_country_view.py.

Stands on RA44. Idempotent. Edits backed up to .bak_ra45. No migration.
    python apply_ra45_crs_country_view.py --check
    python apply_ra45_crs_country_view.py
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
SUFFIX = '.bak_ra45'
SHIPPED = ('test_ra45_crs_country_view.py',)
RETIRED = ()
# (file, the text it holds now, what it becomes) - exact, line endings
# included.
EDITS = json.loads('[["Push-PendingChanges.ps1", "    \'test_ra44_crs_switch_v3.py\'\\n", "    \'test_ra44_crs_switch_v3.py\',\\n    # RA45, 5 Dec 2026 - CRS: the country view pop-up shows the Authority Rules.\\n    \'test_ra45_crs_country_view.py\'\\n"], ["alv_rounds.py", "    \'.bak_ra44\',\\n", "    \'.bak_ra44\',\\n    # RA45, 5 Dec 2026 - CRS: the country view pop-up shows the Authority Rules.\\n    \'.bak_ra45\',\\n"], ["crs/models.py", "                  \\"portal, references). Shown on the submission page.\\",\\r\\n    )\\r\\n\\r\\n    # ----- Audit timestamps ------------------------------------------------\\r\\n    created_at = models.DateTimeField(auto_now_add=True)\\r\\n    updated_at = models.DateTimeField(auto_now=True)\\r\\n", "                  \\"portal, references). Shown on the submission page.\\",\\r\\n    )\\r\\n\\r\\n    # ----- Audit timestamps ------------------------------------------------\\r\\n    created_at = models.DateTimeField(auto_now_add=True)\\r\\n    updated_at = models.DateTimeField(auto_now=True)\\r\\n\\r\\n    @property\\r\\n    def deadline_label(self):\\r\\n        \\"\\"\\"RA45 - \\"31 May (following year)\\", or \\"\\" when not set.\\"\\"\\"\\r\\n        import calendar\\r\\n        if not (self.deadline_month and self.deadline_day):\\r\\n            return \\"\\"\\r\\n        return f\\"{self.deadline_day} {calendar.month_name[self.deadline_month]} (following year)\\"\\r\\n"], ["crs/templates/crs/country_list.html", "    document.getElementById(\'vc_notes\').textContent        = c.notes || \'(none)\';\\r\\n", "    document.getElementById(\'vc_currency\').textContent     = c.currency || \'(none)\';\\r\\n    document.getElementById(\'vc_decimals\').textContent     = c.decimals;\\r\\n    document.getElementById(\'vc_one_upload\').textContent   = c.one_upload;\\r\\n    document.getElementById(\'vc_deadline\').textContent     = c.deadline || \'Not set\';\\r\\n    document.getElementById(\'vc_auth_notes\').textContent   = c.auth_notes || \'(none)\';\\r\\n"], ["crs/templates/crs/country_list.html", "      notes:          \\"{{ country.notes|default:\'\'|escapejs }}\\",\\r\\n", "      currency:       \\"{{ country.default_currency|default:\'\'|escapejs }}\\",\\r\\n      decimals:       \\"{{ country.get_amount_decimals_display|escapejs }}\\",\\r\\n      one_upload:     \\"{{ country.one_upload_per_year|yesno:\'Yes,No\' }}\\",\\r\\n      deadline:       \\"{{ country.deadline_label|escapejs }}\\",\\r\\n      auth_notes:     \\"{{ country.authority_notes|default:\'\'|escapejs }}\\",\\r\\n"], ["crs/templates/crs/country_list.html", "        <div class=\\"view-row\\"><label>Notes:</label> <span id=\\"vc_notes\\"></span></div>\\r\\n        <div class=\\"view-row\\"><label>Last Updated:</label> <span id=\\"vc_updated\\"></span></div>\\r\\n", "        <div class=\\"view-row\\"><label>Default Currency:</label> <span id=\\"vc_currency\\"></span></div>\\r\\n        <div class=\\"view-row\\"><label>Last Updated:</label> <span id=\\"vc_updated\\"></span></div>\\r\\n\\r\\n        {# RA45 - the authority\'s own rules (RA44 fields) #}\\r\\n        <div class=\\"view-section-h\\">Authority Rules</div>\\r\\n        <div class=\\"view-row\\"><label>Amount Decimals:</label> <span id=\\"vc_decimals\\"></span></div>\\r\\n        <div class=\\"view-row\\"><label>One Upload Per Year:</label> <span id=\\"vc_one_upload\\"></span></div>\\r\\n        <div class=\\"view-row\\"><label>Deadline:</label> <span id=\\"vc_deadline\\"></span></div>\\r\\n        <div class=\\"view-row\\"><label>Authority Notes:</label> <span id=\\"vc_auth_notes\\"></span></div>\\r\\n"], ["pages/help_content/crs.html", "    <p style=\\"font-size:13px; color:#6c757d;\\">From the CRS landing page, open <strong>Country Configurations</strong>. The table lists every configured jurisdiction; the eye icon opens a read-only detail view of all its settings, and add / edit / delete actions require write access.</p>\\r\\n", "    <p style=\\"font-size:13px; color:#6c757d;\\">From the CRS landing page, open <strong>Country Configurations</strong>. The table lists every configured jurisdiction; the eye icon opens a read-only detail view of all its settings &mdash; basics (including the default currency), the <strong>Authority Rules</strong> (amount decimals, one upload per year, deadline, authority notes), the reference-ID templates and validation &mdash; and add / edit / delete actions require write access.</p>\\r\\n"]]')


def refuse(msg):
    raise SystemExit('RA45 REFUSED: %s' % msg)


def load(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        raw = f.read()
    return raw.decode('utf-8-sig'), raw[:3] == b'\xef\xbb\xbf'


def main():
    check = '--check' in sys.argv[1:]
    ps1, _ = load('Push-PendingChanges.ps1')
    if "'test_ra45_crs_country_view.py'" in ps1:
        print('RA45 already applied.')
        return 0
    if "'test_ra44_crs_switch_v3.py'" not in ps1:
        refuse('RA44 (apply_ra44_crs_switch_v3.py) is not applied - '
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
            print('RA45 --check: %s would change' % rel)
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
            print('RA45 --check: %s would be moved to %s' % (rel, SUFFIX))
            continue
        if os.path.exists(p + SUFFIX):
            os.remove(p)
        else:
            os.rename(p, p + SUFFIX)
        print('  retired %s (kept as %s)' % (rel, SUFFIX))
    if not check:
        print('RA45 applied - CRS: the country view pop-up shows the Authority Rules. No migration.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
