# -*- coding: utf-8 -*-
"""wellness/voice.py - RA36, 29 Nov 2026. The recorded voices for Guided.

Demetri, 29 Nov: "the users have complained about the AI/Computer voice"
- the phone's own speech, which on many phones sounds robotic. Chosen:
record our own eight practices ONCE with a natural voice (ElevenLabs, one
paid month, then cancelled - "I don't want an ongoing monthly cost"; audio
made during a paid month keeps its commercial licence for good), keep the
MP3s with the app, and play them in place of the phone's voice.

RA37, same day: "Can I create a choice of three versions (with three
voices) that are stored and then the user can choose which voice they
prefer?" So each recorded voice has its own folder, a small voices.json
names them, and each person's choice is kept in their Wellness profile
(prefs['calm_voice']: a voice's slug, or 'phone').

ONE FILE PER LINE. A practice is still a list of (second, words); each
line has its own clip, so the timings, the bells and the circle stay as
they were. A clip's name carries a short hash of its words: change a line
in calm.py and its old clip no longer matches - that line falls back to
the phone's voice until the clips are built again. Nothing else breaks.

    assets/voice/voices.json
    assets/voice/<voice slug>/<practice key>/<nn>-<hash8>.mp3

RA36's first recordings (Corinne) sat straight under assets/voice; they
still play (the "legacy" voice, slug '') until calm_voice_build --adopt
moves them into their own folder.

Nothing about the person is sent anywhere: the clips are made once, on
Demetri's computer, from the scripts in calm.py, and served like any other
file of the app.
"""
import hashlib
import json
import os
import re

from django.urls import reverse

from . import calm as C

VOICE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'voice')
NAME = re.compile(r'^\d{2}-[0-9a-f]{8}\.mp3$')
KEY = re.compile(r'^[a-z_]{1,40}$')
SLUG = re.compile(r'^[a-z]{2,20}$')
PHONE = 'phone'
LEGACY = ''            # RA36's clips, straight under assets/voice

# More practices, with a real person's voice: free and shared by their
# makers, so we link to them rather than copy them (their licences are
# non-commercial and no-changes). They open in the browser.
MORE = [
    {'name': 'UCLA Mindful', 'by': 'Diana Winston, UCLA',
     'sub': 'Breathing, body scan, loving kindness - 3 to 19 minutes',
     'url': 'https://www.uclahealth.org/programs/uclamindful/free-guided-meditations/guided-meditations'},
    {'name': 'The Free Mindfulness Project', 'by': 'Mindfulness teachers, UK',
     'sub': 'Breath, body scan and sitting practices',
     'url': 'https://sites.google.com/a/freemindfulness.org/free-mindfulness/download'},
]


def tag(words):
    """The short hash of a line's words, as its clip's name carries."""
    return hashlib.sha1(words.strip().encode('utf-8')).hexdigest()[:8]


def clip_name(i, words):
    return '%02d-%s.mp3' % (i, tag(words))


def good_slug(slug):
    return bool(SLUG.match(slug or '')) and slug not in C.GUIDED_BY_KEY and slug != PHONE


def folder(slug=LEGACY):
    return VOICE_DIR if slug == LEGACY else os.path.join(VOICE_DIR, slug)


def clip_path(key, i, words, slug=LEGACY):
    return os.path.join(folder(slug), key, clip_name(i, words))


def clip_url(slug, key, name):
    if slug == LEGACY:
        return reverse('wellness:voice_clip', args=[key, name])
    return reverse('wellness:voice_clip_of', args=[slug, key, name])


def clips_for(g, slug=LEGACY):
    """For each line of a practice, the URL of its clip in this voice, or
    None when there is no clip that matches its words (then the phone
    reads that line)."""
    if slug is None or slug == PHONE:
        return [None] * len(g['lines'])
    out = []
    for i, (_at, words) in enumerate(g['lines']):
        if os.path.isfile(clip_path(g['key'], i, words, slug)):
            out.append(clip_url(slug, g['key'], clip_name(i, words)))
        else:
            out.append(None)
    return out


def recorded(g, slug=LEGACY):
    """Every line of this practice has its clip in this voice."""
    return all(clips_for(g, slug))


def complete(slug):
    """Every line of every practice has its clip in this voice."""
    return all(recorded(g, slug) for g in C.GUIDED)


def coverage(slug=LEGACY):
    """{practice key: (clips that match, lines)} - for the build report."""
    res = {}
    for g in C.GUIDED:
        have = sum(1 for u in clips_for(g, slug) if u)
        res[g['key']] = (have, len(g['lines']))
    return res


def stale(key, slug=LEGACY):
    """Files in a practice's folder that no line asks for any more."""
    g = C.GUIDED_BY_KEY.get(key)
    where = os.path.join(folder(slug), key)
    if not g or not os.path.isdir(where):
        return []
    want = {clip_name(i, w) for i, (_a, w) in enumerate(g['lines'])}
    return sorted(f for f in os.listdir(where) if f.endswith('.mp3') and f not in want)


# --- the list of voices ---------------------------------------------------
def manifest():
    """voices.json: {"default": slug, "voices": [{slug, name, about,
    voice_id, model}]} - written by calm_voice_build."""
    try:
        with open(os.path.join(VOICE_DIR, 'voices.json'), encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get('voices'), list):
            return data
    except (OSError, ValueError):
        pass
    return {'default': '', 'voices': []}


def save_manifest(data):
    os.makedirs(VOICE_DIR, exist_ok=True)
    with open(os.path.join(VOICE_DIR, 'voices.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write('\n')


def voices():
    """The voices a person can choose: every voice in voices.json whose
    eight practices are fully recorded, in its order - and RA36's first
    voice, while it still sits straight under assets/voice."""
    out = [v for v in manifest()['voices']
           if good_slug(v.get('slug')) and complete(v['slug'])]
    if complete(LEGACY):
        out.insert(0, {'slug': LEGACY, 'name': 'Corinne', 'about': 'Soothing, soft and warm'})
    return out


def chosen(prefs):
    """This person's voice: their choice when it is still on offer; else
    the default voice; else the first; else the phone's own voice."""
    offer = voices()
    slugs = [v['slug'] for v in offer]
    want = (prefs or {}).get('calm_voice')
    if want == PHONE:
        return PHONE
    if want in slugs:
        return want
    default = manifest().get('default')
    if default in slugs:
        return default
    return slugs[0] if slugs else PHONE


def sample(slug):
    """The URL of a voice's sample: the first line of A 3-minute reset."""
    g = C.GUIDED_BY_KEY.get('reset') or C.GUIDED[0]
    return clips_for(g, slug)[0]
