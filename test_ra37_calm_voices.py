# -*- coding: utf-8 -*-
"""test_ra37_calm_voices.py - round RA37, 29 Nov 2026.

RELEASE RA37 - CALM: A CHOICE OF RECORDED VOICES, PER PERSON.
Then: "The user must have the ability to choose a voice, but also to set
that voice as default." - try one for a session, or make it the default.
Demetri, 29 Nov: "Can I create a choice of three versions (with three
voices) that are stored and then the user can choose which voice they
prefer?" Each voice is recorded into its own folder (calm_voice_build
--name), voices.json names them, RA36's first recordings (Corinne) are
moved into their folder with --adopt, and each person's choice - a voice
or the phone's own - is kept in their Wellness profile. No real call is
made here: the command's web call is replaced by a stand-in.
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

SUFFIX = '.bak_ra37'
ME = 'test_ra37_calm_voices.py'
PATCHER = 'apply_ra37_calm_voices.py'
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
page = read(J(W, 'templates', 'wellness', 'calm_guided.html'))
ok('data-voice-choose' in page and 'data-voice-sample' in page and 'value="phone"' in page,
   'THE GUIDED PAGE: choose a voice, Listen to each, or the phone voice')
ok("calm.send(vchoose.getAttribute('data-url'), {voice: e.target.value})" in js, '  the choice is saved to the account')
ok("prefs['calm_voice'] = want" in read(J(W, 'views_calm.py')), '  in the Wellness profile (no new table)')
ok('Choose your default voice on the' in read(J(W, 'guide.py')) and 'just once' in read(J(W, 'guide.py')), 'THE GUIDE says how')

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

tmp = tempfile.mkdtemp(prefix='ra37voice')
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
    calls.append(req.full_url)
    return FakeResp(b'ID3' + b'\x00' * 200)


try:
    from django.core.management import call_command
    from django.core.management.base import CommandError
    from django.test import Client
    from django.contrib.auth.models import Permission, User
    from django.db import transaction
    from django.urls import reverse
    from wellness.models import WellnessProfile

    urllib.request.urlopen = fake_open
    os.environ['ELEVENLABS_API_KEY'] = 'stand-in-not-a-key'
    # RA36's first recordings, straight under assets/voice (the legacy place)
    for g in C.GUIDED:
        os.makedirs(os.path.join(tmp, g['key']), exist_ok=True)
        for i, (_a, w) in enumerate(g['lines']):
            with open(os.path.join(tmp, g['key'], V.clip_name(i, w)), 'wb') as f:
                f.write(b'ID3')
    ok([v['slug'] for v in V.voices()] == [''] and V.chosen({}) == '',
       'BEFORE --adopt: RA36\'s Corinne still plays from where she is')
    try:
        call_command('calm_voice_build', voice='abc', stdout=io.StringIO())
        ok(False, 'NO --name: refused')
    except CommandError as e:
        ok('--name' in str(e), 'NO --name: refused, saying so')
    for bad in ('reset', 'phone', 'a', 'Emily1'):
        try:
            call_command('calm_voice_build', name=bad, voice='abc', stdout=io.StringIO())
            ok(False, 'A BAD NAME refused: %s' % bad)
        except CommandError:
            ok(True, 'A BAD NAME refused: %r' % bad)
    out = io.StringIO()
    call_command('calm_voice_build', name='corinne', label='Corinne', about='Soothing, soft and warm',
                 voice='FU2wlMFe7HYitm5uJynH', adopt=True, stdout=out)
    ok('Adopted: 103 clip(s) moved into corinne/' in out.getvalue().replace(str(sum(len(g['lines']) for g in C.GUIDED)), '103')
       and not calls and not os.path.isdir(os.path.join(tmp, 'reset')),
       '--adopt: her clips move into corinne/, no call made', out.getvalue()[-120:])
    ok([v['slug'] for v in V.voices()] == ['corinne'] and V.manifest()['default'] == 'corinne'
       and V.manifest()['voices'][0]['name'] == 'Corinne', '  voices.json names her, the default')
    out = io.StringIO()
    call_command('calm_voice_build', name='emily', label='Emily', about='Calm, British', voice='EmilyID123', stdout=out)
    ok('103 line(s) to record' in out.getvalue().replace(str(sum(len(g['lines']) for g in C.GUIDED)), '103')
       and not calls and len(V.manifest()['voices']) == 1, 'A NEW VOICE, DRY RUN: lists every line, no call, nothing kept')
    call_command('calm_voice_build', name='emily', label='Emily', about='Calm, British', voice='EmilyID123',
                 only='reset', apply=True, stdout=io.StringIO())
    ok(calls and all('/EmilyID123' in c for c in calls) and [v['slug'] for v in V.voices()] == ['corinne'],
       '  recorded for one practice only: not offered yet (half a voice is never offered)')
    call_command('calm_voice_build', name='emily', apply=True, stdout=io.StringIO())
    ok([v['slug'] for v in V.voices()] == ['corinne', 'emily'] and V.manifest()['default'] == 'corinne',
       '  all eight recorded (its ID remembered from voices.json): offered; Corinne stays the default')
    call_command('calm_voice_build', name='george', label='George', about='Warm, British', voice='GeorgeID9',
                 apply=True, default=True, stdout=io.StringIO())
    ok([v['slug'] for v in V.voices()] == ['corinne', 'emily', 'george'] and V.manifest()['default'] == 'george',
       'A THIRD VOICE, made the default with --default')
    ok(V.chosen({}) == 'george' and V.chosen({'calm_voice': 'emily'}) == 'emily'
       and V.chosen({'calm_voice': 'phone'}) == 'phone' and V.chosen({'calm_voice': 'gone'}) == 'george',
       'CHOSEN: the person\'s pick; phone; else the default')

    with transaction.atomic():
        u = User.objects.create_user('ra37w', 'ra37w@example.com', 'pw')
        u.user_permissions.add(Permission.objects.get(codename='can_access_wellness'))
        Cl = Client(SERVER_NAME='localhost')
        Cl.force_login(u)
        t = Cl.get(reverse('wellness:calm_guided')).content.decode()
        ok(t.count('name="calm_voice"') == 4 and 'value="george" checked' in t and 'Spoken by George' in t,
           'THE GUIDED PAGE: three voices and the phone, the default ticked')
        ok(t.count('data-voice-sample="/wellness/app/voice/') == 3, '  each voice with its Listen sample')
        ok('Your default voice' in t and 'Tick one to make it your default' in t, '  headed as the default, with how to try one once')
        r = Cl.post(reverse('wellness:calm_voice_set'), {'voice': 'emily'})
        prof = WellnessProfile.objects.get(user=u)
        ok(r.status_code == 200 and prof.prefs.get('calm_voice') == 'emily', 'CHOOSE EMILY: kept in the profile')
        t = Cl.get(reverse('wellness:calm_practice', args=['reset'])).content.decode()
        D = json.loads(re.search(r'<script[^>]*id="calm-data"[^>]*>(.*?)</script>', t, re.S).group(1))
        ok(all(u and '/emily/reset/' in u for u in D['clips']), '  and the practice plays her clips by default')
        ok('data-session-voice data-default="emily"' in t and 'Emily (your default)' in t and 'data-make-default' in t,
           'THE START SCREEN: a Voice dropdown, the default marked, Make this my default')
        ok(Cl.post(reverse('wellness:calm_voice_set'), {'voice': 'nobody'}).status_code == 400,
           '  a voice that is not on offer is refused')
        Cl.post(reverse('wellness:calm_voice_set'), {'voice': 'phone'})
        t = Cl.get(reverse('wellness:calm_practice', args=['reset'])).content.decode()
        D = json.loads(re.search(r'<script[^>]*id="calm-data"[^>]*>(.*?)</script>', t, re.S).group(1))
        ok(D['clips'] == [None] * len(D['lines']) and 'value="phone" selected' in t,
           'PHONE VOICE as default: no clips by default, the phone reads')
        ok(set(D['voices']) == {'corinne', 'emily', 'george'} and all(D['voices']['george']),
           '  every voice\'s clips go with the page, to try one just this once')
        name = V.clip_name(0, C.GUIDED_BY_KEY['reset']['lines'][0][1])
        ok(Cl.get('/wellness/app/voice/emily/reset/%s' % name).status_code == 200
           and Cl.get('/wellness/app/voice/phone/reset/%s' % name).status_code == 404
           and Cl.get('/wellness/app/voice/Emily/reset/%s' % name).status_code == 404,
           'A VOICE\'S CLIP is served; nothing outside the voices can be asked for')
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
