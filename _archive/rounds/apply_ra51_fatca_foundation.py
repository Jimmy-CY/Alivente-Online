# -*- coding: utf-8 -*-
"""apply_ra51_fatca_foundation.py - round RA51, 8 Dec 2026.

RELEASE RA51 - FATCA REPORTING: THE FOUNDATION.

    - mysite/settings.py: "fatca" installed. mysite/urls.py: /fatca/.
    - pages/middleware.py: /fatca needs can_access_crs, as /crs/.
    - pages/templates/personal.html: the FATCA Reporting tile beside CRS
      under Compliance.
    - NEW, shipped beside this file (copy them in first):
        fatca/ (the app: models, forms, views, urls, templates, the
               migration 0001 and the fatca_seed_countries command)
        pages/help_content/fatca.html
        test_ra51_fatca_foundation.py

Stands on RA50. Idempotent. Edits backed up to .bak_ra51.
MIGRATION: run  python manage.py migrate  (fatca 0001) before pushing,
then the seed:  python manage.py fatca_seed_countries  (dry run) and
                python manage.py fatca_seed_countries --apply
    python apply_ra51_fatca_foundation.py --check
    python apply_ra51_fatca_foundation.py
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
SUFFIX = '.bak_ra51'
SHIPPED = (
    'test_ra51_fatca_foundation.py',
    'pages/help_content/fatca.html',
    'fatca/__init__.py',
    'fatca/apps.py',
    'fatca/models.py',
    'fatca/forms.py',
    'fatca/views.py',
    'fatca/urls.py',
    'fatca/migrations/__init__.py',
    'fatca/migrations/0001_initial.py',
    'fatca/management/__init__.py',
    'fatca/management/commands/__init__.py',
    'fatca/management/commands/fatca_seed_countries.py',
    'fatca/templates/fatca/index.html',
    'fatca/templates/fatca/country_list.html',
    'fatca/templates/fatca/country_form.html',
)
RETIRED = ()
# (file, the text it holds now, what it becomes) - exact, line endings
# included.
EDITS = json.loads('[["Push-PendingChanges.ps1", "    \'test_ra50_make_room.py\'\\n", "    \'test_ra50_make_room.py\',\\n    # RA51, 8 Dec 2026 - FATCA Reporting: the foundation.\\n    \'test_ra51_fatca_foundation.py\'\\n"], ["alv_rounds.py", "    \'.bak_ra50\',\\n", "    \'.bak_ra50\',\\n    # RA51, 8 Dec 2026 - FATCA Reporting, the foundation: the fatca app, its Country Configurations (Cyprus seed), the Compliance tile, Help.\\n    \'.bak_ra51\',\\n"], ["mysite/settings.py", "    \\"crs\\",\\r\\n", "    \\"crs\\",\\r\\n    \\"fatca\\",          # RA51 - FATCA Reporting, the sister of crs\\r\\n"], ["mysite/urls.py", "    path(\\"crs/\\", include(\\"crs.urls\\")),\\r\\n", "    path(\\"crs/\\", include(\\"crs.urls\\")),\\r\\n    path(\\"fatca/\\", include(\\"fatca.urls\\")),   # RA51 - FATCA Reporting\\r\\n"], ["pages/middleware.py", "            (\'crs/\', \'auth.can_access_crs\'),\\n", "            (\'crs/\', \'auth.can_access_crs\'),\\n            # RA51, 8 Dec 2026 - FATCA Reporting, CRS\'s sister: the same\\n            # permission. No trailing slash, for Wellness\'s reason.\\n            (\'fatca\', \'auth.can_access_crs\'),\\n"], ["pages/templates/personal.html", "        <h6>CRS Reporting</h6>\\r\\n      </a>\\r\\n", "        <h6>CRS Reporting</h6>\\r\\n      </a>\\r\\n\\r\\n      <!-- FATCA Reporting - RA51, 8 Dec 2026: the sister of CRS, same\\r\\n           permission (the same compliance work), US accounts. -->\\r\\n      <a href=\\"{% url \'fatca:index\' %}\\" class=\\"admin-btn btn-personal\\">\\r\\n        <i class=\\"fas fa-flag-usa\\"></i>\\r\\n        <h6>FATCA Reporting</h6>\\r\\n      </a>\\r\\n"], ["test_wellness_one.py", "ok(per.count(\'class=\\"admin-btn btn-personal\\"\') == 5,\\n   \'  four tiles on the Personal tab, CRS on Compliance\', per.count(\\n", "# RA51, 8 Dec 2026 - and FATCA beside CRS on Compliance: six in all.\\nok(per.count(\'class=\\"admin-btn btn-personal\\"\') == 6,\\n   \'  four tiles on the Personal tab, CRS and FATCA on Compliance\', per.count(\\n"]]')


def refuse(msg):
    raise SystemExit('RA51 REFUSED: %s' % msg)


def load(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        raw = f.read()
    return raw.decode('utf-8-sig'), raw[:3] == b'\xef\xbb\xbf'


def main():
    check = '--check' in sys.argv[1:]
    ps1, _ = load('Push-PendingChanges.ps1')
    if "'test_ra51_fatca_foundation.py'" in ps1:
        print('RA51 already applied.')
        return 0
    if "'test_ra50_make_room.py'" not in ps1:
        refuse('RA50 (apply_ra50_make_room.py) is not applied - '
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
            print('RA51 --check: %s would change' % rel)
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
            print('RA51 --check: %s would be moved to %s' % (rel, SUFFIX))
            continue
        if os.path.exists(p + SUFFIX):
            os.remove(p)
        else:
            os.rename(p, p + SUFFIX)
        print('  retired %s (kept as %s)' % (rel, SUFFIX))
    if not check:
        print('RA51 applied - FATCA Reporting: the foundation.')
        print('NOW: python manage.py migrate  (fatca 0001), then python manage.py fatca_seed_countries --apply')
    return 0


if __name__ == '__main__':
    sys.exit(main())
