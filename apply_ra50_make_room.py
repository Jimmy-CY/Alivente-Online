# -*- coding: utf-8 -*-
"""apply_ra50_make_room.py - round RA50, 7 Dec 2026.

RELEASE RA50 - TRAVEL: A LONGER VISIT MAKES ROOM AFTER IT; YOUR DAY'S
PER-DAY TIMES ONLY WITH SET PER DAY ON THE PHONE.

    - travel/dayorder.py: make_room - what a longer (or later) visit now
      runs into moves later; bookings never move.
    - travel/views_places.py: _room on Save, Visit length and Move;
      place_untime (Undo). travel/urls.py: place_untime, m_place_untime.
    - travel/templates: _untime.html ("Made room ... Undo") on the
      itinerary, Things to do and both place pages; _plan_choices.html and
      _plan_js.html hide the per-day times unless Set per day.
    - Help on the computer and the phone.
    - NEW, shipped beside this file: test_ra50_make_room.py,
      travel/templates/travel/_untime.html.

Stands on RA49. Idempotent. Edits backed up to .bak_ra50.
No migration, no new package.
    python apply_ra50_make_room.py --check
    python apply_ra50_make_room.py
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
SUFFIX = '.bak_ra50'
SHIPPED = ('test_ra50_make_room.py',
           'travel/templates/travel/_untime.html')
RETIRED = ()
# (file, the text it holds now, what it becomes) - exact, line endings
# included.
EDITS = json.loads('[["Push-PendingChanges.ps1", "    \'test_ra49_finish_by.py\'\\n", "    \'test_ra49_finish_by.py\',\\n    # RA50, 7 Dec 2026 - Travel: make room after a longer visit; per-day times on the phone.\\n    \'test_ra50_make_room.py\'\\n"], ["alv_rounds.py", "    \'.bak_ra49\',\\n", "    \'.bak_ra49\',\\n    # RA50, 7 Dec 2026 - Travel: a longer visit makes room after it on the itinerary (with Undo); Your day per-day times hidden on the phone unless chosen.\\n    \'.bak_ra50\',\\n"], ["pages/help_content/administration.html", "    <p><strong>Your day, visit lengths and public holidays.</strong> Under <em>When are you free?</em>, <strong>Your day</strong> sets <strong>Start from</strong> and <strong>Finish by</strong> &ndash; the <strong>same times every day</strong>, or <strong>set per day</strong> (a later start on the day you land, an early finish before a flight). Nothing is planned to start before Start from, each day&rsquo;s first visit starts as close to it as the opening hours allow, and the last visit has <em>finished</em> by Finish by &ndash; the walk or ride between visits never pushes one past it, or past the time a place closes. If you make a visit longer or move one onto a full day so that the day runs past Finish by, that visit is marked <strong>Ends after your Finish by</strong> &ndash; move something to another day. Every thing to do has a <strong>visit length</strong>: the web&rsquo;s estimate until you change it &ndash; on the place itself, or on <strong>Your plan</strong>, where the day is re-timed at once &ndash; and the planner always uses yours. <strong>Move</strong> on Your plan takes an optional <strong>time</strong>: the place goes then (inside your day and its opening hours, or it says why not) and the rest of that day moves round it. <strong>Public holidays</strong> come from a built-in holiday calendar for the country you are in; each place&rsquo;s look-up also says what it does on one. A place that closes on holidays is not planned that day, shorter holiday hours are kept to, and one whose holiday hours are not known is marked <strong>Public holiday &ndash; check it&rsquo;s open</strong>. The day shows the holiday by name, for example <em>Public holiday &middot; Immaculate Conception</em>.</p>\\r\\n", "    <p><strong>Your day, visit lengths and public holidays.</strong> Under <em>When are you free?</em>, <strong>Your day</strong> sets <strong>Start from</strong> and <strong>Finish by</strong> &ndash; the <strong>same times every day</strong>, or <strong>set per day</strong> (a later start on the day you land, an early finish before a flight). Nothing is planned to start before Start from, each day&rsquo;s first visit starts as close to it as the opening hours allow, and the last visit has <em>finished</em> by Finish by &ndash; the walk or ride between visits never pushes one past it, or past the time a place closes. If you make a visit longer or move one onto a full day so that the day runs past Finish by, that visit is marked <strong>Ends after your Finish by</strong> &ndash; move something to another day. Every thing to do has a <strong>visit length</strong>: the web&rsquo;s estimate until you change it &ndash; on the place itself, or on <strong>Your plan</strong>, where the day is re-timed at once &ndash; and the planner always uses yours. On the itinerary, make a visit longer (or give it a later time) and the things to do after it that day that it now runs into move later to make room &ndash; 15 minutes after the one before ends &ndash; and the page says so (<em>Made room &middot; O Thanasis now 13:45</em>) with <strong>Undo</strong>. Bookings never move; if a visit now runs into one, it says <em>check the time</em>. <strong>Move</strong> on Your plan takes an optional <strong>time</strong>: the place goes then (inside your day and its opening hours, or it says why not) and the rest of that day moves round it. <strong>Public holidays</strong> come from a built-in holiday calendar for the country you are in; each place&rsquo;s look-up also says what it does on one. A place that closes on holidays is not planned that day, shorter holiday hours are kept to, and one whose holiday hours are not known is marked <strong>Public holiday &ndash; check it&rsquo;s open</strong>. The day shows the holiday by name, for example <em>Public holiday &middot; Immaculate Conception</em>.</p>\\r\\n"], ["travel/dayorder.py", "    return _t(m), bool(below is not None and m + length > below[0])\\n\\n\\n", "    return _t(m), bool(below is not None and m + length > below[0])\\n\\n\\n# ---------------------------------------------------------------- RA50\\n# Demetri, 7 Dec 2026: \\"Why when I increase the Monastiraki visit length,\\n# it doesn\'t adjust the O Thanasis start time later?\\" - agreed: a longer\\n# visit (or a new time) makes room after it on that day.\\ndef make_room(p):\\n    \\"\\"\\"RA50 - after `p` (a thing to do on a day, with a time) got longer or\\n    moved: the things to do later that day that it now runs into move\\n    later - 15 minutes after the one before ends, to the quarter hour - one\\n    after another until one no longer runs into the one before. Bookings\\n    never move; one that a moved visit now runs into makes it tight.\\n    [{\'pk\', \'name\', \'time\', \'was\', \'tight\'}] of what moved.\\"\\"\\"\\n    if not (p.day and p.time):\\n        return []\\n    from .phone import on_day\\n    from .planner import kind_minutes\\n    day = p.day\\n    books = [span(b, day) for b in on_day(list(p.trip.bookings.all()),\\n                                          day)]\\n    books = [s for s in books if s]\\n    start = _m(p.time)\\n    end = start + kind_minutes(p)\\n    later = sorted([q for q in p.trip.places.filter(day=day)\\n                    if q.pk != p.pk and q.time and not q.booking_id and\\n                    _m(q.time) >= start], key=lambda q: (_m(q.time), q.pk))\\n    out = []\\n    for q in later:\\n        qs, ql = _m(q.time), kind_minutes(q)\\n        if qs >= end:\\n            break\\n        new = min(int(-(-(end + GAP) // 15) * 15), 23 * 60 + 45)\\n        tight = any((a < new + ql and b > new) if b > a else\\n                    (new <= a < new + ql) for a, b in books)\\n        was = q.time.strftime(\'%H:%M\')\\n        q.time = _t(new)\\n        q.save(update_fields=[\'time\', \'updated_at\'])\\n        out.append({\'pk\': q.pk, \'name\': q.name, \'time\': _t(new).strftime(\\n            \'%H:%M\'), \'was\': was, \'tight\': tight})\\n        end = new + ql\\n    return out\\n\\n\\n"], ["travel/views_places.py", "            \'back to the web\\\\\'s estimate\'))\\n    return _next(request, \'/travel/place/%d/\' % p.pk)\\n", "            \'back to the web\\\\\'s estimate\'))\\n    return _room(request, p, before,\\n                 _next(request, \'/travel/place/%d/\' % p.pk))\\n"], ["travel/views_places.py", "    estimate clears it. Plan my days uses it from then on.\\"\\"\\"\\n    p = _place(request, place_id)\\n", "    estimate clears it. Plan my days uses it from then on.\\"\\"\\"\\n    p = _place(request, place_id)\\n    from .planner import kind_minutes\\n    before = (p.day, p.time, kind_minutes(p))      # RA50\\n"], ["travel/views_places.py", "                                           .replace(\' 0\', \' \')))\\n    return _next(request, \'/travel/%d/itinerary/\' % p.trip_id)\\n", "                                           .replace(\' 0\', \' \')))\\n    return _room(request, p, before,\\n                 _next(request, \'/travel/%d/itinerary/\' % p.trip_id))\\n"], ["travel/views_places.py", "        messages.success(request, \'%s: in Things to do.\' % p.name)\\n        return _next(request, \'/travel/%d/wish-list/\' % p.trip_id)\\n", "        messages.success(request, \'%s: in Things to do.\' % p.name)\\n        return _next(request, \'/travel/%d/wish-list/\' % p.trip_id)\\n    from .planner import kind_minutes\\n    before = (p.day, p.time, kind_minutes(p))\\n"], ["travel/views_places.py", "             \'tight\': tight, \'said\': said}]\\n\\n\\n", "             \'tight\': tight, \'said\': said}]\\n\\n\\ndef _room(request, p, before, resp):\\n    \\"\\"\\"RA50 - when a thing to do\'s day, time or visit length changed: make\\n    room after it (dayorder.make_room), say what moved, keep it for Undo\\n    (the session), and add retimed=1 to where we go next, so that page\\n    shows the line with its Undo button.\\"\\"\\"\\n    from .dayorder import make_room\\n    from .planner import kind_minutes\\n    if (p.day, p.time, kind_minutes(p)) == before or \\\\\\n            getattr(resp, \'status_code\', 0) != 302:\\n        return resp\\n    moved = make_room(p)\\n    if not moved:\\n        return resp\\n    said = \', \'.join(\'%s now %s\' % (m[\'name\'], m[\'time\']) for m in moved)\\n    if any(m[\'tight\'] for m in moved):\\n        said += \' - it runs into a booking, check the time\'\\n    request.session[\'tv_untime\'] = {\\n        \'trip\': p.trip_id, \'said\': said,\\n        \'times\': {str(m[\'pk\']): m[\'was\'] for m in moved}}\\n    loc = resp[\'Location\']\\n    base, _h, frag = loc.partition(\'#\')\\n    resp[\'Location\'] = base + (\'&\' if \'?\' in base else \'?\') + \'retimed=1\' + (\\n        \'#\' + frag if frag else \'\')\\n    return resp\\n\\n\\n@travel_view\\n@require_POST\\ndef place_untime(request, trip_id):\\n    \\"\\"\\"RA50 - Undo: the things to do a longer visit moved go back to their\\n    times.\\"\\"\\"\\n    t = _trip(request, trip_id)\\n    u = request.session.pop(\'tv_untime\', None) or {}\\n    if u.get(\'trip\') == t.pk:\\n        for pk, was in (u.get(\'times\') or {}).items():\\n            q = t.places.filter(pk=int(pk)).first()\\n            if q is not None:\\n                q.time = _time(was) if was else None\\n                q.save(update_fields=[\'time\', \'updated_at\'])\\n        messages.success(request, \'Back as it was.\')\\n    nxt = (request.POST.get(\'next\') or \'\').replace(\'retimed=1\', \'\')\\n    if nxt.startswith(\'/travel/\') and \'//\' not in nxt:\\n        return redirect(nxt.rstrip(\'?&\'))\\n    if request.path.startswith(\'/travel/m/\'):\\n        return redirect(\'/travel/m/trip/%d/?tab=itinerary\' % t.pk)\\n    return redirect(\'/travel/%d/itinerary/\' % t.pk)\\n\\n\\n"], ["travel/views_places.py", "            return redirect(back)\\n        if request.path.startswith(\'/travel/m/\'):\\n            return _next(request, \'/travel/m/trip/%d/?tab=itinerary\'\\n                         % p.trip_id)\\n        return _next(request, \'/travel/%d/itinerary/\' % p.trip_id)\\n", "            # RA50 - and room made after it when it got longer or moved.\\n            return _room(request, p, before, redirect(back))\\n        if request.path.startswith(\'/travel/m/\'):\\n            return _room(request, p, before, _next(\\n                request, \'/travel/m/trip/%d/?tab=itinerary\' % p.trip_id))\\n        return _room(request, p, before,\\n                     _next(request, \'/travel/%d/itinerary/\' % p.trip_id))\\n"], ["travel/views_places.py", "        P.start(p)\\n    if request.method == \'POST\':\\n", "        P.start(p)\\n    if request.method == \'POST\':\\n        from .planner import kind_minutes\\n        before = (p.day, p.time, kind_minutes(p))\\n"], ["travel/urls.py", "    path(\'<int:trip_id>/ideas/also/\', views_ideas.also, name=\'ideas_also\'),\\n", "    path(\'<int:trip_id>/ideas/also/\', views_ideas.also, name=\'ideas_also\'),\\n    # RA50 - Undo for the things to do a longer visit moved.\\n    path(\'<int:trip_id>/untime/\', views_places.place_untime, name=\'place_untime\'),\\n    path(\'m/trip/<int:trip_id>/untime/\', views_places.place_untime,\\n         name=\'m_place_untime\'),\\n"], ["travel/templates/travel/_plan_banner.html", "{% comment %} TR-11, 17 Nov 2026 - Plan my days on the itinerary and on Things to do: Undo plan until you plan again (RA48, 6 Dec 2026: on past trips too - Demetri: \\"Let\'s add this to past trips as well\\") (Demetri: \\"Undo plan must stay available for longer\\"); \\"N new things since your plan - Fit them in\\"; a plan still to review; and a line after accepting or undoing. phone=True on the phone. {% endcomment %}\\n", "{% comment %} TR-11, 17 Nov 2026 - Plan my days on the itinerary and on Things to do: Undo plan until you plan again (RA48, 6 Dec 2026: on past trips too - Demetri: \\"Let\'s add this to past trips as well\\") (Demetri: \\"Undo plan must stay available for longer\\"); \\"N new things since your plan - Fit them in\\"; a plan still to review; and a line after accepting or undoing. phone=True on the phone. {% endcomment %}\\n{% include \'travel/_untime.html\' %}\\n"], ["travel/templates/travel/place_form.html", "<div class=\\"tv-wrap\\" style=\\"max-width: 820px; display: flex; flex-direction: column; gap: 14px\\">\\n", "<div class=\\"tv-wrap\\" style=\\"max-width: 820px; display: flex; flex-direction: column; gap: 14px\\">\\n{% if p %}{% include \'travel/_untime.html\' %}{% endif %}\\n"], ["travel/templates/travel/m/place.html", "{% block content %}\\n", "{% block content %}\\n{% if p %}{% include \'travel/_untime.html\' with phone=True %}{% endif %}\\n"], ["travel/templates/travel/m/help.html", "<section class=\\"tv-card\\"><p class=\\"tv-h2\\">Plan my days</p><p style=\\"margin: 0\\">On <b>Things to do</b>, <b>Plan my days</b> spreads what has no day over the trip. Three steps: can things already on a day move (a booked ticket always stays), which mornings, afternoons or evenings to keep free, and your pace, getting around and must-dos. It works out where each place is, its hours, how long a visit takes and when it is quiet, then fits them in near each other, never when closed, and only on a day you are in that country (going by your flights). <b>Your plan</b> shows each day; tap <b>Move</b> to change a day, then <b>Accept plan</b> &ndash; nothing changes before that. <b>Undo plan</b> stays until you plan again, even after the trip. Added more afterwards? <b>Fit them in</b> puts the new ones into the gaps.</p><p style=\\"margin: 8px 0 0\\"><b>Your day</b> sets <b>Start from</b> and <b>Finish by</b>, the same every day or per day: nothing starts earlier, and the last visit is over by then (the walk between never pushes one later). A visit you make longer or move onto a full day so it runs past is marked <b>Ends after your Finish by</b>. Each place has a <b>visit length</b> &ndash; change it on the place or on Your plan and the day is re-timed. <b>Move</b> can take a time too. <b>Public holidays</b> are known: a place that closes is not planned that day, and one whose holiday hours are unknown says <b>check it&rsquo;s open</b>.</p></section>\\n", "<section class=\\"tv-card\\"><p class=\\"tv-h2\\">Plan my days</p><p style=\\"margin: 0\\">On <b>Things to do</b>, <b>Plan my days</b> spreads what has no day over the trip. Three steps: can things already on a day move (a booked ticket always stays), which mornings, afternoons or evenings to keep free, and your pace, getting around and must-dos. It works out where each place is, its hours, how long a visit takes and when it is quiet, then fits them in near each other, never when closed, and only on a day you are in that country (going by your flights). <b>Your plan</b> shows each day; tap <b>Move</b> to change a day, then <b>Accept plan</b> &ndash; nothing changes before that. <b>Undo plan</b> stays until you plan again, even after the trip. Added more afterwards? <b>Fit them in</b> puts the new ones into the gaps.</p><p style=\\"margin: 8px 0 0\\"><b>Your day</b> sets <b>Start from</b> and <b>Finish by</b>, the same every day or per day: nothing starts earlier, and the last visit is over by then (the walk between never pushes one later). A visit you make longer or move onto a full day so it runs past is marked <b>Ends after your Finish by</b>. Each place has a <b>visit length</b> &ndash; change it on the place or on Your plan and the day is re-timed; on the itinerary, what comes after it that day moves later to make room (<b>Undo</b> puts it back; bookings never move). <b>Move</b> can take a time too. <b>Public holidays</b> are known: a place that closes is not planned that day, and one whose holiday hours are unknown says <b>check it&rsquo;s open</b>.</p></section>\\n"], ["travel/templates/travel/_plan_choices.html", "    <div data-plan-perday{% if times != \'day\' %} hidden{% endif %} style=\\"display: flex; flex-direction: column; gap: 6px\\">\\n", "    {# RA50, 7 Dec 2026 - the days show only with Set per day, on the phone too (Demetri: \\"on Mobile, When you are free shows both ... irrespective which button has been selected\\"): the inline display:flex outranked hidden where Bootstrap is not loaded, so display is set here and by the script. #}<div data-plan-perday{% if times != \'day\' %} hidden{% endif %} style=\\"display: {% if times == \'day\' %}flex{% else %}none{% endif %}; flex-direction: column; gap: 6px\\">\\n"], ["travel/templates/travel/_plan_js.html", "    r.addEventListener(\'change\', function () { if (per) { per.hidden = r.value !== \'day\' || !r.checked; } });\\n", "    r.addEventListener(\'change\', function () {\\n      if (!per) { return; }\\n      per.hidden = r.value !== \'day\' || !r.checked;\\n      per.style.display = per.hidden ? \'none\' : \'flex\';   /* RA50 - the phone has no Bootstrap [hidden] rule */\\n    });\\n"]]')


def refuse(msg):
    raise SystemExit('RA50 REFUSED: %s' % msg)


def load(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        raw = f.read()
    return raw.decode('utf-8-sig'), raw[:3] == b'\xef\xbb\xbf'


def main():
    check = '--check' in sys.argv[1:]
    ps1, _ = load('Push-PendingChanges.ps1')
    if "'test_ra50_make_room.py'" in ps1:
        print('RA50 already applied.')
        return 0
    if "'test_ra49_finish_by.py'" not in ps1:
        refuse('RA49 (apply_ra49_finish_by.py) is not applied - '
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
            print('RA50 --check: %s would change' % rel)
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
            print('RA50 --check: %s would be moved to %s' % (rel, SUFFIX))
            continue
        if os.path.exists(p + SUFFIX):
            os.remove(p)
        else:
            os.rename(p, p + SUFFIX)
        print('  retired %s (kept as %s)' % (rel, SUFFIX))
    if not check:
        print('RA50 applied - Travel: a longer visit makes room after it; per-day times on the phone.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
