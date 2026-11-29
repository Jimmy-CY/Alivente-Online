# -*- coding: utf-8 -*-
"""apply_ra37_calm_voices.py - round RA37, 29 Nov 2026.

RELEASE RA37 - CALM: A CHOICE OF RECORDED VOICES, PER PERSON.

    - NEW, shipped beside this file: test_ra37_calm_voices.py.
    - wellness/voice.py: a folder per voice, voices.json, the person's
      choice (prefs['calm_voice']); RA36's first clips still play.
    - wellness/management/commands/calm_voice_build.py: --name, --label,
      --about, --default, --adopt.
    - wellness views, urls, help, guide, wellness.js, wellness.css, calm_practice.html (try a voice once, make it the default),
      calm_guided.html: choose the voice, Listen to each.
    - test_ra36_calm_voice.py: records into a named voice.

Stands on RA36. Idempotent. Edits backed up to .bak_ra37. No migration.
    python apply_ra37_calm_voices.py --check
    python apply_ra37_calm_voices.py
Then, with ELEVENLABS_API_KEY set in this computer's environment:
    python manage.py calm_voice_build --name corinne --label "Corinne" --about "Soothing, soft and warm" --voice FU2wlMFe7HYitm5uJynH --adopt
    python manage.py calm_voice_build --name <name> --label "<Name>" --about "<words>" --voice <Voice ID>          (dry run)
    python manage.py calm_voice_build --name <name> --label "<Name>" --about "<words>" --voice <Voice ID> --apply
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
SUFFIX = '.bak_ra37'
SHIPPED = ('test_ra37_calm_voices.py',
           'wellness/voice.py',
           'wellness/management/commands/calm_voice_build.py')
RETIRED = ()
# (file, the text it holds now, what it becomes) - exact, line endings
# included.
EDITS = json.loads('[["wellness/views.py", "    resp[\'Cache-Control\'] = \'public, max-age=31536000, immutable\'\\n    return resp\\n\\n\\n", "    resp[\'Cache-Control\'] = \'public, max-age=31536000, immutable\'\\n    return resp\\n\\n\\ndef voice_clip_of(request, slug, key, name):\\n    \\"\\"\\"RA37 - one recorded line in one of the voices (its own folder).\\"\\"\\"\\n    from . import voice as VO\\n    if not VO.good_slug(slug) or not VO.KEY.match(key) or not VO.NAME.match(name):\\n        raise Http404\\n    path = os.path.join(VO.folder(slug), key, name)\\n    if not os.path.isfile(path):\\n        raise Http404\\n    with open(path, \'rb\') as f:\\n        resp = HttpResponse(f.read(), content_type=\'audio/mpeg\')\\n    resp[\'Cache-Control\'] = \'public, max-age=31536000, immutable\'\\n    return resp\\n\\n\\n"], ["wellness/urls.py", "    path(\'app/voice/<str:key>/<str:name>\', views.voice_clip, name=\'voice_clip\'),\\n", "    path(\'app/voice/<str:key>/<str:name>\', views.voice_clip, name=\'voice_clip\'),\\n    # RA37 - each recorded voice in its own folder.\\n    path(\'app/voice/<str:slug>/<str:key>/<str:name>\', views.voice_clip_of, name=\'voice_clip_of\'),\\n"], ["wellness/urls.py", "    path(\'calm/done/\', CALM.done, name=\'calm_done\'),\\n", "    path(\'calm/done/\', CALM.done, name=\'calm_done\'),\\n    # RA37 - which recorded voice reads Guided, per person.\\n    path(\'calm/voice/\', CALM.voice_set, name=\'calm_voice_set\'),\\n"], ["wellness/views_calm.py", "                      \'clips\': VO.clips_for(g)},\\n", "                      \'clips\': VO.clips_for(g, mine),\\n                      \'voices\': {v[\'slug\']: VO.clips_for(g, v[\'slug\']) for v in offer}},\\n"], ["wellness/views_calm.py", "    return render(request, \'wellness/calm_practice.html\', {\\n        \'tab\': \'calm\', \'g\': g, \'recorded\': VO.recorded(g),\\n", "    mine = VO.chosen(_profile(request.user).prefs)          # RA37\\n    # RA37 - Demetri: \\"The user must have the ability to choose a voice, but\\n    # also to set that voice as default.\\" Every voice\'s clips go with the\\n    # page, so another can be tried for this session; the default is theirs.\\n    offer = VO.voices()\\n    return render(request, \'wellness/calm_practice.html\', {\\n        \'tab\': \'calm\', \'g\': g, \'recorded\': mine != VO.PHONE and VO.recorded(g, mine),\\n        \'offer\': offer, \'mine\': mine, \'phone\': VO.PHONE,\\n"], ["wellness/views_calm.py", "    return render(request, \'wellness/calm_guided.html\', {\\n        \'tab\': \'calm\', \'practices\': C.GUIDED,\\n        # RA36 - the recorded voice, when every practice has it.\\n        \'recorded\': all(VO.recorded(g) for g in C.GUIDED),\\n        \'more\': VO.MORE,\\n    })\\n", "    # RA37 - the recorded voices on offer, and this person\'s choice.\\n    mine = VO.chosen(_profile(request.user).prefs)\\n    offer = [dict(v, sample=VO.sample(v[\'slug\']), on=(v[\'slug\'] == mine)) for v in VO.voices()]\\n    return render(request, \'wellness/calm_guided.html\', {\\n        \'tab\': \'calm\', \'practices\': C.GUIDED,\\n        \'recorded\': mine != VO.PHONE,\\n        \'offer\': offer, \'phone_on\': mine == VO.PHONE,\\n        \'mine_name\': next((v[\'name\'] for v in offer if v[\'on\']), \'\'),\\n        \'more\': VO.MORE,\\n    })\\n\\n\\n@wellness_view\\n@require_POST\\ndef voice_set(request):\\n    \\"\\"\\"RA37 - keep this person\'s voice for Guided: a recorded voice\'s\\n    short name, or \'phone\'. Kept in their Wellness profile, so it follows\\n    them from phone to computer.\\"\\"\\"\\n    want = (request.POST.get(\'voice\') or \'\').strip()\\n    slugs = [v[\'slug\'] for v in VO.voices()]\\n    if want != VO.PHONE and want not in slugs:\\n        return HttpResponseBadRequest(\'no such voice\')\\n    prof = _profile(request.user)\\n    prefs = dict(prof.prefs or {})\\n    prefs[\'calm_voice\'] = want\\n    prof.prefs = prefs\\n    prof.save(update_fields=[\'prefs\', \'updated_at\'])\\n    return JsonResponse({\'ok\': True, \'voice\': want})\\n"], ["wellness/views_calm.py", "from .views import wellness_view\\n", "from .views import _profile, wellness_view\\n"], ["wellness/help.py", "    \'voice_clip\',\\n", "    \'voice_clip\',\\n    # RA37 - the same, per voice; and keeping a person\'s choice of voice.\\n    \'voice_clip_of\', \'calm_voice_set\',\\n"], ["wellness/assets/wellness.js", "      if (calm.synth) { try { var u = new SpeechSynthesisUtterance(\' \'); u.volume = 0; calm.synth.speak(u); } catch (e) { /* fine */ } }\\n", "      if (calm.synth) { try { var u = new SpeechSynthesisUtterance(\' \'); u.volume = 0; calm.synth.speak(u); } catch (e) { /* fine */ } }\\n      // RA37 - the voice chosen for this session (the default, or another\\n      // just this once); \'phone\' plays no recordings.\\n      var vsel = document.querySelector(\'[data-session-voice]\');\\n      if (vsel && D.voices) D.clips = vsel.value === \'phone\' ? [] : (D.voices[vsel.value] || []);\\n"], ["wellness/assets/wellness.js", "      calm.say(\'Hello. Let us take a slow breath together.\');\\n    });\\n  }\\n\\n", "      calm.say(\'Hello. Let us take a slow breath together.\');\\n    });\\n  }\\n\\n  // RA37 - choose the recorded voice (kept in the person\'s profile), and\\n  // hear a sample of each.\\n  var vchoose = document.querySelector(\'[data-voice-choose]\');\\n  if (vchoose) {\\n    vchoose.addEventListener(\'change\', function (e) {\\n      if (e.target.name !== \'calm_voice\') return;\\n      var saved = vchoose.querySelector(\'[data-voice-saved]\');\\n      calm.send(vchoose.getAttribute(\'data-url\'), {voice: e.target.value})\\n        .then(function () { if (saved) saved.hidden = false; })\\n        .catch(function () { if (saved) { saved.hidden = false; saved.textContent = \'Could not save - try again when online.\'; } });\\n    });\\n    vchoose.addEventListener(\'click\', function (e) {\\n      var b = e.target.closest(\'[data-voice-sample]\');\\n      if (!b) return;\\n      calm.hush();\\n      calm.play(b.getAttribute(\'data-voice-sample\'));\\n    });\\n  }\\n\\n  // RA37 - on a practice\'s start screen: try another voice for this\\n  // session, or make it the default.\\n  var vpick = document.querySelector(\'[data-session-voice]\');\\n  if (vpick) {\\n    var mk = document.querySelector(\'[data-make-default]\');\\n    var said = document.querySelector(\'[data-default-saved]\');\\n    var dflt = vpick.getAttribute(\'data-default\');\\n    var shown = function () { if (mk) mk.hidden = (vpick.value === dflt); if (said) said.hidden = true; };\\n    vpick.addEventListener(\'change\', shown);\\n    shown();\\n    if (mk) mk.addEventListener(\'click\', function (e) {\\n      e.preventDefault();\\n      calm.send(mk.getAttribute(\'data-url\'), {voice: vpick.value})\\n        .then(function () { dflt = vpick.value; vpick.setAttribute(\'data-default\', dflt); mk.hidden = true; if (said) said.hidden = false; })\\n        .catch(function () { if (said) { said.hidden = false; said.textContent = \'Could not save - try again when online.\'; } });\\n    });\\n  }\\n\\n"], ["wellness/assets/wellness.css", ".w-voice-sum::-webkit-details-marker { display: none; }\\n", ".w-voice-sum::-webkit-details-marker { display: none; }\\n/* RA37 - choose the recorded voice: a row per voice, its sample beside it. */\\n.w-voice-opt { display: flex; justify-content: space-between; align-items: center; gap: 12px; min-height: 44px; }\\n.w-voice-pickone { display: flex; align-items: center; gap: 10px; cursor: pointer; flex: 1; }\\n.w-voice-pickone input { width: 20px; height: 20px; accent-color: var(--w-sage-deep); }\\n"], ["wellness/templates/wellness/calm_guided.html", "    <span class=\\"w-row-side\\">{{ g.minutes }} min</span>\\n  </a>\\n  {% endfor %}\\n</div>\\n", "    <span class=\\"w-row-side\\">{{ g.minutes }} min</span>\\n  </a>\\n  {% endfor %}\\n</div>\\n\\n{% if offer %}\\n{# RA37 - choose the voice: each recorded voice with a sample, or the phone\'s own. Kept in this person\'s profile. #}\\n<div class=\\"w-card\\" data-voice-choose data-url=\\"{% url \'wellness:calm_voice_set\' %}\\">\\n  {% csrf_token %}\\n  <span class=\\"w-label\\">Your default voice</span>\\n  <p class=\\"w-quiet w-small\\" style=\\"margin:0\\">Tick one to make it your default for every practice. To try another just once, pick it on the practice\'s start screen.</p>\\n  {% for v in offer %}\\n  <div class=\\"w-voice-opt\\">\\n    <label class=\\"w-voice-pickone\\"><input type=\\"radio\\" name=\\"calm_voice\\" value=\\"{{ v.slug }}\\"{% if v.on %} checked{% endif %}> <span><strong>{{ v.name }}</strong>{% if v.about %} <span class=\\"w-quiet w-small\\">&middot; {{ v.about }}</span>{% endif %}</span></label>\\n    {% if v.sample %}<button type=\\"button\\" class=\\"w-btn ghost\\" data-voice-sample=\\"{{ v.sample }}\\" aria-label=\\"Listen to {{ v.name }}\\">&#9654; Listen</button>{% endif %}\\n  </div>\\n  {% endfor %}\\n  <div class=\\"w-voice-opt\\">\\n    <label class=\\"w-voice-pickone\\"><input type=\\"radio\\" name=\\"calm_voice\\" value=\\"phone\\"{% if phone_on %} checked{% endif %}> <span><strong>Phone voice</strong> <span class=\\"w-quiet w-small\\">&middot; your phone\'s own, set below</span></span></label>\\n  </div>\\n  <p class=\\"w-quiet w-small\\" style=\\"margin:0\\" data-voice-saved hidden>Saved as your default. It is kept with your account, on every device.</p>\\n</div>\\n{% endif %}\\n"], ["wellness/templates/wellness/calm_guided.html", "  <p class=\\"w-quiet\\" style=\\"margin:6px 0 0\\">{% if recorded %}Spoken by a calm, recorded voice.{% else %}Spoken by your phone\'s voice.{% endif %} Earphones help.</p>\\n", "  <p class=\\"w-quiet\\" style=\\"margin:6px 0 0\\">{% if recorded %}Spoken by {{ mine_name }}, a calm, recorded voice.{% else %}Spoken by your phone\'s voice.{% endif %} Earphones help.</p>\\n"], ["wellness/templates/wellness/calm_practice.html", "  {% if recorded %}{# RA36 - the recorded voice #}\\n", "  {% if offer %}{# RA37 - the voice for this session: the default, or another just this once; or make it the default #}\\n  <p style=\\"margin:0\\">Find a comfortable place. When you begin, a soft bell rings and the voice you choose guides you. The words show on screen too.</p>\\n  <label style=\\"display:flex;flex-direction:column;gap:6px\\">\\n    <span class=\\"w-label\\">Voice</span>\\n    <select class=\\"w-select\\" data-session-voice data-default=\\"{{ mine }}\\">\\n      {% for v in offer %}<option value=\\"{{ v.slug }}\\"{% if v.slug == mine %} selected{% endif %}>{{ v.name }}{% if v.slug == mine %} (your default){% endif %}</option>{% endfor %}\\n      <option value=\\"{{ phone }}\\"{% if mine == phone %} selected{% endif %}>Phone voice{% if mine == phone %} (your default){% endif %}</option>\\n    </select>\\n  </label>\\n  <p class=\\"w-quiet w-small\\" style=\\"margin:0\\"><a href=\\"#\\" data-make-default data-url=\\"{% url \'wellness:calm_voice_set\' %}\\" style=\\"color:var(--w-sage-deep)\\" hidden>Make this my default voice</a><span data-default-saved hidden>Saved as your default, on every device.</span></p>\\n  {% elif recorded %}{# RA36 - the recorded voice #}\\n"], ["wellness/guide.py", "          \'sent anywhere while you listen. If a recording cannot play, your \'\\n", "          \'sent anywhere while you listen. Choose your default voice on the \'\\n          \'Guided page - press Listen to hear each one; it is kept with your \'\\n          \'account, on every device. To try another voice just once, pick it \'\\n          \'on the practice\\\\\'s start screen (and Make this my default, if you \'\\n          \'like it). Or choose Phone voice for your phone\\\\\'s own. If a \'\\n          \'recording cannot play, your \'\\n"], ["alv_rounds.py", "    \'.bak_ra36\',\\n", "    \'.bak_ra36\',\\n    # RA37, 29 Nov 2026 - Calm: a choice of recorded voices, per person.\\n    \'.bak_ra37\',\\n"], ["Push-PendingChanges.ps1", "    \'test_ra36_calm_voice.py\'\\n", "    \'test_ra36_calm_voice.py\',\\n    # RA37, 29 Nov 2026 - Calm: a choice of recorded voices, per person.\\n    \'test_ra37_calm_voices.py\'\\n"], ["test_ra36_calm_voice.py", "        ok(\\"Spoken by your phone\'s voice\\" in tg or \'Spoken by your phone&#x27;s voice\' in tg,\\n           \'  only one practice recorded: the page still says the phone voice\')\\n", "        ok(\'Spoken by Tester, a calm, recorded voice\' in tg, \'  the Guided page names the voice (RA37)\')\\n"], ["test_ra36_calm_voice.py", "        V.clips_for(g)\\n        call_command(\'calm_voice_build\', voice=\'abc123XYZ\', only=\'reset\', apply=True, stdout=io.StringIO())\\n        from django.urls import reverse\\n        t = Cl.get(reverse(\'wellness:calm_practice\', args=[\'reset\'])).content.decode()\\n        ok(\'/wellness/app/voice/reset/00-\' in t and \'calm, recorded voice\' in t,\\n           \'THE PRACTICE PAGE carries the clips and says the voice is recorded\')\\n        name = V.clip_name(0, g[\'lines\'][0][1])\\n        r = Cl.get(\'/wellness/app/voice/reset/%s\' % name)\\n        ok(r.status_code == 200 and r[\'Content-Type\'] == \'audio/mpeg\' and \'immutable\' in r[\'Cache-Control\'],\\n           \'A CLIP is served as audio, kept for a year\')\\n        ok(Cl.get(\'/wellness/app/voice/reset/..%2Fx.mp3\').status_code == 404\\n           and Cl.get(\'/wellness/app/voice/reset/00-zzzzzzzz.mp3\').status_code == 404,\\n", "        V.clips_for(g, \'tester\')\\n        # RA37 - a voice is offered once all eight practices are recorded\\n        call_command(\'calm_voice_build\', name=\'tester\', voice=\'abc123XYZ\', apply=True, stdout=io.StringIO())\\n        from django.urls import reverse\\n        t = Cl.get(reverse(\'wellness:calm_practice\', args=[\'reset\'])).content.decode()\\n        ok(\'/wellness/app/voice/tester/reset/00-\' in t and \'the voice you choose guides you\' in t,   # RA37 wording\\n           \'THE PRACTICE PAGE carries the clips and says the voice is recorded\')\\n        name = V.clip_name(0, g[\'lines\'][0][1])\\n        r = Cl.get(\'/wellness/app/voice/tester/reset/%s\' % name)\\n        ok(r.status_code == 200 and r[\'Content-Type\'] == \'audio/mpeg\' and \'immutable\' in r[\'Cache-Control\'],\\n           \'A CLIP is served as audio, kept for a year\')\\n        ok(Cl.get(\'/wellness/app/voice/tester/reset/..%2Fx.mp3\').status_code == 404\\n           and Cl.get(\'/wellness/app/voice/tester/reset/00-zzzzzzzz.mp3\').status_code == 404,\\n"], ["test_ra36_calm_voice.py", "    ok(V.clips_for(g)[2] is None and len(V.stale(\'reset\')) == 1, \'A LINE CHANGES: its old clip no longer counts\')\\n    call_command(\'calm_voice_build\', voice=\'abc123XYZ\', only=\'reset\', apply=True, stdout=io.StringIO())\\n    ok(len(calls) == 1 and V.recorded(g) and V.stale(\'reset\') == [], \'  only that line is recorded again; the old clip removed\')\\n    g[\'lines\'][2] = old\\n    for bad in (\'../x\', \'abc def\'):\\n        try:\\n            call_command(\'calm_voice_build\', voice=bad, stdout=io.StringIO())\\n", "    ok(V.clips_for(g, \'tester\')[2] is None and len(V.stale(\'reset\', \'tester\')) == 1, \'A LINE CHANGES: its old clip no longer counts\')\\n    call_command(\'calm_voice_build\', name=\'tester\', voice=\'abc123XYZ\', only=\'reset\', apply=True, stdout=io.StringIO())\\n    ok(len(calls) == 1 and V.recorded(g, \'tester\') and V.stale(\'reset\', \'tester\') == [], \'  only that line is recorded again; the old clip removed\')\\n    g[\'lines\'][2] = old\\n    for bad in (\'../x\', \'abc def\'):\\n        try:\\n            call_command(\'calm_voice_build\', name=\'tester\', voice=bad, stdout=io.StringIO())\\n"], ["test_ra36_calm_voice.py", "    ok(V.recorded(g) and all(u and u.startswith(\'/wellness/app/voice/reset/\') for u in V.clips_for(g)),\\n       \'  every line now has its clip\')\\n    calls[:] = []\\n    call_command(\'calm_voice_build\', voice=\'abc123XYZ\', only=\'reset\', apply=True, stdout=io.StringIO())\\n    ok(not calls, \'AGAIN: nothing left to record, no call (costs nothing)\')\\n    calls[:] = []\\n    call_command(\'calm_voice_build\', voice=\'abc123XYZ\', only=\'reset\', apply=True, redo=True,\\n", "    ok(V.recorded(g, \'tester\') and all(u and u.startswith(\'/wellness/app/voice/tester/reset/\') for u in V.clips_for(g, \'tester\')),\\n       \'  every line now has its clip\')\\n    calls[:] = []\\n    call_command(\'calm_voice_build\', name=\'tester\', voice=\'abc123XYZ\', only=\'reset\', apply=True, stdout=io.StringIO())\\n    ok(not calls, \'AGAIN: nothing left to record, no call (costs nothing)\')\\n    calls[:] = []\\n    call_command(\'calm_voice_build\', name=\'tester\', voice=\'abc123XYZ\', only=\'reset\', apply=True, redo=True,\\n"], ["test_ra36_calm_voice.py", "    call_command(\'calm_voice_build\', voice=\'abc123XYZ\', only=\'reset\', apply=True, stdout=out)\\n", "    call_command(\'calm_voice_build\', name=\'tester\', voice=\'abc123XYZ\', only=\'reset\', apply=True, stdout=out)\\n"], ["test_ra36_calm_voice.py", "    try:\\n        call_command(\'calm_voice_build\', voice=\'abc123XYZ\', only=\'reset\', apply=True, stdout=io.StringIO())\\n", "    try:\\n        call_command(\'calm_voice_build\', name=\'tester\', voice=\'abc123XYZ\', only=\'reset\', apply=True, stdout=io.StringIO())\\n"], ["test_ra36_calm_voice.py", "    ok(V.clips_for(g) == [None] * len(g[\'lines\']) and not V.recorded(g), \'NO CLIPS: every line falls to the phone\')\\n    urllib.request.urlopen = fake_open\\n    out = io.StringIO()\\n    call_command(\'calm_voice_build\', voice=\'abc123XYZ\', only=\'reset\', stdout=out)\\n", "    ok(V.clips_for(g, \'tester\') == [None] * len(g[\'lines\']) and not V.recorded(g, \'tester\'), \'NO CLIPS: every line falls to the phone\')\\n    urllib.request.urlopen = fake_open\\n    out = io.StringIO()\\n    call_command(\'calm_voice_build\', name=\'tester\', voice=\'abc123XYZ\', only=\'reset\', stdout=out)\\n"], ["test_ra36_calm_voice.py", "# -*- coding: utf-8 -*-\\n", "# -*- coding: utf-8 -*-\\n# RA37, 29 Nov 2026 - each voice now has its own folder and a --name; this\\n# suite records into a voice called \\"tester\\" (test_ra37 covers the choice).\\n"]]')


def refuse(msg):
    raise SystemExit('RA37 REFUSED: %s' % msg)


def load(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        raw = f.read()
    return raw.decode('utf-8-sig'), raw[:3] == b'\xef\xbb\xbf'


def main():
    check = '--check' in sys.argv[1:]
    ps1, _ = load('Push-PendingChanges.ps1')
    if "'test_ra37_calm_voices.py'" in ps1:
        print('RA37 already applied.')
        return 0
    if "'test_ra36_calm_voice.py'" not in ps1:
        refuse('RA36 (apply_ra36_calm_voice.py) is not applied - '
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
            print('RA37 --check: %s would change' % rel)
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
            print('RA37 --check: %s would be moved to %s' % (rel, SUFFIX))
            continue
        if os.path.exists(p + SUFFIX):
            os.remove(p)
        else:
            os.rename(p, p + SUFFIX)
        print('  retired %s (kept as %s)' % (rel, SUFFIX))
    if not check:
        print('RA37 applied - Calm: a choice of recorded voices. No migration. Then: calm_voice_build --name corinne ... --adopt')
    return 0


if __name__ == '__main__':
    sys.exit(main())
