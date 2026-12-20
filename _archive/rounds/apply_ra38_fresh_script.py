# -*- coding: utf-8 -*-
"""apply_ra38_fresh_script.py - round RA38, 30 Nov 2026.

RELEASE RA38 - THE PHONE APP FETCHES THE NEW CALM SCRIPT.

    - NEW, shipped beside this file: test_ra38_fresh_script.py.
    - wellness/base.html and wellness/views.py: the style and script
      version moves wl26-1 -> wl27-1. RA36 and RA37 changed the script
      without moving it, so Cloudflare and the phone app kept serving the
      old one (Listen silent, the chosen voice not kept or used).
    - wellness/guide.py: what to check if Listen is silent.

Stands on RA37. Idempotent. Edits backed up to .bak_ra38. No migration.
    python apply_ra38_fresh_script.py --check
    python apply_ra38_fresh_script.py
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
SUFFIX = '.bak_ra38'
SHIPPED = ('test_ra38_fresh_script.py',)
RETIRED = ()
# (file, the text it holds now, what it becomes) - exact, line endings
# included.
EDITS = json.loads('[["wellness/templates/wellness/base.html", "<script src=\\"{% url \'wellness:asset\' \'wellness.js\' %}?v=wl26-1\\" defer></script>\\n", "<script src=\\"{% url \'wellness:asset\' \'wellness.js\' %}?v=wl27-1\\" defer></script>\\n"], ["wellness/templates/wellness/base.html", "<link rel=\\"stylesheet\\" href=\\"{% url \'wellness:asset\' \'wellness.css\' %}?v=wl26-1\\">\\n", "<link rel=\\"stylesheet\\" href=\\"{% url \'wellness:asset\' \'wellness.css\' %}?v=wl27-1\\">\\n"], ["wellness/views.py", "SW_VERSION = \'wl26-1\'\\n", "# RA38, 30 Nov 2026 - RA36 and RA37 changed the script without moving\\n# this, so Cloudflare (in front of the site) and the phone app kept\\n# serving the old one - no Listen, no voice choice - even after a hard\\n# reload. A new version is a new address, which nothing has cached.\\n# test_ra38_fresh_script.py now pins the files to the version.\\nSW_VERSION = \'wl27-1\'\\n"], ["wellness/guide.py", "          \'phone\\\\\'s own voice reads that line instead. Under More practices \'\\n", "          \'phone\\\\\'s own voice reads that line instead. If Listen is silent, \'\\n          \'check your phone is not on silent and the volume is up. Under More practices \'\\n"], ["alv_rounds.py", "    \'.bak_ra37\',\\n", "    \'.bak_ra37\',\\n    # RA38, 30 Nov 2026 - the phone app fetches the new Calm script.\\n    \'.bak_ra38\',\\n"], ["Push-PendingChanges.ps1", "    \'test_ra37_calm_voices.py\'\\n", "    \'test_ra37_calm_voices.py\',\\n    # RA38, 30 Nov 2026 - the phone app fetches the new Calm script.\\n    \'test_ra38_fresh_script.py\'\\n"]]')


def refuse(msg):
    raise SystemExit('RA38 REFUSED: %s' % msg)


def load(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        raw = f.read()
    return raw.decode('utf-8-sig'), raw[:3] == b'\xef\xbb\xbf'


def main():
    check = '--check' in sys.argv[1:]
    ps1, _ = load('Push-PendingChanges.ps1')
    if "'test_ra38_fresh_script.py'" in ps1:
        print('RA38 already applied.')
        return 0
    if "'test_ra37_calm_voices.py'" not in ps1:
        refuse('RA37 (apply_ra37_calm_voices.py) is not applied - '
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
            print('RA38 --check: %s would change' % rel)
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
            print('RA38 --check: %s would be moved to %s' % (rel, SUFFIX))
            continue
        if os.path.exists(p + SUFFIX):
            os.remove(p)
        else:
            os.rename(p, p + SUFFIX)
        print('  retired %s (kept as %s)' % (rel, SUFFIX))
    if not check:
        print('RA38 applied - the phone app fetches the new Calm script (wl27-1). No migration.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
