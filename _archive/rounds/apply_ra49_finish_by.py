# -*- coding: utf-8 -*-
"""apply_ra49_finish_by.py - round RA49, 6 Dec 2026.

RELEASE RA49 - TRAVEL: YOUR PLAN KEEPS TO FINISH BY.

    - travel/planner.py: _lay / _until - each part of the day goes nearest
      next only while every visit still ends by your Finish by and before
      the place closes, else in the times they were fitted at; sequence
      takes your day's hours. reflow marks a visit pushed past Finish by
      (by Move or Visit length) as late.
    - Your plan (computer and phone): "Ends after your Finish by" on a
      late visit.
    - Help on the computer and the phone.
    - NEW, shipped beside this file: test_ra49_finish_by.py.

Stands on RA48. Idempotent. Edits backed up to .bak_ra49.
No migration, no new package.
    python apply_ra49_finish_by.py --check
    python apply_ra49_finish_by.py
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
SUFFIX = '.bak_ra49'
SHIPPED = ('test_ra49_finish_by.py',)
RETIRED = ()
# (file, the text it holds now, what it becomes) - exact, line endings
# included.
EDITS = json.loads('[["Push-PendingChanges.ps1", "    \'test_ra48_add_category.py\'\\n", "    \'test_ra48_add_category.py\',\\n    # RA49, 6 Dec 2026 - Travel: Your plan keeps to Finish by.\\n    \'test_ra49_finish_by.py\'\\n"], ["alv_rounds.py", "    \'.bak_ra48\',\\n", "    \'.bak_ra48\',\\n    # RA49, 6 Dec 2026 - Travel: Your plan keeps to Finish by - the walk between visits never pushes one past it.\\n    \'.bak_ra49\',\\n"], ["pages/help_content/administration.html", "    <p><strong>Your day, visit lengths and public holidays.</strong> Under <em>When are you free?</em>, <strong>Your day</strong> sets <strong>Start from</strong> and <strong>Finish by</strong> &ndash; the <strong>same times every day</strong>, or <strong>set per day</strong> (a later start on the day you land, an early finish before a flight). Nothing is planned to start before Start from, each day&rsquo;s first visit starts as close to it as the opening hours allow, and the last visit has <em>finished</em> by Finish by. Every thing to do has a <strong>visit length</strong>: the web&rsquo;s estimate until you change it &ndash; on the place itself, or on <strong>Your plan</strong>, where the day is re-timed at once &ndash; and the planner always uses yours. <strong>Move</strong> on Your plan takes an optional <strong>time</strong>: the place goes then (inside your day and its opening hours, or it says why not) and the rest of that day moves round it. <strong>Public holidays</strong> come from a built-in holiday calendar for the country you are in; each place&rsquo;s look-up also says what it does on one. A place that closes on holidays is not planned that day, shorter holiday hours are kept to, and one whose holiday hours are not known is marked <strong>Public holiday &ndash; check it&rsquo;s open</strong>. The day shows the holiday by name, for example <em>Public holiday &middot; Immaculate Conception</em>.</p>\\r\\n", "    <p><strong>Your day, visit lengths and public holidays.</strong> Under <em>When are you free?</em>, <strong>Your day</strong> sets <strong>Start from</strong> and <strong>Finish by</strong> &ndash; the <strong>same times every day</strong>, or <strong>set per day</strong> (a later start on the day you land, an early finish before a flight). Nothing is planned to start before Start from, each day&rsquo;s first visit starts as close to it as the opening hours allow, and the last visit has <em>finished</em> by Finish by &ndash; the walk or ride between visits never pushes one past it, or past the time a place closes. If you make a visit longer or move one onto a full day so that the day runs past Finish by, that visit is marked <strong>Ends after your Finish by</strong> &ndash; move something to another day. Every thing to do has a <strong>visit length</strong>: the web&rsquo;s estimate until you change it &ndash; on the place itself, or on <strong>Your plan</strong>, where the day is re-timed at once &ndash; and the planner always uses yours. <strong>Move</strong> on Your plan takes an optional <strong>time</strong>: the place goes then (inside your day and its opening hours, or it says why not) and the rest of that day moves round it. <strong>Public holidays</strong> come from a built-in holiday calendar for the country you are in; each place&rsquo;s look-up also says what it does on one. A place that closes on holidays is not planned that day, shorter holiday hours are kept to, and one whose holiday hours are not known is marked <strong>Public holiday &ndash; check it&rsquo;s open</strong>. The day shows the holiday by name, for example <em>Public holiday &middot; Immaculate Conception</em>.</p>\\r\\n"], ["travel/planner.py", "    for i, r in enumerate(day[\'items\']):\\n        if i == 0:\\n            r[\'hop\'] = \'\'\\n", "    # RA48 - a visit pushed past your Finish-by says so, so you can move\\n    # something else off the day.\\n    fin = _hm((day.get(\'hours\') or [None, None])[1])\\n    for i, r in enumerate(day[\'items\']):\\n        if i == 0:\\n            r[\'hop\'] = \'\'\\n        r[\'late\'] = fin is not None and \\\\\\n            (_hm(r[\'time\']) or 0) + r[\'minutes\'] > fin\\n"], ["travel/planner.py", "                })\\n                end_prev = t + it.minutes\\n                if it.pos:\\n                    prev = it.pos\\n", "                    # RA48 - still ends after your Finish-by (or closing).\\n                    \'late\': late,\\n                })\\n"], ["travel/planner.py", "            left = sorted(group, key=lambda x: x[0])\\n            while left:\\n                if prev and all(x[2].pos for x in left):\\n                    left.sort(key=lambda x: (km(prev, x[2].pos), x[0]))\\n                t, _k, it = left.pop(0)\\n                way, words = hop(prev, it.pos, mode) if (prev and it.pos) \\\\\\n                    else (0, \'\')\\n                if end_prev is not None:\\n                    t = max(t, end_prev + way)\\n                    t = int(math.ceil(t / 15.0) * 15)\\n", "            # RA48, 6 Dec 2026 - nearest next only while every visit still\\n            # ends by your Finish-by and before the place closes (Demetri:\\n            # \\"How can it set Diporto and Tavern Klimataria so late. I had\\n            # set daily time limits\\"); else in the times they were fitted\\n            # at - those were found inside both, with room to get there.\\n            day_e = (hours or {}).get(d, DEFAULT_HOURS)[1]\\n            laid = None\\n            for near in (True, False):\\n                laid = _lay(group, prev, end_prev, near, d, day_e, mode)\\n                if all(not late for _t, _it, _w, late in laid[0]):\\n                    break\\n            got, prev, end_prev = laid\\n            for t, it, words, late in got:\\n"], ["travel/planner.py", "def sequence(trip, items, placed, days, hotels, mode, fixed, bookings,\\n             fit=False):\\n    \\"\\"\\"Each day in visiting order, with times and the way between.\\"\\"\\"\\n", "def _until(it, d, t, day_e):\\n    \\"\\"\\"RA48 - by when a visit starting at t must be over: your Finish-by,\\n    or sooner when the place closes then.\\"\\"\\"\\n    opens = open_on(it.p, d)\\n    for o, c in opens or []:\\n        if o <= t < c:\\n            return min(c, day_e)\\n    return day_e\\n\\n\\ndef _lay(group, prev, end_prev, near, d, day_e, mode):\\n    \\"\\"\\"RA48 - one part of a day in visiting order: nearest next (near) or\\n    the times they were fitted at. ([(time, item, way, late)], prev,\\n    end_prev); late = it would end after your Finish-by or its closing.\\"\\"\\"\\n    left = sorted(group, key=lambda x: x[0])\\n    out = []\\n    while left:\\n        if near and prev and all(x[2].pos for x in left):\\n            left.sort(key=lambda x: (km(prev, x[2].pos), x[0]))\\n        t0, _k, it = left.pop(0)\\n        way, words = hop(prev, it.pos, mode) if (prev and it.pos) \\\\\\n            else (0, \'\')\\n        t = t0\\n        if end_prev is not None:\\n            t = max(t, end_prev + way)\\n            t = int(math.ceil(t / 15.0) * 15)\\n        out.append((t, it, words, t + it.minutes > _until(it, d, t0, day_e)))\\n        end_prev = t + it.minutes\\n        if it.pos:\\n            prev = it.pos\\n    return out, prev, end_prev\\n\\n\\ndef sequence(trip, items, placed, days, hotels, mode, fixed, bookings,\\n             fit=False, hours=None):\\n    \\"\\"\\"Each day in visiting order, with times and the way between. RA48 -\\n    hours {day: (start, finish-by)}: nothing is pushed past them.\\"\\"\\"\\n"], ["travel/planner.py", "                   bookings, fit=bool(answers.get(\'fit\')))\\n", "                   bookings, fit=bool(answers.get(\'fit\')), hours=hours)\\n"], ["travel/templates/travel/plan_review.html", "      {% if r.holiday_check %}<span class=\\"tv-pl-check\\" data-plan-holcheck style=\\"align-self: flex-start; padding: 2px 8px; border-radius: 8px; background: #FFF1DE; color: #7A3E00; font-size: .75rem; font-weight: 600\\">Public holiday &ndash; check it&rsquo;s open</span>{% endif %}\\n", "      {% if r.holiday_check %}<span class=\\"tv-pl-check\\" data-plan-holcheck style=\\"align-self: flex-start; padding: 2px 8px; border-radius: 8px; background: #FFF1DE; color: #7A3E00; font-size: .75rem; font-weight: 600\\">Public holiday &ndash; check it&rsquo;s open</span>{% endif %}{% if r.late %}<span class=\\"tv-pl-check\\" data-plan-late style=\\"align-self: flex-start; padding: 2px 8px; border-radius: 8px; background: #FDE7E4; color: #8E1F12; font-size: .75rem; font-weight: 600\\">Ends after your Finish by &ndash; move something to another day</span>{% endif %}\\n"], ["travel/templates/travel/m/plan_review.html", "  {% for r in d.line %}{% if r.fixed %}<div class=\\"tv-pl-dayrow\\" data-plan-fixed style=\\"color: #4A5A61\\"><span class=\\"t\\" style=\\"color: #4A5A61\\">{{ r.time|default:\\"&ndash;\\" }}</span><span><b>{{ r.name }}</b>{% if r.booked %} <span class=\\"tv-pl-tag\\">BOOKED</span>{% endif %}</span></div>{% else %}{% if r.hop %}<div class=\\"tv-pl-hop\\" style=\\"padding-left: 54px\\">{{ r.hop }}</div>{% endif %}<div class=\\"tv-pl-dayrow\\" data-plan-item=\\"{{ r.place }}\\"><span class=\\"t\\">{{ r.time }}</span><span style=\\"display: flex; flex-direction: column; gap: 2px\\"><span style=\\"display: flex; gap: 6px; align-items: center; flex-wrap: wrap\\"><b>{{ r.name }}</b>{% if r.new %}<span class=\\"tv-pl-tag must\\">NEW</span>{% endif %}{% if r.moved_from_date %}<span class=\\"tv-pl-tag moved\\">MOVED</span>{% endif %}</span><span class=\\"tv-muted tv-small\\">{{ r.minutes }} min{% if r.moved_from_date %} &middot; was {{ r.moved_from_date|date:\\"D j\\" }}{% endif %}{% if r.book %} &middot; book ahead{% endif %}</span>{% if r.holiday_check %}<span class=\\"tv-pl-check\\" data-plan-holcheck style=\\"align-self: flex-start; padding: 2px 8px; border-radius: 8px; background: #FFF1DE; color: #7A3E00; font-size: 11.5px; font-weight: 600\\">Public holiday &ndash; check it&rsquo;s open</span>{% endif %}\\n", "  {% for r in d.line %}{% if r.fixed %}<div class=\\"tv-pl-dayrow\\" data-plan-fixed style=\\"color: #4A5A61\\"><span class=\\"t\\" style=\\"color: #4A5A61\\">{{ r.time|default:\\"&ndash;\\" }}</span><span><b>{{ r.name }}</b>{% if r.booked %} <span class=\\"tv-pl-tag\\">BOOKED</span>{% endif %}</span></div>{% else %}{% if r.hop %}<div class=\\"tv-pl-hop\\" style=\\"padding-left: 54px\\">{{ r.hop }}</div>{% endif %}<div class=\\"tv-pl-dayrow\\" data-plan-item=\\"{{ r.place }}\\"><span class=\\"t\\">{{ r.time }}</span><span style=\\"display: flex; flex-direction: column; gap: 2px\\"><span style=\\"display: flex; gap: 6px; align-items: center; flex-wrap: wrap\\"><b>{{ r.name }}</b>{% if r.new %}<span class=\\"tv-pl-tag must\\">NEW</span>{% endif %}{% if r.moved_from_date %}<span class=\\"tv-pl-tag moved\\">MOVED</span>{% endif %}</span><span class=\\"tv-muted tv-small\\">{{ r.minutes }} min{% if r.moved_from_date %} &middot; was {{ r.moved_from_date|date:\\"D j\\" }}{% endif %}{% if r.book %} &middot; book ahead{% endif %}</span>{% if r.holiday_check %}<span class=\\"tv-pl-check\\" data-plan-holcheck style=\\"align-self: flex-start; padding: 2px 8px; border-radius: 8px; background: #FFF1DE; color: #7A3E00; font-size: 11.5px; font-weight: 600\\">Public holiday &ndash; check it&rsquo;s open</span>{% endif %}{% if r.late %}<span class=\\"tv-pl-check\\" data-plan-late style=\\"align-self: flex-start; padding: 2px 8px; border-radius: 8px; background: #FDE7E4; color: #8E1F12; font-size: 11.5px; font-weight: 600\\">Ends after your Finish by &ndash; move something to another day</span>{% endif %}\\n"], ["travel/templates/travel/m/help.html", "<section class=\\"tv-card\\"><p class=\\"tv-h2\\">Plan my days</p><p style=\\"margin: 0\\">On <b>Things to do</b>, <b>Plan my days</b> spreads what has no day over the trip. Three steps: can things already on a day move (a booked ticket always stays), which mornings, afternoons or evenings to keep free, and your pace, getting around and must-dos. It works out where each place is, its hours, how long a visit takes and when it is quiet, then fits them in near each other, never when closed, and only on a day you are in that country (going by your flights). <b>Your plan</b> shows each day; tap <b>Move</b> to change a day, then <b>Accept plan</b> &ndash; nothing changes before that. <b>Undo plan</b> stays until you plan again, even after the trip. Added more afterwards? <b>Fit them in</b> puts the new ones into the gaps.</p><p style=\\"margin: 8px 0 0\\"><b>Your day</b> sets <b>Start from</b> and <b>Finish by</b>, the same every day or per day: nothing starts earlier, and the last visit is over by then. Each place has a <b>visit length</b> &ndash; change it on the place or on Your plan and the day is re-timed. <b>Move</b> can take a time too. <b>Public holidays</b> are known: a place that closes is not planned that day, and one whose holiday hours are unknown says <b>check it&rsquo;s open</b>.</p></section>\\n", "<section class=\\"tv-card\\"><p class=\\"tv-h2\\">Plan my days</p><p style=\\"margin: 0\\">On <b>Things to do</b>, <b>Plan my days</b> spreads what has no day over the trip. Three steps: can things already on a day move (a booked ticket always stays), which mornings, afternoons or evenings to keep free, and your pace, getting around and must-dos. It works out where each place is, its hours, how long a visit takes and when it is quiet, then fits them in near each other, never when closed, and only on a day you are in that country (going by your flights). <b>Your plan</b> shows each day; tap <b>Move</b> to change a day, then <b>Accept plan</b> &ndash; nothing changes before that. <b>Undo plan</b> stays until you plan again, even after the trip. Added more afterwards? <b>Fit them in</b> puts the new ones into the gaps.</p><p style=\\"margin: 8px 0 0\\"><b>Your day</b> sets <b>Start from</b> and <b>Finish by</b>, the same every day or per day: nothing starts earlier, and the last visit is over by then (the walk between never pushes one later). A visit you make longer or move onto a full day so it runs past is marked <b>Ends after your Finish by</b>. Each place has a <b>visit length</b> &ndash; change it on the place or on Your plan and the day is re-timed. <b>Move</b> can take a time too. <b>Public holidays</b> are known: a place that closes is not planned that day, and one whose holiday hours are unknown says <b>check it&rsquo;s open</b>.</p></section>\\n"]]')


def refuse(msg):
    raise SystemExit('RA49 REFUSED: %s' % msg)


def load(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        raw = f.read()
    return raw.decode('utf-8-sig'), raw[:3] == b'\xef\xbb\xbf'


def main():
    check = '--check' in sys.argv[1:]
    ps1, _ = load('Push-PendingChanges.ps1')
    if "'test_ra49_finish_by.py'" in ps1:
        print('RA49 already applied.')
        return 0
    if "'test_ra48_add_category.py'" not in ps1:
        refuse('RA48 (apply_ra48_add_category.py) is not applied - '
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
            print('RA49 --check: %s would change' % rel)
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
            print('RA49 --check: %s would be moved to %s' % (rel, SUFFIX))
            continue
        if os.path.exists(p + SUFFIX):
            os.remove(p)
        else:
            os.rename(p, p + SUFFIX)
        print('  retired %s (kept as %s)' % (rel, SUFFIX))
    if not check:
        print('RA49 applied - Travel: Your plan keeps to Finish by.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
