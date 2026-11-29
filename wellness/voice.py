# -*- coding: utf-8 -*-
"""wellness/voice.py - RA36, 29 Nov 2026. The recorded voice for Guided.

Demetri, 29 Nov: "the users have complained about the AI/Computer voice"
- the phone's own speech, which on many phones sounds robotic. Chosen:
record our own eight practices ONCE with a natural voice (ElevenLabs, one
paid month, then cancelled - "I don't want an ongoing monthly cost"; audio
made during a paid month keeps its commercial licence for good), keep the
MP3s with the app, and play them in place of the phone's voice.

ONE FILE PER LINE. A practice is still a list of (second, words); each
line has its own clip, so the timings, the bells and the circle stay as
they were. A clip's name carries a short hash of its words: change a line
in calm.py and its old clip no longer matches - that line falls back to
the phone's voice until the clips are built again. Nothing else breaks.

    assets/voice/<practice key>/<nn>-<hash8>.mp3

Nothing about the person is sent anywhere: the clips are made once, on
Demetri's computer, from the scripts in calm.py, and served like any other
file of the app.
"""
import hashlib
import os
import re

from django.urls import reverse

from . import calm as C

VOICE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'voice')
NAME = re.compile(r'^\d{2}-[0-9a-f]{8}\.mp3$')
KEY = re.compile(r'^[a-z_]{1,40}$')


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


def clip_path(key, i, words):
    return os.path.join(VOICE_DIR, key, clip_name(i, words))


def clips_for(g):
    """For each line of a practice, the URL of its clip, or None when there
    is no clip that matches its words (then the phone reads that line)."""
    out = []
    for i, (_at, words) in enumerate(g['lines']):
        if os.path.isfile(clip_path(g['key'], i, words)):
            out.append(reverse('wellness:voice_clip', args=[g['key'], clip_name(i, words)]))
        else:
            out.append(None)
    return out


def coverage():
    """{practice key: (clips that match, lines)} - for the build report."""
    res = {}
    for g in C.GUIDED:
        have = sum(1 for u in clips_for(g) if u)
        res[g['key']] = (have, len(g['lines']))
    return res


def recorded(g):
    """Every line of this practice has its clip."""
    return all(clips_for(g))


def stale(key):
    """Files in a practice's folder that no line asks for any more."""
    g = C.GUIDED_BY_KEY.get(key)
    folder = os.path.join(VOICE_DIR, key)
    if not g or not os.path.isdir(folder):
        return []
    want = {clip_name(i, w) for i, (_a, w) in enumerate(g['lines'])}
    return sorted(f for f in os.listdir(folder) if f.endswith('.mp3') and f not in want)
