/* Wellness - WL-1, 30 Oct 2026.
   Everything works without this file: every tick is a real form post.
   This makes it feel instant, runs the one-question-at-a-time steps,
   dismisses tips, and installs the app's service worker. */
(function () {
  'use strict';

  function post(form, extra) {
    var data = new FormData(form);
    if (extra) Object.keys(extra).forEach(function (k) { data.set(k, extra[k]); });
    return fetch(form.action, {
      method: 'POST', body: data, credentials: 'same-origin',
      headers: {'X-Requested-With': 'fetch'}
    }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }

  // ---- WL-16, 12 Nov 2026 - the phone's clock. Tell Wellness this
  // phone's time zone on every page; if the page was drawn on another
  // clock (a first visit, or after flying), draw it again, once.
  (function () {
    var tz = '';
    try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (e) { return; }
    if (!tz) return;
    // Zone names are letters, '/', '_', '-' and '+': safe in a cookie as they are.
    if (!/^[A-Za-z0-9_\/+-]{1,64}$/.test(tz)) return;
    document.cookie = 'w_tz=' + tz + '; path=/; max-age=31536000; samesite=lax';
    var drawn = document.body.getAttribute('data-tz') || '';
    if (drawn && drawn !== tz) {
      var key = 'w-tz-redrawn-' + tz;
      try { if (sessionStorage.getItem(key)) return; sessionStorage.setItem(key, '1'); } catch (e) { return; }
      location.reload();
    }
  })();

  // ---- WL-15, 2 Nov 2026 - a little joy (Demetri, 19:36-19:39): a soft
  // sound, a short vibration and a little movement for a tick, the whole
  // day done and a badge; Settings > Sounds and vibration (on by default).
  // Sounds are made here, like the Calm bells - nothing to download.
  var FX = (function () {
    var ctx = null;
    function on() { return document.body.getAttribute('data-fx') !== 'off'; }
    function still() {
      return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    }
    function audio() {
      var A = window.AudioContext || window.webkitAudioContext;
      if (!A) return null;
      if (!ctx) { try { ctx = new A(); } catch (e) { return null; } }
      if (ctx.state === 'suspended') { try { ctx.resume(); } catch (e) { /* later */ } }
      return ctx;
    }
    // notes: [[frequency, start (s), length (s), loudness]]
    function play(notes) {
      if (!on()) return;
      var c = audio();
      if (!c) return;
      var t0 = c.currentTime + 0.01;
      notes.forEach(function (n) {
        var o = c.createOscillator(), g = c.createGain();
        o.type = 'sine';
        o.frequency.value = n[0];
        g.gain.setValueAtTime(0.0001, t0 + n[1]);
        g.gain.exponentialRampToValueAtTime(n[3], t0 + n[1] + 0.012);
        g.gain.exponentialRampToValueAtTime(0.0001, t0 + n[1] + n[2]);
        o.connect(g); g.connect(c.destination);
        o.start(t0 + n[1]); o.stop(t0 + n[1] + n[2] + 0.05);
      });
    }
    function buzz(pattern) {
      if (!on() || !navigator.vibrate) return;
      try { navigator.vibrate(pattern); } catch (e) { /* not allowed */ }
    }
    return {
      on: on, still: still,
      tick: function () {          // a soft two-note ding
        play([[784, 0, 0.18, 0.07], [1175, 0.07, 0.32, 0.06]]);
        buzz(12);
      },
      allDone: function () {       // three rising notes
        play([[523, 0, 0.5, 0.07], [659, 0.12, 0.5, 0.07], [784, 0.24, 0.9, 0.08]]);
        buzz([15, 40, 15]);
      },
      badge: function () {         // a warm chime, a little richer
        play([[440, 0, 1.1, 0.06], [554, 0.1, 1.1, 0.06], [659, 0.2, 1.2, 0.06],
              [880, 0.32, 1.6, 0.07], [1320, 0.32, 1.2, 0.02]]);
        buzz([20, 40, 20]);
      }
    };
  })();
  window.WellnessFX = FX;

  // WL-16, 12 Nov 2026 - the whole day done (Demetri, 07:29: "like a
  // thing popping and confetti"): the ring pops, confetti bursts out of
  // it and falls across the screen, and "All done for today" slides in.
  // Once a day; still under reduce motion; the sound follows Settings.
  function dayDone(ring) {
    var key = 'w-day-done-' + (document.body.getAttribute('data-day') || '');
    try { if (sessionStorage.getItem(key)) return; sessionStorage.setItem(key, '1'); } catch (e) { /* show it */ }
    var card = ring.closest('section') || ring.parentNode;
    var banner = document.createElement('div');
    banner.className = 'w-day-banner';
    banner.setAttribute('role', 'status');
    banner.textContent = 'All done for today \uD83C\uDF89';
    card.appendChild(banner);
    requestAnimationFrame(function () { banner.classList.add('is-on'); });
    if (FX.still()) return;
    ring.classList.remove('w-glow', 'w-pop');
    void ring.getBoundingClientRect();
    ring.classList.add('w-glow', 'w-pop');
    var r = ring.getBoundingClientRect();
    var fall = document.createElement('div');
    fall.className = 'w-confetti';
    fall.setAttribute('aria-hidden', 'true');
    var colours = ['var(--w-sage)', 'var(--w-sand-line)', 'var(--w-sage-deep)', 'var(--w-sky)', '#E7B7A3'];
    var w = window.innerWidth, h = window.innerHeight;
    for (var i = 0; i < 46; i++) {
      var bit = document.createElement('i');
      var ang = -Math.PI / 2 + (Math.random() - 0.5) * Math.PI * 1.4;
      var up = 120 + Math.random() * 160;
      bit.style.left = (r.left + r.width / 2) + 'px';
      bit.style.top = (r.top + r.height / 2) + 'px';
      bit.style.setProperty('--ux', Math.round(Math.cos(ang) * up) + 'px');
      bit.style.setProperty('--uy', Math.round(Math.sin(ang) * up) + 'px');
      bit.style.setProperty('--dx', Math.round((Math.random() - 0.5) * w * 0.9) + 'px');
      bit.style.setProperty('--dy', Math.round(h * (0.55 + Math.random() * 0.45)) + 'px');
      bit.style.setProperty('--r', Math.round(360 + Math.random() * 720) + 'deg');
      bit.style.setProperty('--t', (1.1 + Math.random() * 0.7).toFixed(2) + 's');
      bit.style.background = colours[i % colours.length];
      if (i % 3 === 0) bit.style.borderRadius = '50%';
      fall.appendChild(bit);
    }
    document.body.appendChild(fall);
    setTimeout(function () { if (fall.parentNode) fall.parentNode.removeChild(fall); }, 2200);
  }

  // A badge, celebrated: the medallion rises into the middle, a short burst
  // of sage and sand behind it, the chime - then Nice.
  function celebrate(b, onNice) {
    if (!b || document.querySelector('.w-celebrate')) return;
    var box = document.createElement('div');
    box.className = 'w-celebrate' + (FX.still() ? ' is-still' : '');
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-label', 'New badge: ' + b.name);
    var card = document.createElement('div');
    card.className = 'w-celebrate-card';
    var burst = document.createElement('div');
    burst.className = 'w-burst';
    burst.setAttribute('aria-hidden', 'true');
    if (!FX.still()) {
      var colours = ['var(--w-sage)', 'var(--w-sand-line)', 'var(--w-sage-deep)', 'var(--w-sky)'];
      for (var i = 0; i < 18; i++) {
        var bit = document.createElement('i');
        var ang = (Math.PI * 2 * i) / 18 + Math.random() * 0.3;
        var dist = 90 + Math.random() * 70;
        bit.style.setProperty('--dx', Math.round(Math.cos(ang) * dist) + 'px');
        bit.style.setProperty('--dy', Math.round(Math.sin(ang) * dist) + 'px');
        bit.style.setProperty('--r', Math.round(Math.random() * 360) + 'deg');
        bit.style.background = colours[i % colours.length];
        burst.appendChild(bit);
      }
    }
    var medal = document.createElement('span');
    medal.className = 'w-badge w-medal ' + (b.family || '');
    medal.setAttribute('aria-hidden', 'true');
    medal.textContent = b.mark || '';
    var lab = document.createElement('span');
    lab.className = 'w-label';
    lab.textContent = 'New badge';
    var name = document.createElement('strong');
    name.className = 'w-celebrate-name';
    name.textContent = b.name;
    var line = document.createElement('p');
    line.className = 'w-quiet';
    line.textContent = b.line || '';
    var ok = document.createElement('button');
    ok.type = 'button';
    ok.className = 'w-btn full';
    ok.textContent = 'Nice';
    card.appendChild(burst); card.appendChild(medal); card.appendChild(lab);
    card.appendChild(name); card.appendChild(line); card.appendChild(ok);
    box.appendChild(card);
    document.body.appendChild(box);
    requestAnimationFrame(function () { box.classList.add('is-on'); });
    FX.badge();
    ok.focus();
    function close() {
      box.classList.remove('is-on');
      setTimeout(function () { if (box.parentNode) box.parentNode.removeChild(box); }, 250);
      if (onNice) onNice();
    }
    ok.addEventListener('click', close);
    box.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });
  }

  // Today: a badge earned since last time is celebrated once.
  (function () {
    var card = document.querySelector('[data-new-badge]');
    if (!card) return;
    var key = 'w-badge-shown-' + card.getAttribute('data-badge-key');
    try { if (sessionStorage.getItem(key)) return; sessionStorage.setItem(key, '1'); } catch (e) { /* show anyway */ }
    setTimeout(function () {
      celebrate({key: card.getAttribute('data-badge-key'), name: card.getAttribute('data-badge-name'),
                 line: card.getAttribute('data-badge-line'), mark: card.getAttribute('data-badge-mark'),
                 family: card.getAttribute('data-badge-family')}, function () {
        var f = card.querySelector('form');
        if (f) f.submit();
      });
    }, 350);
  })();

  // ---- Today: a tick is instant, and the ring follows it.
  function updateRing() {
    var ring = document.querySelector('[data-today-ring]');
    if (!ring) return;
    var all = document.querySelectorAll('[data-habit-row]');
    var done = document.querySelectorAll('[data-habit-row].is-done');
    var total = all.length, n = done.length;
    var circ = parseFloat(ring.getAttribute('data-circ'));
    var fill = ring.querySelector('.fill');
    fill.setAttribute('stroke-dasharray',
      (total ? circ * n / total : 0).toFixed(1) + ' ' + circ.toFixed(1));
    ring.querySelector('text').textContent = n + '/' + total;
    var mood = document.querySelector('[data-today-mood]');
    if (mood) {
      var left = total - n;
      mood.textContent = left === 0 ? 'All done. Enjoy the rest of your day.'
        : n === 0 ? 'Ready when you are.'
        : (n * 2 >= total ? 'Nicely done. ' : 'A good start. ') + left + ' to go.';
    }
  }

  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (!form.matches('[data-tick]')) return;
    e.preventDefault();
    var row = form.querySelector('[data-habit-row]');
    var was = row.classList.contains('is-done');
    row.classList.toggle('is-done', !was);
    row.setAttribute('aria-pressed', String(!was));
    row.classList.remove('w-settle');
    if (!was) { void row.offsetWidth; row.classList.add('w-settle'); }
    updateRing();
    // WL-15 - a tick sounds and taps; the last one of the day, a little more.
    var ring = document.querySelector('[data-today-ring]');
    if (!was) {
      var all = document.querySelectorAll('[data-habit-row]').length;
      var got = document.querySelectorAll('[data-habit-row].is-done').length;
      // The whole day - on Today only (Catch up has no ring).
      if (ring && all && got === all) {
        FX.allDone();
        dayDone(ring);
      } else {
        FX.tick();
      }
    }
    // WL-16 - Catch up: the picked day's count follows the ticks.
    var chip = document.querySelector('[data-catch-day].picked .d-left');
    if (chip) {
      var left = document.querySelectorAll('[data-habit-row]:not([data-flex]):not(.is-done)').length;
      chip.textContent = left ? left + ' left' : '\u2713';
      chip.parentNode.classList.toggle('clear', !left);
    }
    post(form).then(function (res) {
      row.classList.toggle('is-done', res.done);
      row.setAttribute('aria-pressed', String(res.done));
      var meta = row.querySelector('[data-week]');
      if (meta && res.week_target) meta.textContent = res.week_got + ' of ' + res.week_target + ' this week';
      updateRing();
      if (res.badge) {
        setTimeout(function () {
          celebrate(res.badge, function () {
            var t = form.querySelector('[name=csrfmiddlewaretoken]');
            var d = new FormData();
            if (t) d.set('csrfmiddlewaretoken', t.value);
            fetch(res.badges_seen, {method: 'POST', body: d, credentials: 'same-origin',
                                    headers: {'X-Requested-With': 'fetch'}}).catch(function () {});
          });
        }, 500);
      }
    }).catch(function () {
      // Could not reach the server: put it back and let the form do it.
      row.classList.toggle('is-done', was);
      updateRing();
      form.submit();
    });
  });

  // ---- Tips: gone for good once tapped.
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-tip-ok]');
    if (!b) return;
    var form = b.closest('form');
    var tip = b.closest('.w-tip');
    if (!form) return;
    e.preventDefault();
    tip.classList.add('is-gone');
    post(form).catch(function () {});
  });

  // ---- Steps: one question at a time (welcome cards and the habit form).
  function stepper(root) {
    var steps = root.querySelectorAll(root.getAttribute('data-steps'));
    var bars = root.querySelectorAll('[data-step-bar] i');
    var i = 0;
    function show(n) {
      i = Math.max(0, Math.min(steps.length - 1, n));
      steps.forEach(function (s, k) { s.classList.toggle('is-current', k === i); });
      bars.forEach(function (b, k) { b.classList.toggle('on', k <= i); });
      var f = steps[i].querySelector('input:not([type=hidden]):not([type=checkbox]):not([type=radio]), select');
      if (f && root.hasAttribute('data-focus')) f.focus({preventScroll: true});
    }
    root.addEventListener('click', function (e) {
      if (e.target.closest('[data-next]')) {
        var need = steps[i].querySelector('[data-required]');
        if (need && !need.value.trim()) { need.focus(); need.setAttribute('aria-invalid', 'true'); e.preventDefault(); return; }
        e.preventDefault(); show(i + 1);
      } else if (e.target.closest('[data-back]')) {
        e.preventDefault(); show(i - 1);
      }
    });
    var firstErr = root.querySelector('[data-has-error]');
    show(firstErr ? Array.prototype.indexOf.call(steps, firstErr.closest(root.getAttribute('data-steps'))) : 0);
  }
  document.querySelectorAll('[data-steps]').forEach(stepper);

  // ---- Examples you can tap.
  document.addEventListener('click', function (e) {
    var c = e.target.closest('[data-fill]');
    if (!c) return;
    e.preventDefault();
    var input = document.getElementById(c.getAttribute('data-fill'));
    input.value = c.getAttribute('data-value');
    input.dispatchEvent(new Event('input', {bubbles: true}));
  });

  // ---- WL-1b: an example sets the whole habit - kind, amount, schedule.
  document.addEventListener('click', function (e) {
    var c = e.target.closest('[data-preset]');
    if (!c) return;
    e.preventDefault();
    var form = c.closest('form'), p = JSON.parse(c.getAttribute('data-preset'));
    function set(name, val) {
      var els = form.querySelectorAll('[name="' + name + '"]');
      els.forEach(function (el) {
        if (el.type === 'radio' || el.type === 'checkbox') el.checked = (String(el.value) === String(val));
        else el.value = val;
      });
    }
    set('name', p.name || '');
    set('kind', p.kind || 'yes_no');
    set('target', p.target || '');
    set('unit', p.unit || '');
    set('schedule', p.schedule || 'daily');
    if (p.per_week) set('per_week', p.per_week);
    if (p.time_of_day) set('time_of_day', p.time_of_day);
    // WL-7, WL-8 - an example can tick itself, or be a challenge.
    set('auto_from', p.auto_from || '');
    set('challenge', p.challenge || '');
    form.dispatchEvent(new Event('change', {bubbles: true}));
  });

  // ---- WL-8 / WL-12: a challenge follows the schedule - days for every
  // day, weeks for times a week and chosen days. Choosing one no longer
  // changes the schedule (it used to turn the habit into every day).
  document.querySelectorAll('[data-habit-form]').forEach(function (form) {
    form.addEventListener('change', function (e) {
      var t = e.target;
      // CY-3 - "Own": the number box takes the focus.
      if (t.name === 'challenge' && t.value === 'own') {
        var box = form.querySelector('[name=challenge_own]'); if (box) box.focus();
      } else if (t.name === 'challenge_w' && t.value === 'own') {
        var boxw = form.querySelector('[name=challenge_own_w]'); if (boxw) boxw.focus();
      } else if (t.name === 'challenge_own' && t.value) {
        var own = form.querySelector('[name=challenge][value=own]');
        if (own) own.checked = true;
      } else if (t.name === 'challenge_own_w' && t.value) {
        var ownw = form.querySelector('[name=challenge_w][value=own]');
        if (ownw) ownw.checked = true;
      }
    }, true);
  });

  // ---- The habit form shows only the fields its choices need.
  function sync(form) {
    var kind = (form.querySelector('[name=kind]:checked') || {}).value;
    var sched = (form.querySelector('[name=schedule]:checked') || {}).value;
    form.querySelectorAll('[data-when-kind]').forEach(function (el) {
      el.hidden = el.getAttribute('data-when-kind').split(' ').indexOf(kind) < 0;
    });
    form.querySelectorAll('[data-when-schedule]').forEach(function (el) {
      el.hidden = el.getAttribute('data-when-schedule').split(' ').indexOf(sched) < 0;
    });
  }
  document.querySelectorAll('[data-habit-form]').forEach(function (form) {
    form.addEventListener('change', function () { sync(form); });
    sync(form);
  });

  // ---- WL-2: nudge the weigh-in by a tenth or a half.
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-nudge]');
    if (!b) return;
    e.preventDefault();
    var input = document.getElementById('w-val');
    var v = parseFloat((input.value || '0').replace(',', '.')) || 0;
    input.value = (Math.round((v + parseFloat(b.getAttribute('data-nudge'))) * 10) / 10).toFixed(1);
  });

  // ---- WL-3: the live workout logger.
  var live = document.querySelector('[data-live]');
  if (live) {
    var started = parseInt(live.getAttribute('data-started'), 10);
    var clock = live.querySelector('[data-elapsed]');
    function pad(n) { return (n < 10 ? '0' : '') + n; }
    function fmt(s) { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ':' + pad(s % 60); }
    // PT-1 - a workout logged afterwards has its length, not a clock.
    if (clock) setInterval(function () { clock.textContent = fmt((Date.now() - started) / 1000); }, 1000);
    // Keep the screen awake while training, where the phone allows it.
    var lock = null;
    function wake() { if (navigator.wakeLock) navigator.wakeLock.request('screen').then(function (l) { lock = l; }).catch(function () {}); }
    wake();
    document.addEventListener('visibilitychange', function () { if (document.visibilityState === 'visible') wake(); });

    var bar = document.querySelector('[data-rest-bar]');
    var rclock = bar.querySelector('[data-rest-clock]');
    var fill = bar.querySelector('[data-rest-fill]');
    var restEnd = 0, restTotal = 0, timer = null;
    function tick() {
      var left = (restEnd - Date.now()) / 1000;
      if (left <= 0) {
        clearInterval(timer); timer = null; bar.hidden = true;
        if (navigator.vibrate) navigator.vibrate([200, 100, 200]);
        return;
      }
      rclock.textContent = fmt(left);
      fill.style.width = (100 * (1 - left / restTotal)).toFixed(1) + '%';
    }
    function rest(seconds) {
      if (!seconds) return;
      restTotal = seconds; restEnd = Date.now() + seconds * 1000;
      bar.hidden = false; tick();
      if (!timer) timer = setInterval(tick, 250);
    }
    bar.addEventListener('click', function (e) {
      var a = e.target.closest('[data-rest-add]');
      if (a) { var d = parseInt(a.getAttribute('data-rest-add'), 10); restEnd += d * 1000; restTotal = Math.max(1, restTotal + d); tick(); }
      if (e.target.closest('[data-rest-skip]')) { restEnd = Date.now(); tick(); }
    });
    var rec = document.querySelector('[data-record]');
    function celebrate(text) {
      rec.querySelector('[data-record-text]').textContent = 'New record! ' + text;
      rec.hidden = false;
      setTimeout(function () { rec.hidden = true; }, 4500);
    }
    live.addEventListener('submit', function (e) {
      var f = e.target;
      if (!f.matches('[data-set]')) return;
      e.preventDefault();
      var flag = f.querySelector('input[name=done]');
      var nowDone = flag.value === '1';
      f.classList.toggle('is-done', nowDone);
      post(f).then(function (res) {
        f.classList.toggle('is-done', res.done);
        flag.value = res.done ? '0' : '1';
        f.querySelector('.w-tick').setAttribute('aria-pressed', String(res.done));
        if (res.done) {
          if (res.record) celebrate(res.record);
          rest(parseInt(f.getAttribute('data-rest'), 10) || res.rest);
        }
      }).catch(function () { f.classList.toggle('is-done', !nowDone); f.submit(); });
    });
  }

  // ---- CY-1, 30 Oct 2026 - the cycle log's pain number, and Print.
  var pain = document.querySelector('[data-pain]');
  var painOut = document.querySelector('[data-pain-out]');
  if (pain && painOut) {
    pain.addEventListener('input', function () { painOut.textContent = pain.value; });
  }
  document.addEventListener('click', function (e) {
    if (e.target.closest && e.target.closest('[data-print]')) window.print();
  });
  // CY-5, 17 Nov 2026 - an icon tile that is one of a kind (mood, sleep,
  // energy, discharge) clears when tapped again, so a wrong tap can be
  // undone. Without script the tiles still work as plain choices.
  var tiles = document.querySelector('[data-cy-tiles]');
  if (tiles) {
    var was = null;
    tiles.addEventListener('pointerdown', function (e) {
      var l = e.target.closest && e.target.closest('label.cy-tile');
      var r = l && l.querySelector('input[type=radio][data-untick]');
      was = r && r.checked ? r : null;
    });
    tiles.addEventListener('click', function (e) {
      var r = e.target.closest && e.target.closest('input[type=radio][data-untick]');
      if (r && r === was) { r.checked = false; was = null; }
    });
  }

  // ---- WL-4b, 30 Oct 2026 - turn on reminders on this phone. The phone
  // asks the person first; nothing is sent until they say yes.
  var pushBox = document.querySelector('[data-push]');
  var pushBtn = pushBox && pushBox.querySelector('[data-push-on]');
  if (pushBtn) {
    var say = function (t) { var el = pushBox.querySelector('[data-push-state]'); if (el) el.textContent = t; };
    var keyBytes = function (b64) {
      var pad = '='.repeat((4 - b64.length % 4) % 4);
      var raw = atob((b64 + pad).replace(/-/g, '+').replace(/_/g, '/'));
      var out = new Uint8Array(raw.length);
      for (var i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
      return out;
    };
    pushBtn.addEventListener('click', function () {
      if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) {
        say('This browser cannot show reminders. On iPhone, open Wellness from its home-screen icon.');
        return;
      }
      pushBtn.disabled = true;
      Notification.requestPermission().then(function (perm) {
        if (perm !== 'granted') {
          throw new Error('Reminders were not allowed. You can allow them in the phone\'s settings for this app.');
        }
        return navigator.serviceWorker.register('/wellness/app/sw.js', {scope: '/wellness/'}).then(function () {
          return navigator.serviceWorker.ready;
        });
      }).then(function (reg) {
        return reg.pushManager.getSubscription().then(function (old) {
          return old || reg.pushManager.subscribe({userVisibleOnly: true,
            applicationServerKey: keyBytes(pushBox.getAttribute('data-key'))});
        });
      }).then(function (sub) {
        var tok = document.querySelector('[name=csrfmiddlewaretoken]');
        return fetch(pushBox.getAttribute('data-subscribe'), {
          method: 'POST', credentials: 'same-origin',
          headers: {'Content-Type': 'application/json', 'X-CSRFToken': tok ? tok.value : ''},
          body: JSON.stringify({subscription: sub.toJSON()})
        });
      }).then(function (r) {
        if (!r.ok) throw new Error('Something went wrong saving this phone. Please try again.');
        say('Reminders are on for this phone.');
        window.location.reload();
      }).catch(function (err) {
        say(err && err.message ? err.message : 'Reminders could not be turned on.');
        pushBtn.disabled = false;
      });
    });
  }

  // ---- WL-6, 31 Oct 2026 - the ? slides the help sheet up over the
  // screen. Without <dialog> support the link opens the guide page.
  var sheet = document.querySelector('[data-help-sheet]');
  if (sheet && typeof sheet.showModal === 'function') {
    document.addEventListener('click', function (e) {
      var open = e.target.closest('[data-help-open]');
      if (open) {
        e.preventDefault();
        sheet.showModal();
        document.body.classList.add('w-sheet-on');
        return;
      }
      var outside = false;
      if (e.target === sheet) {
        var r = sheet.getBoundingClientRect();
        outside = e.clientY < r.top || e.clientY > r.bottom ||
                  e.clientX < r.left || e.clientX > r.right;
      }
      if (e.target.closest('[data-help-close]') || outside) {
        sheet.close();
        return;
      }
      var tab = e.target.closest('[data-help-tab]');
      if (tab && sheet.contains(tab)) {
        e.preventDefault();
        var which = tab.getAttribute('data-help-tab');
        sheet.querySelectorAll('[data-help-tab]').forEach(function (t) {
          var on = t === tab;
          t.classList.toggle('is-on', on);
          t.setAttribute('aria-selected', String(on));
        });
        sheet.querySelectorAll('[data-help-panel]').forEach(function (p) {
          p.hidden = p.getAttribute('data-help-panel') !== which;
        });
      }
    });
    sheet.addEventListener('close', function () {
      document.body.classList.remove('w-sheet-on');
    });
  }

  // ---- WL-7, 31 Oct 2026 - Calm: Breathe, Sit and Guided.
  // Everything runs here, on the phone: the circle, the bells (made with
  // Web Audio) and the voice (the phone's own speech synthesis - Demetri:
  // "use a female built in voice from the phone"). Nothing said or heard
  // leaves the phone; when a session ends only its length is sent, or
  // queued here until there is a connection.
  var calm = (function () {
    var KEY = 'wl.calm.';
    function load(k, d) {
      try { var v = localStorage.getItem(KEY + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; }
    }
    function keep(k, v) {
      try { localStorage.setItem(KEY + k, JSON.stringify(v)); } catch (e) { /* private window: forget it */ }
    }
    var synth = ('speechSynthesis' in window && 'SpeechSynthesisUtterance' in window) ? window.speechSynthesis : null;
    // Voice names differ by phone. These name the female voices the common
    // ones offer (Google's on Android, Apple's, Microsoft's); a male match
    // is passed over when a choice is being made for the person.
    var FEMALE = /female|woman|samantha|serena|karen|moira|tessa|fiona|victoria|zira|hazel|susan|libby|sonia|emma|kate|aria|jenny|amy|en-gb-x-gba|en-gb-x-gbc|en-gb-x-gbg|en-us-x-sfg|en-us-x-tpc|en-us-x-tpf|en-us-x-iob|en-us-x-iog|en-au-x-afa|en-au-x-afc/i;
    var MALE = /\bmale\b|daniel|\balex\b|fred|george|ryan|\bguy\b|david|\bmark\b|james|en-gb-x-gbb|en-gb-x-gbd|en-gb-x-rjs|en-us-x-iol|en-us-x-iom|en-us-x-tpd/i;
    function lang(v) { return (v.lang || '').replace('_', '-').toLowerCase(); }
    function english() {
      if (!synth) return [];
      var all = synth.getVoices() || [];
      var en = all.filter(function (v) { return /^en(-|$)/.test(lang(v)); });
      return en.length ? en : all;
    }
    function score(v) {
      var s = 0, id = v.name + ' ' + (v.voiceURI || '');
      if (FEMALE.test(id)) s += 10;
      if (MALE.test(id)) s -= 10;
      if (lang(v) === 'en-gb') s += 3;
      if (v.localService) s += 2;
      if (v['default']) s += 1;
      return s;
    }
    function voice() {
      var list = english(), want = load('voice', '');
      if (want) {
        for (var i = 0; i < list.length; i++) {
          if (list[i].voiceURI === want || list[i].name === want) return list[i];
        }
      }
      return list.slice().sort(function (a, b) { return score(b) - score(a); })[0] || null;
    }
    function label(v) {
      if (!v) return 'your phone\'s voice';
      return v.name.replace(/\s*\(.*?\)\s*/g, ' ').replace(/^(Google|Microsoft|Samsung)\s+/i, '').trim() || v.name;
    }
    var talk = 0;
    // RA36 - the recorded voice: one <audio>, reused line after line (a
    // phone lets it play on once a tap has started it).
    var player = ('Audio' in window) ? new Audio() : null;
    if (player) player.preload = 'auto';
    function hush() {
      talk++;
      if (synth) synth.cancel();
      if (player) { try { player.pause(); } catch (e) { /* fine */ } }
    }
    // Play one recorded line. Resolves when it has finished - or, if it
    // cannot be played, with false (the caller then reads it aloud).
    function play(url) {
      var me = ++talk;
      if (!player || !url) return Promise.resolve(false);
      return new Promise(function (done) {
        var over = false;
        function end(ok) { if (over) return; over = true; clearTimeout(guard); player.onended = player.onerror = null; done(ok); }
        // A clip is never longer than a minute: a stop-watch in case
        // 'ended' never comes.
        var guard = setTimeout(function () { end(true); }, 60000);
        player.onended = function () { end(true); };
        player.onerror = function () { end(false); };
        try {
          player.src = url;
          var p = player.play();
          if (p && p.catch) p.catch(function () { end(me === talk ? false : true); });
        } catch (e) { end(false); }
      });
    }
    // Inside the tap that starts a session: let the recorded voice play
    // later on phones that only allow sound a tap began.
    function wakePlayer(url) {
      if (!player || !url) return;
      try {
        player.muted = true;
        player.src = url;
        var p = player.play();
        var back = function () { try { player.pause(); } catch (e) { /* fine */ } player.muted = false; };
        if (p && p.then) p.then(back, back); else back();
      } catch (e) { player.muted = false; }
    }
    // One line, sentence by sentence: Android can cut a long utterance off.
    // Resolves when it has been said (or could not be).
    function say(text) {
      var me = ++talk;
      if (!synth) return Promise.resolve();
      var parts = String(text).match(/[^.?!]+[.?!]*/g) || [text];
      var v = voice(), rate = parseFloat(load('rate', 0.9)) || 0.9;
      return parts.reduce(function (p, part) {
        return p.then(function () {
          if (me !== talk) return null;
          return new Promise(function (done) {
            var u = new SpeechSynthesisUtterance(part.trim());
            if (v) { u.voice = v; u.lang = v.lang; } else { u.lang = 'en-GB'; }
            u.rate = rate;
            u.pitch = 1;
            // onend is not always sent on Android: a generous stop-watch.
            var guard = setTimeout(done, (part.split(/\s+/).length * 700) / rate + 2500);
            u.onend = u.onerror = function () { clearTimeout(guard); done(); };
            synth.speak(u);
          });
        });
      }, Promise.resolve());
    }
    // A singing-bowl bell, made here: a few partials that fade slowly.
    var audio = null;
    function wakeAudio() {
      var A = window.AudioContext || window.webkitAudioContext;
      if (!A) return;
      if (!audio) { try { audio = new A(); } catch (e) { audio = null; return; } }
      if (audio.state === 'suspended') audio.resume();
    }
    function bell() {
      if (!audio) return;
      var now = audio.currentTime;
      [[1, 0.32], [2.01, 0.12], [2.76, 0.1], [5.4, 0.04]].forEach(function (pt) {
        var o = audio.createOscillator(), g = audio.createGain();
        o.type = 'sine';
        o.frequency.value = 396 * pt[0];
        g.gain.setValueAtTime(0.0001, now);
        g.gain.exponentialRampToValueAtTime(pt[1], now + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, now + 7 / Math.sqrt(pt[0]));
        o.connect(g); g.connect(audio.destination);
        o.start(now); o.stop(now + 7.5);
      });
    }
    // Keep the screen on while a session runs.
    var lock = null, wanted = false;
    function stayAwake(on) {
      wanted = on;
      if (on && navigator.wakeLock && !lock) {
        navigator.wakeLock.request('screen').then(function (l) { lock = l; l.addEventListener('release', function () { lock = null; }); }).catch(function () {});
      } else if (!on && lock) { lock.release().catch(function () {}); lock = null; }
    }
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'visible' && wanted) stayAwake(true);
    });
    function buzz(ms) { if (navigator.vibrate) { try { navigator.vibrate(ms); } catch (e) { /* not allowed */ } } }
    function clock(s) { s = Math.max(0, Math.round(s)); var m = Math.floor(s / 60), r = s % 60; return m + ':' + (r < 10 ? '0' : '') + r; }
    function today() { var d = new Date(); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
    function token() { var t = document.querySelector('[name=csrfmiddlewaretoken]'); return t ? t.value : ''; }
    function send(url, item) {
      var data = new FormData();
      Object.keys(item).forEach(function (k) { data.set(k, item[k]); });
      data.set('csrfmiddlewaretoken', token());
      return fetch(url, {method: 'POST', body: data, credentials: 'same-origin',
                         headers: {'X-Requested-With': 'fetch'}})
        .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
    }
    // A session finished offline waits here, and goes when Calm next opens.
    function flush(url) {
      var q = load('queue', []);
      if (!q.length || !navigator.onLine) return;
      keep('queue', []);
      q.forEach(function (item) { send(url, item).catch(function () { var r = load('queue', []); r.push(item); keep('queue', r); }); });
    }
    return {load: load, keep: keep, synth: synth, english: english, voice: voice, label: label,
            say: say, play: play, wakePlayer: wakePlayer, player: player, hush: hush, bell: bell, wakeAudio: wakeAudio, stayAwake: stayAwake,
            buzz: buzz, clock: clock, today: today, send: send, flush: flush};
  })();

  // The voice: name it wherever it is shown; choose it on the Guided page.
  function nameVoice() {
    document.querySelectorAll('[data-voice-name]').forEach(function (el) {
      el.textContent = calm.synth ? calm.label(calm.voice()) : 'words on screen only';
    });
  }
  if (calm.synth) {
    nameVoice();
    if ('onvoiceschanged' in calm.synth) calm.synth.addEventListener('voiceschanged', function () { nameVoice(); fillVoices(); });
  } else { nameVoice(); }
  var vbox = document.querySelector('[data-voice-box]');
  function fillVoices() {
    if (!vbox) return;
    var sel = vbox.querySelector('[data-voice-select]');
    if (!calm.synth) {
      vbox.querySelector('[data-voice-none]').hidden = false;
      vbox.querySelector('[data-voice-pick]').hidden = true;
      vbox.querySelector('[data-voice-try]').hidden = true;
      return;
    }
    var want = calm.load('voice', '');
    sel.innerHTML = '';
    var auto = document.createElement('option');
    auto.value = '';
    auto.textContent = 'Automatic - a female English voice if the phone has one';
    sel.appendChild(auto);
    calm.english().forEach(function (v) {
      var o = document.createElement('option');
      o.value = v.voiceURI || v.name;
      o.textContent = v.name + ' (' + v.lang + ')';
      if (o.value === want) o.selected = true;
      sel.appendChild(o);
    });
  }
  if (vbox) {
    fillVoices();
    if (location.hash === '#voice') vbox.open = true;
    var rate = String(calm.load('rate', 0.9));
    vbox.querySelectorAll('[name=voice_rate]').forEach(function (r) { r.checked = (r.value === rate || (rate === '0.9' && r.value === '0.9')); });
    vbox.addEventListener('change', function (e) {
      if (e.target.matches('[data-voice-select]')) { calm.keep('voice', e.target.value); nameVoice(); }
      if (e.target.name === 'voice_rate') calm.keep('rate', parseFloat(e.target.value));
    });
    vbox.querySelector('[data-voice-try]').addEventListener('click', function () {
      calm.hush();
      calm.say('Hello. Let us take a slow breath together.');
    });
  }

  // RA37 - choose the recorded voice (kept in the person's profile), and
  // hear a sample of each.
  var vchoose = document.querySelector('[data-voice-choose]');
  if (vchoose) {
    vchoose.addEventListener('change', function (e) {
      if (e.target.name !== 'calm_voice') return;
      var saved = vchoose.querySelector('[data-voice-saved]');
      calm.send(vchoose.getAttribute('data-url'), {voice: e.target.value})
        .then(function () { if (saved) saved.hidden = false; })
        .catch(function () { if (saved) { saved.hidden = false; saved.textContent = 'Could not save - try again when online.'; } });
    });
    vchoose.addEventListener('click', function (e) {
      var b = e.target.closest('[data-voice-sample]');
      if (!b) return;
      calm.hush();
      calm.play(b.getAttribute('data-voice-sample'));
    });
  }

  // RA37 - on a practice's start screen: try another voice for this
  // session, or make it the default.
  var vpick = document.querySelector('[data-session-voice]');
  if (vpick) {
    var mk = document.querySelector('[data-make-default]');
    var said = document.querySelector('[data-default-saved]');
    var dflt = vpick.getAttribute('data-default');
    var shown = function () { if (mk) mk.hidden = (vpick.value === dflt); if (said) said.hidden = true; };
    vpick.addEventListener('change', shown);
    shown();
    if (mk) mk.addEventListener('click', function (e) {
      e.preventDefault();
      calm.send(mk.getAttribute('data-url'), {voice: vpick.value})
        .then(function () { dflt = vpick.value; vpick.setAttribute('data-default', dflt); mk.hidden = true; if (said) said.hidden = false; })
        .catch(function () { if (said) { said.hidden = false; said.textContent = 'Could not save - try again when online.'; } });
    });
  }

  // The running session.
  var run = document.querySelector('[data-calm-run]');
  var dataEl = document.getElementById('calm-data');
  var doneUrl = run ? run.getAttribute('data-done-url') : null;
  var weekBox = document.querySelector('[data-calm-week]');
  if (doneUrl) calm.flush(doneUrl);
  else if (weekBox) calm.flush('/wellness/calm/done/');
  if (run && dataEl) {
    var D = JSON.parse(dataEl.textContent);
    var setup = document.querySelector('[data-calm-setup]');
    var $ = function (s) { return run.querySelector(s); };
    var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (still) run.classList.add('w-still');

    // Remember the last choices on this phone.
    if (setup) {
      var saved = calm.load(D.kind, null);
      if (saved) {
        Object.keys(saved).forEach(function (k) {
          setup.querySelectorAll('[name="' + k + '"]').forEach(function (el) {
            if (el.type === 'checkbox') el.checked = !!saved[k];
            else el.checked = (el.value === String(saved[k]));
          });
        });
      }
    }
    function choices() {
      var c = {};
      if (!setup) return c;
      setup.querySelectorAll('input').forEach(function (el) {
        if (el.type === 'checkbox') c[el.name] = el.checked;
        else if (el.checked) c[el.name] = el.value;
      });
      return c;
    }

    var S = null;   // the session now running
    var loop = null;
    function now() { return Date.now() / 1000; }
    function gone() { return S ? S.banked + (S.since ? now() - S.since : 0) : 0; }
    function showTimes() {
      var g = gone(), left = Math.max(0, S.planned - g);
      $('[data-calm-gone]').textContent = calm.clock(g);
      $('[data-calm-left]').textContent = calm.clock(left) + ' left';
      $('[data-calm-bar]').style.width = Math.min(100, 100 * g / S.planned) + '%';
    }
    function voiceState() {
      var el = $('[data-calm-voice-state]');
      if (!el) return;
      if (D.kind === 'sit' || !S) { el.textContent = ''; return; }
      var can = calm.synth || (D.clips || []).some(Boolean);   // RA36 - or recorded
      var on = S && S.voice && can;
      el.innerHTML = on ? '<i></i><i></i><i></i> Voice on' : (can ? 'Voice off' : 'Words on screen');
      el.classList.toggle('is-on', !!on);
    }

    // --- Breathe
    function phaseAt(t) {
      var steps = S.pattern.steps, cyc = 0, i;
      for (i = 0; i < steps.length; i++) cyc += steps[i][1];
      var into = t % cyc, n = Math.floor(t / cyc);
      for (i = 0; i < steps.length; i++) {
        if (into < steps[i][1]) return {i: i, n: n, left: steps[i][1] - into, ph: steps[i][0], len: steps[i][1], cyc: cyc};
        into -= steps[i][1];
      }
      return {i: 0, n: n + 1, left: steps[0][1], ph: steps[0][0], len: steps[0][1], cyc: cyc};
    }
    var WORD = {'in': 'In', hold: 'Hold', out: 'Out'};
    function breatheTick() {
      var t = gone(), p = phaseAt(t), key = p.n + ':' + p.i;
      // Finish at the end of a whole breath once the time is up.
      if (t >= S.planned && p.i === 0 && key !== S.key) { finish(true); return; }
      if (key !== S.key) {
        S.key = key;
        var orb = $('[data-breath-orb]'), ring = $('[data-breath-ring]');
        $('[data-breath-word]').textContent = WORD[p.ph];
        var size = p.ph === 'in' ? 1 : (p.ph === 'out' ? 0.55 : null);
        if (size !== null) {
          orb.style.transitionDuration = p.left + 's';
          orb.style.transform = 'scale(' + size + ')';
          ring.style.transitionDuration = p.left + 's';
          ring.style.strokeDashoffset = p.ph === 'in' ? '0' : '100';
        }
        if (S.choices.buzz) calm.buzz(p.ph === 'hold' ? 15 : 35);
        if (S.choices.say) calm.say(WORD[p.ph]);
      }
      $('[data-breath-count]').textContent = Math.ceil(p.left);
      showTimes();
    }

    // --- Sit
    function sitTick() {
      var t = gone();
      if (!S.rang) { S.rang = true; calm.bell(); }
      if (t >= S.planned) { finish(true); return; }
      var b = S.choices.bell;
      var marks = b === 'half' ? [S.planned / 2] : (b === 'five' ? (function () { var m = [], x; for (x = 300; x < S.planned; x += 300) m.push(x); return m; })() : []);
      marks.forEach(function (m) { if (t >= m && S.bells.indexOf(m) === -1) { S.bells.push(m); calm.bell(); } });
      $('[data-sit-clock]').textContent = calm.clock(S.planned - t);
      $('[data-sit-line]').textContent = t < 20 ? 'Settle in. Rest with your breath.' : 'Resting with the breath. When you wander, come back.';
      showTimes();
    }

    // --- Guided: each line at its second, after a soft bell and a pause,
    // and never over the line before it.
    var LEAD = 5;
    function guidedTick() {
      var t = gone() - LEAD, lines = D.lines;
      if (!S.rang) { S.rang = true; calm.bell(); }
      var due = -1;
      for (var i = 0; i < lines.length; i++) if (t >= lines[i][0]) due = i;
      if (due > S.line && !S.talking) {
        S.line = S.line + 1;
        var words = lines[S.line][1];
        $('[data-guided-line]').textContent = words;
        var next = lines[S.line + 1];
        $('[data-guided-next]').textContent = next ? next[1].split(' ').slice(0, 6).join(' ') + '…' : '';
        // RA36 - the recorded line when there is one; the phone's voice
        // when there is not, or when it will not play.
        var clip = (D.clips || [])[S.line];
        if (S.voice && (clip || calm.synth)) {
          S.talking = true;
          var mine = S.id;
          var said = function () { if (S && S.id === mine) S.talking = false; };
          if (clip) {
            calm.play(clip).then(function (ok) {
              if (ok || !S || S.id !== mine || !S.since) { said(); return; }
              if (calm.synth) calm.say(words).then(said); else said();
            });
          } else {
            calm.say(words).then(said);
          }
        }
      }
      if (gone() >= S.planned && S.line >= lines.length - 1 && !S.talking) { finish(true); return; }
      showTimes();
    }

    var TICK = {breathe: breatheTick, sit: sitTick, guided: guidedTick};
    function begin() {
      var c = choices();
      if (setup) calm.keep(D.kind, c);
      calm.wakeAudio();
      // A first, silent word inside the tap: some phones only allow speech
      // that a tap began.
      if (calm.synth) { try { var u = new SpeechSynthesisUtterance(' '); u.volume = 0; calm.synth.speak(u); } catch (e) { /* fine */ } }
      // RA37 - the voice chosen for this session (the default, or another
      // just this once); 'phone' plays no recordings.
      var vsel = document.querySelector('[data-session-voice]');
      if (vsel && D.voices) D.clips = vsel.value === 'phone' ? [] : (D.voices[vsel.value] || []);
      // RA36 - and the recorded voice, for a Guided practice that has it.
      var firstClip = (D.clips || []).filter(Boolean)[0];
      if (firstClip) calm.wakePlayer(firstClip);
      var planned = D.kind === 'guided' ? D.seconds + LEAD
                  : parseInt(c.minutes || '2', 10) * 60;
      S = {id: Date.now(), choices: c, planned: planned, banked: 0, since: now(), key: null,
           line: -1, talking: false, rang: false, bells: [],
           voice: D.kind === 'guided' ? !calm.load('mute', false) : !!c.say};
      if (D.kind === 'breathe') {
        S.pattern = D.patterns.filter(function (p) { return p.key === c.pattern; })[0] || D.patterns[0];
        $('[data-calm-title]').textContent = S.pattern.name + ' · ' + S.pattern.words.toLowerCase();
        var orb = $('[data-breath-orb]'), ring = $('[data-breath-ring]');
        orb.style.transitionDuration = '0s'; orb.style.transform = 'scale(0.55)';
        ring.style.transitionDuration = '0s'; ring.style.strokeDashoffset = '100';
      } else if (D.kind === 'sit') {
        $('[data-calm-title]').textContent = 'Sit · ' + (planned / 60) + ' minutes';
      } else {
        $('[data-calm-title]').textContent = D.name;
        $('[data-guided-line]').textContent = 'Settle in…';
        $('[data-guided-next]').textContent = '';
        var mute = $('[data-calm-mute]');
        if (mute) { mute.setAttribute('aria-pressed', String(!S.voice)); mute.textContent = S.voice ? 'Words only' : 'Voice on'; mute.hidden = !calm.synth && !firstClip; }
      }
      $('[data-calm-pause]').textContent = 'Pause';
      $('[data-calm-stage]').hidden = false;
      $('[data-calm-done]').hidden = true;
      run.hidden = false;
      document.body.classList.add('w-calm-on');
      voiceState();
      calm.stayAwake(true);
      clearInterval(loop);
      loop = setInterval(function () { if (S && S.since) TICK[D.kind](); }, 200);
      TICK[D.kind]();
    }
    function pause() {
      if (!S) return;
      var btn = $('[data-calm-pause]');
      if (S.since) {
        S.banked += now() - S.since; S.since = 0;
        var cut = S.talking;
        calm.hush(); S.talking = false;
        // A line cut off part-way is said again on Carry on.
        if (D.kind === 'guided' && S.line >= 0 && cut) S.line -= 1;
        var orb = $('[data-breath-orb]');
        if (orb) { var tr = getComputedStyle(orb).transform; orb.style.transitionDuration = '0s'; orb.style.transform = tr; }
        btn.textContent = 'Carry on';
      } else {
        S.since = now(); S.key = null;
        btn.textContent = 'Pause';
      }
    }
    function finish(whole) {
      if (!S) return;
      clearInterval(loop);
      var secs = Math.round(Math.min(gone(), S.planned) - (D.kind === 'guided' ? LEAD : 0));
      if (whole) secs = Math.round(S.planned - (D.kind === 'guided' ? LEAD : 0));
      if (whole && D.kind !== 'breathe') calm.bell();
      calm.hush();
      calm.stayAwake(false);
      if (whole && S.choices.buzz) calm.buzz([40, 80, 40]);
      var mins = Math.floor(secs / 60);
      var pkey = S.pattern ? S.pattern.key : '';
      S = null;
      $('[data-calm-stage]').hidden = true;
      $('[data-calm-done]').hidden = false;
      voiceState();
      var title = $('[data-calm-done-title]'), line = $('[data-calm-done-line]');
      if (secs < 60) {
        title.textContent = 'A short pause';
        line.textContent = 'That counts too. Sessions under a minute are not added up.';
        return;
      }
      title.textContent = 'Done – ' + mins + ' minute' + (mins === 1 ? '' : 's');
      line.textContent = 'Well done for taking the time.';
      var item = {kind: D.kind, practice: D.kind === 'breathe' ? pkey : (D.key || ''),
                  seconds: secs, date: calm.today()};
      calm.send(doneUrl, item).then(function (r) {
        if (r.ticked) line.textContent = r.ticked + (r.ticked.indexOf(' and ') > -1 ? ' are' : ' is') + ' ticked for today.';
        else if (r.minutes_week) line.textContent = r.minutes_week + ' minute' + (r.minutes_week === 1 ? '' : 's') + ' of calm this week.';
      }).catch(function () {
        var q = calm.load('queue', []); q.push(item); calm.keep('queue', q);
        line.textContent = 'Saved on this phone - it will be added when you are back online.';
      });
    }
    run.addEventListener('click', function (e) {
      if (e.target.closest('[data-calm-pause]')) pause();
      else if (e.target.closest('[data-calm-end]')) {
        if (S) finish(false);
        else { run.hidden = true; document.body.classList.remove('w-calm-on'); }
      } else if (e.target.closest('[data-calm-again]')) begin();
      else if (e.target.closest('[data-calm-mute]') && S) {
        S.voice = !S.voice;
        calm.keep('mute', !S.voice);
        if (!S.voice) { calm.hush(); S.talking = false; }
        var m = e.target.closest('[data-calm-mute]');
        m.setAttribute('aria-pressed', String(!S.voice));
        m.textContent = S.voice ? 'Words only' : 'Voice on';
        voiceState();
      }
    });
    var go = document.querySelector('[data-calm-begin]');
    if (go) go.addEventListener('click', begin);
  }

  // ---- The installable app.
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('/wellness/app/sw.js', {scope: '/wellness/'}).catch(function () {});
    });
  }

  // ---- WL-15, 2 Nov 2026 - Add and Save let you know (Demetri, 19:36):
  // the button presses in, shows "Saving..." and cannot be tapped twice;
  // the next screen says "Saved" for two seconds. Registered last, so a
  // form another part of this file handles itself is left alone.
  var SAVED = [
    [/\/habits\/new\/$/, 'Habit added'], [/\/habits\/\d+\/edit\/$/, 'Habit saved'],
    [/\/habits\/\d+\/check\/$/, 'Saved'], [/\/journal\/(new|\d+\/edit)\/$/, 'Entry saved'],
    [/\/body\/weigh\/$/, 'Weigh-in saved'], [/\/body\/measure\/$/, 'Measurements saved'],
    [/\/body\/goal\/$/, 'Goal saved'], [/\/workouts\/kit\/$/, 'Equipment saved'],
    [/\/workouts\/routines\/(new|\d+)\/$/, 'Routine saved'], [/\/workouts\/\d+\/calories\/$/, 'Calories saved'],
    [/\/workouts\/exercises\/new\/$/, 'Exercise added'], [/\/cycle\/log\/$/, 'Day saved'],
    [/\/cycle\/settings\/$/, 'Cycle settings saved'], [/\/settings\/$/, 'Settings saved'],
    [/\/delete\/$/, 'Deleted']
  ];
  function savedWords(form, btn) {
    var path = (form.getAttribute('action') || location.pathname).split('?')[0];
    for (var i = 0; i < SAVED.length; i++) if (SAVED[i][0].test(path)) return SAVED[i][1];
    var t = (btn && btn.textContent || '').trim().toLowerCase();
    if (/^save|^done for today/.test(t)) return 'Saved';
    if (/^add|^\+ add/.test(t)) return 'Added';
    return '';
  }
  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (e.defaultPrevented || !form.closest('.w-wrap, main, body')) return;
    if ((form.getAttribute('method') || 'get').toLowerCase() !== 'post') return;
    // WL-19 - a download stays on the page: nothing to wait for.
    if (form.hasAttribute('data-download')) return;
    if (form.hasAttribute('data-confirm') && !window.confirm(form.getAttribute('data-confirm'))) {
      e.preventDefault(); return;
    }
    if (form.getAttribute('data-busy') === '1') { e.preventDefault(); return; }
    var btn = e.submitter || form.querySelector('button[type=submit], button:not([type])');
    form.setAttribute('data-busy', '1');
    if (btn && btn.classList.contains('w-btn')) {
      btn.classList.add('is-busy');
      btn.setAttribute('aria-busy', 'true');
      var words = (btn.textContent || '').trim();
      if (/^(save|add|done for today|start this habit)/i.test(words)) {
        btn.setAttribute('data-was', words);
        btn.textContent = 'Saving...';
      }
    }
    var say = savedWords(form, btn);
    try { if (say) sessionStorage.setItem('w-saved', say); else sessionStorage.removeItem('w-saved'); } catch (err) { /* fine */ }
  });
  // Back to a page whose button was left pressing: put it back.
  window.addEventListener('pageshow', function () {
    document.querySelectorAll('form[data-busy]').forEach(function (f) { f.removeAttribute('data-busy'); });
    document.querySelectorAll('.w-btn.is-busy').forEach(function (b) {
      b.classList.remove('is-busy'); b.removeAttribute('aria-busy');
      if (b.getAttribute('data-was')) b.textContent = b.getAttribute('data-was');
    });
  });
  // The next screen: "Saved", only if the form really went through (the
  // server answered with a redirect - a form with a mistake comes back
  // without one, and says nothing).
  (function () {
    var say = null;
    try { say = sessionStorage.getItem('w-saved'); sessionStorage.removeItem('w-saved'); } catch (e) { return; }
    if (!say) return;
    var nav = (performance.getEntriesByType && performance.getEntriesByType('navigation')[0]) || null;
    if (nav && !nav.redirectCount) return;
    var t = document.createElement('div');
    t.className = 'w-toast';
    t.setAttribute('role', 'status');
    t.setAttribute('aria-live', 'polite');
    t.textContent = say;
    document.body.appendChild(t);
    requestAnimationFrame(function () { t.classList.add('is-on'); });
    setTimeout(function () { t.classList.remove('is-on'); }, 2000);
    setTimeout(function () { if (t.parentNode) t.parentNode.removeChild(t); }, 2400);
  })();
  // ---- WL-18, 12 Nov 2026 - drag an exercise by its grip to put the
  // routine in order. The new order is saved at once, in the background;
  // the arrows still work for anyone who would rather tap.
  (function () {
    var list = document.querySelector('[data-routine-list]');
    if (!list) return;
    var form = list.closest('form');
    var field = list.querySelector('[data-routine-order]');
    function items() { return [].slice.call(list.querySelectorAll('[data-routine-item]')); }
    function order() { return items().map(function (i) { return i.getAttribute('data-pk'); }).join(','); }
    function toast(words) {
      var t = document.createElement('div');
      t.className = 'w-toast'; t.setAttribute('role', 'status'); t.setAttribute('aria-live', 'polite');
      t.textContent = words; document.body.appendChild(t);
      requestAnimationFrame(function () { t.classList.add('is-on'); });
      setTimeout(function () { t.classList.remove('is-on'); }, 1600);
      setTimeout(function () { if (t.parentNode) t.parentNode.removeChild(t); }, 2000);
    }
    list.addEventListener('pointerdown', function (ev) {
      var grip = ev.target.closest('[data-drag]');
      if (!grip || (ev.button !== undefined && ev.button !== 0)) return;
      var item = grip.closest('[data-routine-item]');
      var before = order();
      ev.preventDefault();
      // Listen on the document, not the grip: moving the exercise in the
      // page releases the grip's pointer capture.
      item.classList.add('is-dragging');
      function move(e) {
        var y = e.clientY;
        if (y < 70) window.scrollBy(0, -12);
        else if (y > window.innerHeight - 70) window.scrollBy(0, 12);
        var rest = items().filter(function (i) { return i !== item; });
        var target = null;
        for (var k = 0; k < rest.length; k++) {
          var r = rest[k].getBoundingClientRect();
          if (y < r.top + r.height / 2) { target = rest[k]; break; }
        }
        if (target) { if (item.nextElementSibling !== target) list.insertBefore(item, target); }
        else if (rest.length && rest[rest.length - 1].nextElementSibling !== item) {
          rest[rest.length - 1].after(item);
        }
      }
      function up() {
        document.removeEventListener('pointermove', move);
        document.removeEventListener('pointerup', up);
        document.removeEventListener('pointercancel', up);
        item.classList.remove('is-dragging');
        var now = order();
        if (now === before) return;
        field.value = now;
        // Not post(): this form has buttons named "action", which hide
        // form.action - so the address is read from the attribute.
        var data = new FormData(form);
        data.set('action', 'order'); data.set('order', now);
        fetch(form.getAttribute('action') || location.pathname, {
          method: 'POST', body: data, credentials: 'same-origin',
          headers: {'X-Requested-With': 'fetch'}
        }).then(function (r) {
          if (!r.ok) throw new Error('HTTP ' + r.status);
          return r.json();
        }).then(function () {
          toast('Order saved');
          if (navigator.vibrate) { try { navigator.vibrate(10); } catch (e) { /* fine */ } }
        }).catch(function () { toast('Not saved - tap Save routine'); });
      }
      document.addEventListener('pointermove', move);
      document.addEventListener('pointerup', up);
      document.addEventListener('pointercancel', up);
    });
  })();

  // ---- WL-18 - Journal search: tapping a mood or a tag searches at once.
  document.querySelectorAll('[data-search-now] input[type=radio]').forEach(function (r) {
    r.addEventListener('change', function () { if (r.form) r.form.submit(); });
  });
  // ---- WL-19, 12 Nov 2026 - a progress photo shows itself before Save.
  (function () {
    var input = document.querySelector('[data-photo-input]');
    if (!input) return;
    var img = document.querySelector('[data-photo-preview]');
    var label = document.querySelector('[data-photo-label]');
    // MS-1 - the camera, or the gallery: the same input, with or
    // without capture, so only one file is ever sent.
    var ways = document.querySelector('[data-photo-ways]');
    if (ways) {
      ways.hidden = false;
      if (label) label.textContent = 'Your photo shows here';
      var pick = input.closest('label');
      if (pick) pick.addEventListener('click', function (e) { if (e.target !== input) e.preventDefault(); });
      ways.querySelector('[data-photo-camera]').addEventListener('click', function () {
        input.setAttribute('capture', 'environment'); input.click();
      });
      ways.querySelector('[data-photo-gallery]').addEventListener('click', function () {
        input.removeAttribute('capture'); input.click();
      });
    }
    input.addEventListener('change', function () {
      var f = input.files && input.files[0];
      if (!f) return;
      if (label) label.textContent = 'Change the photo';
      if (img && /^image\/(jpeg|png|webp|gif)$/.test(f.type)) {
        img.src = URL.createObjectURL(f); img.hidden = false;
      } else if (img) { img.hidden = true; }
    });
  })();
})();
