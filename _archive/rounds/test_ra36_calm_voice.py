# -*- coding: utf-8 -*-
# RA37, 29 Nov 2026 - each voice now has its own folder and a --name; this
# suite records into a voice called "tester" (test_ra37 covers the choice).
"""test_ra36_calm_voice.py - round RA36, 29 Nov 2026.

RELEASE RA36 - WELLNESS CALM: THE RECORDED VOICE FOR GUIDED.
Demetri, 29 Nov: "the users have complained about the AI/Computer voice"
... "I would go with your suggested next steps and your recommendation for
ElevenLabs. However, I don't want an ongoing monthly cost." So: the eight
practices are recorded ONCE on his computer (calm_voice_build, his key in
his environment only) into wellness/assets/voice, one clip per line, and
Calm plays them, with the phone's voice as the fallback. More practices
links to free human-voiced meditations. No real call is made here: the
command's web call is replaced by a stand-in.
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

ROOT = os.getcwd()
sys.path.insert(0, ROOT)

SUFFIX = '.bak_ra36'
ME = 'test_ra36_calm_voice.py'
PATCHER = 'apply_ra36_calm_voice.py'
PS1 = 'Push-PendingChanges.ps1'
J = os.path.join
PG = J(ROOT, 'pages')
T = J(PG, 'templates')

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


print(__doc__.strip().splitlines()[0])
W = J(ROOT, 'wellness')

head('1. THE SOURCE')
js = read(J(W, 'assets', 'wellness.js'))
cmd = read(J(W, 'management', 'commands', 'calm_voice_build.py'))
vo = read(J(W, 'voice.py'))
ok('function play(url)' in js and 'calm.play(clip)' in js and 'calm.wakePlayer(firstClip)' in js,
   'THE PLAYER: a recorded line plays; woken inside the tap that begins')
ok("if (calm.synth) calm.say(words).then(said)" in js, '  and the phone\'s voice reads a line whose clip will not play')
ok("os.environ.get('ELEVENLABS_API_KEY'" in cmd and 'print(key' not in cmd and "write(key" not in cmd
   and 'stdout.write(key' not in cmd and '%s\' % key' not in cmd,
   'THE KEY: from the environment only, never printed or written')
ok('DRY RUN' in cmd and "'--apply'" in cmd, 'THE COMMAND is a dry run unless --apply')
ok("NAME = re.compile(r'^\\d{2}-[0-9a-f]{8}\\.mp3$')" in vo, 'CLIP NAMES have a strict shape')
ok('Whose voice reads the Guided practices?' in read(J(W, 'guide.py')), 'THE GUIDE says whose voice it is')

head('2. DRIVEN')
os.environ.setdefault('SECRET_KEY', 'test-only-not-a-secret')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django                                               # noqa: E402
django.setup()
from django.conf import settings as _dj                     # noqa: E402
if 'testserver' not in _dj.ALLOWED_HOSTS and '*' not in _dj.ALLOWED_HOSTS:
    _dj.ALLOWED_HOSTS = list(_dj.ALLOWED_HOSTS) + ['testserver']
_dj.DB_FORCE_CLEANUP_INTERVAL = 10 ** 9


class Rollback(Exception):
    pass


import io                                                   # noqa: E402
import json                                                 # noqa: E402
import shutil                                               # noqa: E402
import tempfile                                             # noqa: E402
import urllib.request                                       # noqa: E402

tmp = tempfile.mkdtemp(prefix='ra36voice')
from wellness import voice as V                             # noqa: E402
from wellness import calm as C                              # noqa: E402
real_dir = V.VOICE_DIR
V.VOICE_DIR = tmp
real_open = urllib.request.urlopen
calls = []


class FakeResp(object):
    def __init__(self, data):
        self.data = data

    def read(self):
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_open(req, timeout=None):
    calls.append({'url': req.full_url, 'key': req.get_header('Xi-api-key'),
                  'body': json.loads(req.data.decode('utf-8'))})
    return FakeResp(b'ID3' + b'\x00' * 400)


try:
    from django.core.management import call_command
    from django.core.management.base import CommandError
    from django.test import Client
    from django.contrib.auth.models import Permission, User
    from django.db import transaction

    g = C.GUIDED_BY_KEY['reset']
    ok(V.clips_for(g, 'tester') == [None] * len(g['lines']) and not V.recorded(g, 'tester'), 'NO CLIPS: every line falls to the phone')
    urllib.request.urlopen = fake_open
    out = io.StringIO()
    call_command('calm_voice_build', name='tester', voice='abc123XYZ', only='reset', stdout=out)
    total = len(g['lines'])
    ok('%d line(s) to record' % total in out.getvalue() and 'DRY RUN' in out.getvalue() and not calls,
       'DRY RUN: says what it would record, makes no call')
    os.environ.pop('ELEVENLABS_API_KEY', None)
    try:
        call_command('calm_voice_build', name='tester', voice='abc123XYZ', only='reset', apply=True, stdout=io.StringIO())
        ok(False, 'NO KEY: refused')
    except CommandError as e:
        ok('ELEVENLABS_API_KEY' in str(e) and not calls, 'NO KEY: refused, with the reason, no call')
    os.environ['ELEVENLABS_API_KEY'] = 'stand-in-not-a-key'
    out = io.StringIO()
    call_command('calm_voice_build', name='tester', voice='abc123XYZ', only='reset', apply=True, stdout=out)
    ok(len(calls) == total and all(c['url'].startswith('https://api.elevenlabs.io/v1/text-to-speech/abc123XYZ')
                                   for c in calls), 'APPLY: one call per line, to the chosen voice', len(calls))
    ok(all(c['body']['model_id'] == 'eleven_v4' and 'previous_text' not in c['body'] for c in calls),
       '  Eleven v4 by default (Corinne was chosen on it), sent only what it takes')
    ok('stand-in-not-a-key' not in out.getvalue(), '  the key is never printed')
    ok(V.recorded(g, 'tester') and all(u and u.startswith('/wellness/app/voice/tester/reset/') for u in V.clips_for(g, 'tester')),
       '  every line now has its clip')
    calls[:] = []
    call_command('calm_voice_build', name='tester', voice='abc123XYZ', only='reset', apply=True, stdout=io.StringIO())
    ok(not calls, 'AGAIN: nothing left to record, no call (costs nothing)')
    calls[:] = []
    call_command('calm_voice_build', name='tester', voice='abc123XYZ', only='reset', apply=True, redo=True,
                 model='eleven_multilingual_v2', stdout=io.StringIO())
    ok(len(calls) == total and calls[1]['body'].get('previous_text') == g['lines'][0][1]
       and calls[0]['body'].get('next_text') == g['lines'][1][1] and calls[0]['body']['voice_settings'].get('speed') == 0.9,
       '--model eleven_multilingual_v2 --redo: every line again, each carrying its neighbours, a little slower')
    calls[:] = []
    # a line changes: its old clip no longer matches, is re-recorded, and the stale one goes
    old = g['lines'][2]
    g['lines'][2] = (old[0], old[1] + ' Gently.')
    ok(V.clips_for(g, 'tester')[2] is None and len(V.stale('reset', 'tester')) == 1, 'A LINE CHANGES: its old clip no longer counts')
    call_command('calm_voice_build', name='tester', voice='abc123XYZ', only='reset', apply=True, stdout=io.StringIO())
    ok(len(calls) == 1 and V.recorded(g, 'tester') and V.stale('reset', 'tester') == [], '  only that line is recorded again; the old clip removed')
    g['lines'][2] = old
    for bad in ('../x', 'abc def'):
        try:
            call_command('calm_voice_build', name='tester', voice=bad, stdout=io.StringIO())
            ok(False, 'BAD VOICE ID refused: %s' % bad)
        except CommandError:
            ok(True, 'BAD VOICE ID refused: %r' % bad)
    with transaction.atomic():
        u = User.objects.create_user('ra36w', 'ra36w@example.com', 'pw')
        u.user_permissions.add(Permission.objects.get(codename='can_access_wellness'))
        Cl = Client(SERVER_NAME='localhost')
        Cl.force_login(u)
        V.clips_for(g, 'tester')
        # RA37 - a voice is offered once all eight practices are recorded
        call_command('calm_voice_build', name='tester', voice='abc123XYZ', apply=True, stdout=io.StringIO())
        from django.urls import reverse
        t = Cl.get(reverse('wellness:calm_practice', args=['reset'])).content.decode()
        ok('/wellness/app/voice/tester/reset/00-' in t and 'the voice you choose guides you' in t,   # RA37 wording
           'THE PRACTICE PAGE carries the clips and says the voice is recorded')
        name = V.clip_name(0, g['lines'][0][1])
        r = Cl.get('/wellness/app/voice/tester/reset/%s' % name)
        ok(r.status_code == 200 and r['Content-Type'] == 'audio/mpeg' and 'immutable' in r['Cache-Control'],
           'A CLIP is served as audio, kept for a year')
        ok(Cl.get('/wellness/app/voice/tester/reset/..%2Fx.mp3').status_code == 404
           and Cl.get('/wellness/app/voice/tester/reset/00-zzzzzzzz.mp3').status_code == 404,
           '  nothing else can be asked for')
        from django.urls import reverse
        tg = Cl.get(reverse('wellness:calm_guided')).content.decode()
        ok('More practices' in tg and 'uclahealth.org' in tg and 'rel="noopener"' in tg,
           'MORE PRACTICES: UCLA and the Free Mindfulness Project, linked')
        ok('Spoken by Tester, a calm, recorded voice' in tg, '  the Guided page names the voice (RA37)')
        raise Rollback
except Rollback:
    pass
except Exception as e:                                       # noqa: BLE001
    import traceback
    traceback.print_exc()
    ok(False, 'section 2 ran', str(e)[:200])
finally:
    urllib.request.urlopen = real_open
    V.VOICE_DIR = real_dir
    os.environ.pop('ELEVENLABS_API_KEY', None)
    shutil.rmtree(tmp, ignore_errors=True)

head('3. REGISTERED')
import alv_rounds as RR                                     # noqa: E402
ok(SUFFIX in RR.ROUNDS, '%s is in alv_rounds.ROUNDS' % SUFFIX)
ok("'%s'" % ME in read(J(ROOT, PS1)), 'on the push gate suite list')
ok(os.path.isfile(J(ROOT, PATCHER)), 'the patcher is on disk')

print('')
print('=' * 74)
print('%d passed, %d failed, %d skipped' % (passed, failed, skipped))
print('=' * 74)
sys.exit(1 if failed else 0)
