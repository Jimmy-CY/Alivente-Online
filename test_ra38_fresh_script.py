# -*- coding: utf-8 -*-
"""test_ra38_fresh_script.py - round RA38, 30 Nov 2026.

RELEASE RA38 - THE PHONE APP FETCHES THE NEW CALM SCRIPT.
Demetri, 30 Nov: "When I press Listen, I don't hear anything ... if I
select Andy and then go to a meditation, it shows Corinne ... if I select
Nathaniel and press Begin, the voice is Corinne's." RA36 and RA37 changed
wellness.js without moving the version (?v= in base.html, SW_VERSION in
views.py), so the installed app kept serving the old script from its
cache - one with no Listen, no saving the choice, and no session voice.

The version moves to wl27-1, and the style and script are now pinned to
it: change either file and this test fails until the version moves AND
the pin below is updated.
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
import re
import sys

ROOT = os.getcwd()
sys.path.insert(0, ROOT)

SUFFIX = '.bak_ra38'
ME = 'test_ra38_fresh_script.py'
PATCHER = 'apply_ra38_fresh_script.py'
PS1 = 'Push-PendingChanges.ps1'
J = os.path.join
APP = J(ROOT, 'wellness')

# THE PIN - when wellness.js or wellness.css changes, move the version
# (base.html ?v= and SW_VERSION, together) and re-pin here:
# 'version': (first 12 of sha1 of wellness.js, of wellness.css),
# both read as text with Windows line endings made plain.
PINS = {
    'wl27-1': ('335966007f01', 'ffa4232906bd'),   # RA38, 30 Nov 2026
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


def sha(p):
    return hashlib.sha1(read(p).encode('utf-8')).hexdigest()[:12]


head('1. ONE VERSION, EVERYWHERE')
base = read(J(APP, 'templates', 'wellness', 'base.html'))
views = read(J(APP, 'views.py'))
vv = re.findall(r'\?v=([\w-]+)', base)
sw = re.findall(r"^SW_VERSION = '([\w-]+)'", views, re.M)
ok(len(vv) == 2 and len(set(vv)) == 1, 'base.html asks for one version of style and script', vv)
ok(len(sw) == 1 and vv and sw[0] == vv[0], 'the app worker keeps the same version', (sw, vv))
ver = sw[0] if sw else ''
ok(ver != 'wl26-1', 'THE VERSION MOVED from wl26-1 (RA36/RA37 never moved it)', ver)

head('2. THE FILES MATCH THE VERSION')
js = sha(J(APP, 'assets', 'wellness.js'))
css = sha(J(APP, 'assets', 'wellness.css'))
pin = PINS.get(ver)
ok(pin is not None, 'version %s is pinned in this test' % ver,
   'move the version, then add it to PINS with the new hashes')
if pin:
    ok(pin[0] == js, 'wellness.js is the one this version ships',
       'it changed (%s, pinned %s): move the version and re-pin' % (js, pin[0]))
    ok(pin[1] == css, 'wellness.css is the one this version ships',
       'it changed (%s, pinned %s): move the version and re-pin' % (css, pin[1]))
ok("'/wellness/app/wellness.js?v=%(v)s'" in views,
   'the worker caches the script under its version, so a new version is fetched fresh')

head('3. THE VOICE CONTROLS ARE IN THE SCRIPT THE PHONE GETS')
jst = read(J(APP, 'assets', 'wellness.js'))
for needle, what in (('[data-voice-sample]', 'Listen plays a sample'),
                     ('[data-voice-choose]', 'ticking a voice saves it as the default'),
                     ('[data-session-voice]', 'the start screen\'s voice is used for the session'),
                     ('[data-make-default]', 'Make this my default')):
    ok(needle in jst, what)

head('4. HELP')
guide = read(J(APP, 'guide.py'))
ok('If Listen is silent' in guide, 'the guide says what to check when Listen is silent')

head('5. REGISTERED')
import alv_rounds as RR                                     # noqa: E402
ok(SUFFIX in RR.ROUNDS, '%s is in alv_rounds.ROUNDS' % SUFFIX)
ok("'%s'" % ME in read(J(ROOT, PS1)), 'on the push gate suite list')
ok(os.path.isfile(J(ROOT, PATCHER)), 'the patcher is on disk')

print('')
print('=' * 74)
print('%d passed, %d failed, %d skipped' % (passed, failed, skipped))
print('=' * 74)
sys.exit(1 if failed else 0)
