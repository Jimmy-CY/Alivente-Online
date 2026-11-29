# -*- coding: utf-8 -*-
"""calm_voice_build - RA36, 29 Nov 2026. Record the Guided practices once.

Run on Demetri's own computer, during the one paid ElevenLabs month:

    python manage.py calm_voice_build --voice <Voice ID>            (a dry run)
    python manage.py calm_voice_build --voice <Voice ID> --apply    (records)

The API key is read from the environment variable ELEVENLABS_API_KEY and
from nowhere else. It is never printed, logged, or written to a file.

Only lines without a matching clip are recorded, so running it again costs
nothing unless a line's words changed (--redo records them all again, e.g.
for a different voice). The dry run makes no call at all: it says which
lines would be recorded and how many characters that is.

Then push as usual (the new clips go with it), and cancel the month.
"""
import json
import os
import time
import urllib.error
import urllib.request

from django.core.management.base import BaseCommand, CommandError

from wellness import calm as C
from wellness import voice as V

API = 'https://api.elevenlabs.io/v1/text-to-speech/%s?output_format=mp3_44100_64'
# Demetri, 29 Nov 06:48: "I am happy with Corinne" - auditioned on Eleven v4,
# so v4 is the default. eleven_multilingual_v2 remains a choice (--model).
MODEL = 'eleven_v4'
# Calm and even: steadier than the default.
SETTINGS = {'stability': 0.65, 'similarity_boost': 0.75}
# The older multilingual models also take these: a little slower than
# speech, and the neighbouring lines so one clip flows into the next.
# Eleven v4 is sent only what it is known to take.
OLDER = ('eleven_multilingual_v2', 'eleven_turbo_v2_5', 'eleven_flash_v2_5')
OLDER_SETTINGS = {'style': 0.0, 'use_speaker_boost': True, 'speed': 0.9}
TIMEOUT = 60


def record(key_env, voice, text, before, after, model, opener=None):
    """One line to MP3 bytes. before/after: the neighbouring lines, so the
    voice carries on naturally from one clip to the next."""
    settings = dict(SETTINGS)
    body = {'text': text, 'model_id': model, 'voice_settings': settings}
    if model in OLDER:
        settings.update(OLDER_SETTINGS)
        if before:
            body['previous_text'] = before
        if after:
            body['next_text'] = after
    req = urllib.request.Request(API % voice, data=json.dumps(body).encode('utf-8'), method='POST',
                                 headers={'xi-api-key': key_env, 'Content-Type': 'application/json',
                                          'Accept': 'audio/mpeg'})
    with (opener or urllib.request.urlopen)(req, timeout=TIMEOUT) as r:
        data = r.read()
    if not data[:3] == b'ID3' and not (len(data) > 1 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0):
        raise CommandError('ElevenLabs did not send back audio for: %s' % text[:40])
    return data


class Command(BaseCommand):
    help = 'Record the Guided practices once with an ElevenLabs voice (dry run unless --apply).'

    def add_arguments(self, p):
        p.add_argument('--voice', required=True, help='the ElevenLabs Voice ID (not secret)')
        p.add_argument('--apply', action='store_true', help='record (without it: a dry run, no calls)')
        p.add_argument('--only', default='', help='practice keys, comma separated (default: all)')
        p.add_argument('--redo', action='store_true', help='record every line again (a new voice)')
        p.add_argument('--model', default=MODEL)

    def handle(self, *a, **o):
        voice = o['voice'].strip()
        if not voice.isalnum():
            raise CommandError('That does not look like a Voice ID (letters and numbers only).')
        only = [k.strip() for k in o['only'].split(',') if k.strip()]
        bad = [k for k in only if k not in C.GUIDED_BY_KEY]
        if bad:
            raise CommandError('No such practice: %s. Practices: %s'
                               % (', '.join(bad), ', '.join(C.GUIDED_BY_KEY)))
        todo = []
        for g in C.GUIDED:
            if only and g['key'] not in only:
                continue
            lines = g['lines']
            for i, (_at, words) in enumerate(lines):
                if o['redo'] or not os.path.isfile(V.clip_path(g['key'], i, words)):
                    before = lines[i - 1][1] if i else ''
                    after = lines[i + 1][1] if i + 1 < len(lines) else ''
                    todo.append((g, i, words, before, after))
        chars = sum(len(t[2]) for t in todo)
        self.stdout.write('%d line(s) to record, %d characters.' % (len(todo), chars))
        if not o['apply']:
            for g, i, words, _b, _f in todo[:200]:
                self.stdout.write('  %s %02d  %s' % (g['key'], i, words[:70]))
            self.stdout.write('DRY RUN - nothing recorded, no call made. Add --apply to record.')
            return
        key = os.environ.get('ELEVENLABS_API_KEY', '').strip()
        if not key:
            raise CommandError('Set ELEVENLABS_API_KEY in this computer\'s environment first '
                               '(never in chat or a file), then run this again.')
        done = 0
        for g, i, words, before, after in todo:
            try:
                data = record(key, voice, words, before, after, o['model'])
            except urllib.error.HTTPError as e:
                if e.code == 401:
                    raise CommandError('ElevenLabs refused the key (401). Check ELEVENLABS_API_KEY.')
                if e.code == 402 or e.code == 429:
                    raise CommandError('ElevenLabs said %d (out of credits or too fast). %d recorded so far; '
                                       'run again later to carry on.' % (e.code, done))
                raise CommandError('ElevenLabs said %d on %s line %d.' % (e.code, g['key'], i))
            except urllib.error.URLError as e:
                raise CommandError('Could not reach ElevenLabs (%s). %d recorded so far.' % (e.reason, done))
            folder = os.path.join(V.VOICE_DIR, g['key'])
            os.makedirs(folder, exist_ok=True)
            with open(V.clip_path(g['key'], i, words), 'wb') as f:
                f.write(data)
            done += 1
            self.stdout.write('  recorded %s %02d (%d KB)' % (g['key'], i, len(data) // 1024))
            time.sleep(0.4)
        gone = 0
        for g in C.GUIDED:
            for f in V.stale(g['key']):
                os.remove(os.path.join(V.VOICE_DIR, g['key'], f))
                gone += 1
        cov = V.coverage()
        full = sum(1 for h, n in cov.values() if h == n)
        self.stdout.write('Done: %d recorded, %d old clip(s) removed. %d of %d practices fully recorded.'
                          % (done, gone, full, len(cov)))
        self.stdout.write('Next: push as usual - the new clips in wellness/assets/voice go with it.')
