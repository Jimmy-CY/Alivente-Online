# -*- coding: utf-8 -*-
"""apply_ra36_calm_voice.py - round RA36, 29 Nov 2026.

RELEASE RA36 - WELLNESS CALM: THE RECORDED VOICE FOR GUIDED.

    - NEW, shipped beside this file: test_ra36_calm_voice.py;
      wellness/voice.py; wellness/management/commands/calm_voice_build.py;
      (wellness/assets/voice/ appears when the clips are built.)
    - wellness/assets/wellness.js: Guided plays the recorded line, the
      phone's voice as the fallback.
    - wellness/views.py, urls.py: the clips are served (voice_clip).
    - wellness/views_calm.py, help.py: the clips per practice; More
      practices (UCLA Mindful, the Free Mindfulness Project) linked.
    - calm_guided.html, calm_practice.html, guide.py: the words.

Stands on RA35. Idempotent. Edits backed up to .bak_ra36. No migration.
    python apply_ra36_calm_voice.py --check
    python apply_ra36_calm_voice.py
Then, during the one ElevenLabs month, with ELEVENLABS_API_KEY set in this
computer's environment (never in chat or a file):
    python manage.py calm_voice_build --voice <Voice ID>          (dry run)
    python manage.py calm_voice_build --voice <Voice ID> --apply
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
SUFFIX = '.bak_ra36'
SHIPPED = ('test_ra36_calm_voice.py',
           'wellness/voice.py',
           'wellness/management/commands/calm_voice_build.py')
RETIRED = ()
# (file, the text it holds now, what it becomes) - exact, line endings
# included.
EDITS = json.loads('[["wellness/views.py", "    resp[\'Cache-Control\'] = \'no-cache\'\\n    return resp\\n\\n\\n", "    resp[\'Cache-Control\'] = \'no-cache\'\\n    return resp\\n\\n\\ndef voice_clip(request, key, name):\\n    \\"\\"\\"RA36 - one recorded line of a Guided practice (wellness/voice.py).\\n    The names are checked against a strict shape: nothing outside the\\n    voice folder can be asked for. Clips never change under a name (the\\n    name carries a hash of the words), so they keep for a year.\\"\\"\\"\\n    from . import voice as VO\\n    if not VO.KEY.match(key) or not VO.NAME.match(name):\\n        raise Http404\\n    path = os.path.join(VO.VOICE_DIR, key, name)\\n    if not os.path.isfile(path):\\n        raise Http404\\n    with open(path, \'rb\') as f:\\n        resp = HttpResponse(f.read(), content_type=\'audio/mpeg\')\\n    resp[\'Cache-Control\'] = \'public, max-age=31536000, immutable\'\\n    return resp\\n\\n\\n"], ["wellness/urls.py", "    path(\'app/<str:name>\', views.asset, name=\'asset\'),\\n", "    path(\'app/<str:name>\', views.asset, name=\'asset\'),\\n    # RA36 - the recorded voice for Guided, one clip per line.\\n    path(\'app/voice/<str:key>/<str:name>\', views.voice_clip, name=\'voice_clip\'),\\n"], ["wellness/views_calm.py", "        \'tab\': \'calm\', \'g\': g,\\n        \'calm_data\': {\'kind\': \'guided\', \'key\': g[\'key\'], \'name\': g[\'name\'],\\n                      \'seconds\': g[\'minutes\'] * 60,\\n                      \'lines\': [[at, words] for at, words in g[\'lines\']]},\\n", "        \'tab\': \'calm\', \'g\': g, \'recorded\': VO.recorded(g),\\n        \'calm_data\': {\'kind\': \'guided\', \'key\': g[\'key\'], \'name\': g[\'name\'],\\n                      \'seconds\': g[\'minutes\'] * 60,\\n                      \'lines\': [[at, words] for at, words in g[\'lines\']],\\n                      # RA36 - the recorded voice, line by line (None: the\\n                      # phone reads that line).\\n                      \'clips\': VO.clips_for(g)},\\n"], ["wellness/views_calm.py", "        \'tab\': \'calm\', \'practices\': C.GUIDED,\\n", "        \'tab\': \'calm\', \'practices\': C.GUIDED,\\n        # RA36 - the recorded voice, when every practice has it.\\n        \'recorded\': all(VO.recorded(g) for g in C.GUIDED),\\n        \'more\': VO.MORE,\\n"], ["wellness/views_calm.py", "from . import calm as C\\n", "from . import calm as C\\nfrom . import voice as VO\\n"], ["wellness/help.py", "    \'cycle_delete\', \'tip_seen\', \'manifest\', \'service_worker\', \'asset\',\\n", "    \'cycle_delete\', \'tip_seen\', \'manifest\', \'service_worker\', \'asset\',\\n    # RA36 - a recorded line of a Guided practice: a file, not a screen.\\n    \'voice_clip\',\\n"], ["wellness/assets/wellness.js", "        if (mute) { mute.setAttribute(\'aria-pressed\', String(!S.voice)); mute.textContent = S.voice ? \'Words only\' : \'Voice on\'; mute.hidden = !calm.synth; }\\n", "        if (mute) { mute.setAttribute(\'aria-pressed\', String(!S.voice)); mute.textContent = S.voice ? \'Words only\' : \'Voice on\'; mute.hidden = !calm.synth && !firstClip; }\\n"], ["wellness/assets/wellness.js", "      if (calm.synth) { try { var u = new SpeechSynthesisUtterance(\' \'); u.volume = 0; calm.synth.speak(u); } catch (e) { /* fine */ } }\\n", "      if (calm.synth) { try { var u = new SpeechSynthesisUtterance(\' \'); u.volume = 0; calm.synth.speak(u); } catch (e) { /* fine */ } }\\n      // RA36 - and the recorded voice, for a Guided practice that has it.\\n      var firstClip = (D.clips || []).filter(Boolean)[0];\\n      if (firstClip) calm.wakePlayer(firstClip);\\n"], ["wellness/assets/wellness.js", "        if (S.voice && calm.synth) {\\n          S.talking = true;\\n          var mine = S.id;\\n          calm.say(words).then(function () { if (S && S.id === mine) S.talking = false; });\\n", "        // RA36 - the recorded line when there is one; the phone\'s voice\\n        // when there is not, or when it will not play.\\n        var clip = (D.clips || [])[S.line];\\n        if (S.voice && (clip || calm.synth)) {\\n          S.talking = true;\\n          var mine = S.id;\\n          var said = function () { if (S && S.id === mine) S.talking = false; };\\n          if (clip) {\\n            calm.play(clip).then(function (ok) {\\n              if (ok || !S || S.id !== mine || !S.since) { said(); return; }\\n              if (calm.synth) calm.say(words).then(said); else said();\\n            });\\n          } else {\\n            calm.say(words).then(said);\\n          }\\n"], ["wellness/assets/wellness.js", "      var on = S && S.voice && calm.synth;\\n      el.innerHTML = on ? \'<i></i><i></i><i></i> Voice on\' : (calm.synth ? \'Voice off\' : \'Words on screen\');\\n", "      var can = calm.synth || (D.clips || []).some(Boolean);   // RA36 - or recorded\\n      var on = S && S.voice && can;\\n      el.innerHTML = on ? \'<i></i><i></i><i></i> Voice on\' : (can ? \'Voice off\' : \'Words on screen\');\\n"], ["wellness/assets/wellness.js", "            say: say, hush: hush, bell: bell, wakeAudio: wakeAudio, stayAwake: stayAwake,\\n", "            say: say, play: play, wakePlayer: wakePlayer, player: player, hush: hush, bell: bell, wakeAudio: wakeAudio, stayAwake: stayAwake,\\n"], ["wellness/assets/wellness.js", "    function hush() { talk++; if (synth) synth.cancel(); }\\n", "    // RA36 - the recorded voice: one <audio>, reused line after line (a\\n    // phone lets it play on once a tap has started it).\\n    var player = (\'Audio\' in window) ? new Audio() : null;\\n    if (player) player.preload = \'auto\';\\n    function hush() {\\n      talk++;\\n      if (synth) synth.cancel();\\n      if (player) { try { player.pause(); } catch (e) { /* fine */ } }\\n    }\\n    // Play one recorded line. Resolves when it has finished - or, if it\\n    // cannot be played, with false (the caller then reads it aloud).\\n    function play(url) {\\n      var me = ++talk;\\n      if (!player || !url) return Promise.resolve(false);\\n      return new Promise(function (done) {\\n        var over = false;\\n        function end(ok) { if (over) return; over = true; clearTimeout(guard); player.onended = player.onerror = null; done(ok); }\\n        // A clip is never longer than a minute: a stop-watch in case\\n        // \'ended\' never comes.\\n        var guard = setTimeout(function () { end(true); }, 60000);\\n        player.onended = function () { end(true); };\\n        player.onerror = function () { end(false); };\\n        try {\\n          player.src = url;\\n          var p = player.play();\\n          if (p && p.catch) p.catch(function () { end(me === talk ? false : true); });\\n        } catch (e) { end(false); }\\n      });\\n    }\\n    // Inside the tap that starts a session: let the recorded voice play\\n    // later on phones that only allow sound a tap began.\\n    function wakePlayer(url) {\\n      if (!player || !url) return;\\n      try {\\n        player.muted = true;\\n        player.src = url;\\n        var p = player.play();\\n        var back = function () { try { player.pause(); } catch (e) { /* fine */ } player.muted = false; };\\n        if (p && p.then) p.then(back, back); else back();\\n      } catch (e) { player.muted = false; }\\n    }\\n"], ["wellness/templates/wellness/calm_guided.html", "<details class=\\"w-card\\" data-voice-box id=\\"voice\\">\\n  <summary class=\\"w-voice-sum\\"><span>Voice</span><span class=\\"w-quiet w-small\\" data-voice-name>Your phone\'s voice</span></summary>\\n", "{# RA36 - more practices with a real person\'s voice: free, shared by their makers, linked (not copied). #}\\n<div>\\n  <h2 class=\\"w-label\\" style=\\"margin:6px 0 0\\">More practices</h2>\\n  <p class=\\"w-quiet w-small\\" style=\\"margin:4px 0 0\\">Free, with a real person\'s voice. They open in your browser.</p>\\n</div>\\n<div class=\\"w-list\\">\\n  {% for m in more %}\\n  <a class=\\"w-row\\" href=\\"{{ m.url }}\\" target=\\"_blank\\" rel=\\"noopener\\">\\n    <span class=\\"w-row-main\\"><span class=\\"w-row-name\\">{{ m.name }}</span><span class=\\"w-row-sub\\">{{ m.sub }} \\u00b7 {{ m.by }}</span></span>\\n    <span class=\\"w-row-side\\" aria-hidden=\\"true\\">&#8599;</span>\\n  </a>\\n  {% endfor %}\\n</div>\\n\\n<details class=\\"w-card\\" data-voice-box id=\\"voice\\">\\n  <summary class=\\"w-voice-sum\\"><span>{% if recorded %}Phone voice{% else %}Voice{% endif %}</span><span class=\\"w-quiet w-small\\" data-voice-name>Your phone\'s voice</span></summary>\\n  {% if recorded %}<p class=\\"w-quiet w-small\\" style=\\"margin:0\\">The guided practices use the recorded voice. Your phone\'s voice still says the In and Out in Breathe, and reads a guided line if its recording cannot play.</p>{% endif %}\\n"], ["wellness/templates/wellness/calm_guided.html", "  <p class=\\"w-quiet\\" style=\\"margin:6px 0 0\\">Spoken by your phone\'s voice. Earphones help.</p>\\n", "  {# RA36 - the recorded voice, once the practices have it #}\\n  <p class=\\"w-quiet\\" style=\\"margin:6px 0 0\\">{% if recorded %}Spoken by a calm, recorded voice.{% else %}Spoken by your phone\'s voice.{% endif %} Earphones help.</p>\\n"], ["wellness/templates/wellness/calm_practice.html", "  <p style=\\"margin:0\\">Find a comfortable place. When you begin, a soft bell rings and your phone\'s voice guides you. The words show on screen too.</p>\\n  <p class=\\"w-quiet w-small\\" style=\\"margin:0\\">Voice: <span data-voice-name>your phone\'s voice</span> \\u00b7 <a href=\\"{% url \'wellness:calm_guided\' %}#voice\\" style=\\"color:var(--w-sage-deep)\\">change</a></p>\\n", "  {% if recorded %}{# RA36 - the recorded voice #}\\n  <p style=\\"margin:0\\">Find a comfortable place. When you begin, a soft bell rings and a calm, recorded voice guides you. The words show on screen too.</p>\\n  {% else %}\\n  <p style=\\"margin:0\\">Find a comfortable place. When you begin, a soft bell rings and your phone\'s voice guides you. The words show on screen too.</p>\\n  <p class=\\"w-quiet w-small\\" style=\\"margin:0\\">Voice: <span data-voice-name>your phone\'s voice</span> \\u00b7 <a href=\\"{% url \'wellness:calm_guided\' %}#voice\\" style=\\"color:var(--w-sage-deep)\\">change</a></p>\\n  {% endif %}\\n"], ["wellness/guide.py", "          \'female voice. Earphones help.\'},\\n", "          \'female voice. Earphones help.\'},\\n    # RA36, 29 Nov 2026 - the recorded voice, and more practices.\\n    {\'q\': \'Whose voice reads the Guided practices?\',\\n     \'a\': \'A calm, natural voice, recorded once for Wellness and kept with \'\\n          \'the app - so it sounds the same on every phone, and nothing is \'\\n          \'sent anywhere while you listen. If a recording cannot play, your \'\\n          \'phone\\\\\'s own voice reads that line instead. Under More practices \'\\n          \'on the Guided page there are free meditations with a real \'\\n          \'person\\\\\'s voice (UCLA Mindful, the Free Mindfulness Project); \'\\n          \'they open in your browser.\'},\\n"], ["alv_rounds.py", "    \'.bak_ra35\',\\n", "    \'.bak_ra35\',\\n    # RA36, 29 Nov 2026 - Wellness Calm: the recorded voice for Guided.\\n    \'.bak_ra36\',\\n"], ["Push-PendingChanges.ps1", "    \'test_ra35_santa_details_later.py\'\\n", "    \'test_ra35_santa_details_later.py\',\\n    # RA36, 29 Nov 2026 - Wellness Calm: the recorded voice for Guided.\\n    \'test_ra36_calm_voice.py\'\\n"]]')


def refuse(msg):
    raise SystemExit('RA36 REFUSED: %s' % msg)


def load(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        raw = f.read()
    return raw.decode('utf-8-sig'), raw[:3] == b'\xef\xbb\xbf'


def main():
    check = '--check' in sys.argv[1:]
    ps1, _ = load('Push-PendingChanges.ps1')
    if "'test_ra36_calm_voice.py'" in ps1:
        print('RA36 already applied.')
        return 0
    if "'test_ra35_santa_details_later.py'" not in ps1:
        refuse('RA35 (apply_ra35_santa_details_later.py) is not applied - '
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
            print('RA36 --check: %s would change' % rel)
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
            print('RA36 --check: %s would be moved to %s' % (rel, SUFFIX))
            continue
        if os.path.exists(p + SUFFIX):
            os.remove(p)
        else:
            os.rename(p, p + SUFFIX)
        print('  retired %s (kept as %s)' % (rel, SUFFIX))
    if not check:
        print('RA36 applied - Calm: the recorded voice for Guided. No migration. Then build the clips: python manage.py calm_voice_build --voice <Voice ID>')
    return 0


if __name__ == '__main__':
    sys.exit(main())
