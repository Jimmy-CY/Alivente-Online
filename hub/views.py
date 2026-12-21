"""hub/views.py - RA90, 20 Dec 2026. The one Alivente app (Demetri, 20 Dec:
"On my mobile, I now have three apps... is there not a cleverer way?").

One installable app over the whole site: its manifest's scope is /, it
starts on /app/, and the home screen holds a tile for each part the person
has. Someone with one part goes straight into it.

    app/                       the home screen          (signed in)
    app/manifest.webmanifest   the app, with shortcuts  (no sign-in needed)
    app/sw.js                  the service worker       (no sign-in needed)
    app/a/<name>               icons                    (no sign-in needed)

The service worker looks after the phone parts' pages only (/app/,
/study/, /wellness/, /travel/m/): every other page of the site, the
property side above all, passes straight through it and is never kept on
the phone.
"""
import json
import os

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from . import parts as P

SW_VERSION = 'rb06-1'
SHELL = '#0F5F6B'
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')
ASSET_TYPES = {
    'icon-192.png': 'image/png',
    'icon-512.png': 'image/png',
    'icon-maskable-512.png': 'image/png',
    'apple-touch-icon.png': 'image/png',
    'badge-96.png': 'image/png',
}
APP_PATHS = ['/app/', '/study/', '/wellness/', '/travel/m/']


@login_required
def home(request):
    tiles = P.tiles(request.user)
    if len(tiles) == 1:
        return redirect(tiles[0]['url'])
    first = (request.user.first_name or request.user.username).strip()
    hour = timezone.localtime().hour
    hello = ('Good morning' if hour < 12 else
             'Good afternoon' if hour < 18 else 'Good evening')
    return render(request, 'hub/home.html', {
        'tiles': tiles, 'hello': hello, 'first': first,
        'today': timezone.localdate(), 'shell': SHELL,
    })


def manifest(request):
    data = {
        'name': 'Alivente',
        'short_name': 'Alivente',
        'description': 'Study, Wellness, Travel and more, in one app.',
        'id': '/app/',
        'start_url': '/app/?source=app',
        'scope': '/',
        'display': 'standalone',
        'orientation': 'portrait',
        'background_color': '#F3F4F6',
        'theme_color': SHELL,
        'icons': [
            {'src': '/app/a/icon-192.png', 'sizes': '192x192',
             'type': 'image/png'},
            {'src': '/app/a/icon-512.png', 'sizes': '512x512',
             'type': 'image/png'},
            {'src': '/app/a/icon-maskable-512.png', 'sizes': '512x512',
             'type': 'image/png', 'purpose': 'maskable'},
        ],
        # Long-press the icon: a shortcut to each part this person has (the
        # page asks for the manifest with its sign-in; signed out, none).
        'shortcuts': [{'name': p[1], 'short_name': p[1],
                       'url': p[3] + ('&' if '?' in p[3] else '?') +
                       'source=app'}
                      for p in P.parts_for(request.user)],
    }
    r = HttpResponse(json.dumps(data),
                     content_type='application/manifest+json')
    r['Cache-Control'] = 'no-cache'
    return r


SW = r"""/* Alivente - the one app's service worker. %(v)s */
const V = '%(v)s', PAGES = 'alv-pages-' + V, FILES = 'alv-files-' + V;
const APP = %(paths)s;
const FILE_PATHS = ['/app/a/', '/wellness/app/', '/travel/app/', '/study/app/', '/static/'];
const OFFLINE = '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Offline</title>'
  + '<body style="margin:0;font-family:system-ui,sans-serif;background:#F3F4F6;color:#1F2933;display:flex;align-items:center;justify-content:center;min-height:100vh;text-align:center;padding:24px">'
  + '<div><h1 style="font-size:22px;margin:0 0 8px">No signal</h1><p style="margin:0 0 16px;color:#5B6573">This page has not been opened on this phone yet.<br>Pages you have opened can be read without a signal.</p>'
  + '<a href="/app/" style="color:#0F5F6B;font-weight:600">Back to Alivente</a></div>';

// RA92 - a passport scan (and its number) is never kept on the phone.
const NEVER = ['/scan/', '/number/', '/passports/add/', '/replace/',   // RA93: the add form is always fresh
               '/investments/'];   // RB06: money figures are never kept on the phone
const inApp = (p) => APP.some((a) => p.startsWith(a));
const isFile = (p) => FILE_PATHS.some((a) => p.startsWith(a));

self.addEventListener('install', (e) => { self.skipWaiting(); });
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) =>
    k.startsWith('alv-') && k !== PAGES && k !== FILES).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
// RA91 - every part's notifications arrive here; a tap opens the right page.
self.addEventListener('push', (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (x) { d = {body: e.data ? e.data.text() : ''}; }
  e.waitUntil(self.registration.showNotification(d.title || 'Alivente', {
    body: d.body || '', tag: d.tag || 'alivente', data: {url: d.url || '/app/'},
    icon: '/app/a/icon-192.png', badge: '/app/a/badge-96.png'}));
});
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  const url = new URL((e.notification.data && e.notification.data.url) || '/app/', self.location.origin).href;
  e.waitUntil(self.clients.matchAll({type: 'window', includeUncontrolled: true}).then((cs) => {
    const mine = cs.find((c) => c.url.startsWith(self.location.origin));
    if (mine) { return mine.focus().then((c) => (c && c.navigate ? c.navigate(url) : null)).catch(() => self.clients.openWindow(url)); }
    return self.clients.openWindow(url);
  }));
});
self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (req.mode === 'navigate') {
    if (!inApp(url.pathname)) return;               // the rest of the site: untouched
    if (NEVER.some((n) => url.pathname.includes(n))) return;   // scans: never kept
    e.respondWith(fetch(req).then((res) => {
      if (res.ok && !res.redirected) {
        const copy = res.clone();
        caches.open(PAGES).then((c) => c.put(req, copy));
      }
      return res;
    }).catch(() => caches.match(req).then((hit) => hit ||
      new Response(OFFLINE, {headers: {'Content-Type': 'text/html; charset=utf-8'}}))));
    return;
  }
  if (isFile(url.pathname)) {                        // styles, scripts, icons
    e.respondWith(caches.open(FILES).then((c) => c.match(req).then((hit) => {
      const net = fetch(req).then((res) => { if (res.ok) c.put(req, res.clone()); return res; });
      return hit ? (net.catch(() => hit), hit) : net;
    })));
  }
});
"""


def service_worker(request):
    js = SW % {'v': SW_VERSION, 'paths': json.dumps(APP_PATHS)}
    r = HttpResponse(js, content_type='application/javascript')
    r['Service-Worker-Allowed'] = '/'
    r['Cache-Control'] = 'no-cache'
    return r


def asset(request, name):
    if name not in ASSET_TYPES:
        raise Http404()
    with open(os.path.join(ASSETS, name), 'rb') as fh:
        r = HttpResponse(fh.read(), content_type=ASSET_TYPES[name])
    r['Cache-Control'] = 'public, max-age=604800'
    return r


# ---------------------------------------------------------------- RA91
# One notification set-up (Demetri, 20 Dec): one "allow" per phone, a
# switch per part per phone, a tap opens the right part.
import json as _json

from django.views.decorators.http import require_POST
from django.http import JsonResponse

from wellness import push as WP

from . import notify as N
from .models import AppDevice


@login_required
def notifications(request):
    parts = [{'key': k, 'name': n, 'what': w, 'icon': N.LOOK[k][0],
              'colour': N.LOOK[k][1]} for k, n, _p, w in N.parts_for(request.user)]
    return render(request, 'hub/notifications.html', {
        'parts': parts, 'shell': SHELL,
        'ready': WP.configured(),
        'key': WP.raw_key_words(WP.public_key()),
        'phones': AppDevice.objects.filter(user=request.user),
        'tested': request.GET.get('tested'),
    })


def _body(request):
    try:
        return _json.loads(request.body or b'{}')
    except ValueError:
        return {}


def _mine(request, endpoint):
    return AppDevice.objects.filter(
        user=request.user,
        endpoint_hash=WP.endpoint_hash(endpoint or '')).first()


def _state(dev):
    return {'on': True, 'id': dev.pk, 'label': dev.label,
            'off': list(dev.parts_off or [])}


@login_required
@require_POST
def push_subscribe(request):
    sub = _body(request).get('subscription') or {}
    endpoint = sub.get('endpoint') or ''
    keys = sub.get('keys') or {}
    p256dh, auth = keys.get('p256dh') or '', keys.get('auth') or ''
    if not endpoint.startswith('https://') or not p256dh or not auth or \
            len(p256dh) > 255 or len(auth) > 64 or len(endpoint) > 2000:
        return JsonResponse({'ok': False}, status=400)
    h = WP.endpoint_hash(endpoint)
    dev = AppDevice.objects.filter(endpoint_hash=h).first()
    new = dev is None or dev.user_id != request.user.pk
    if dev is None:
        dev = AppDevice(endpoint_hash=h)
    dev.user = request.user
    dev.endpoint, dev.p256dh, dev.auth = endpoint, p256dh, auth
    dev.label = N.label_for(request)[:80]
    dev.failures = 0
    if new:
        dev.parts_off = N.starting_parts_off(request.user)
    dev.save()
    return JsonResponse({'ok': True, **_state(dev)})


@login_required
@require_POST
def push_state(request):
    dev = _mine(request, _body(request).get('endpoint'))
    return JsonResponse(_state(dev) if dev else {'on': False})


@login_required
@require_POST
def push_part(request):
    data = _body(request)
    dev = _mine(request, data.get('endpoint'))
    part = data.get('part')
    if dev is None or part not in N.NAMES:
        return JsonResponse({'ok': False}, status=400)
    off = [p for p in (dev.parts_off or []) if p != part]
    if not data.get('on'):
        off.append(part)
    dev.parts_off = sorted(set(off))
    dev.save(update_fields=['parts_off'])
    return JsonResponse({'ok': True, **_state(dev)})


@login_required
@require_POST
def push_forget(request):
    """Stop one phone - this one (by endpoint) or another (by id)."""
    data = _body(request) if request.content_type == 'application/json' \
        else request.POST
    qs = AppDevice.objects.filter(user=request.user)
    if data.get('device'):
        qs = qs.filter(pk=data.get('device'))
    else:
        qs = qs.filter(endpoint_hash=WP.endpoint_hash(
            data.get('endpoint') or ''))
    qs.delete()
    if request.content_type == 'application/json':
        return JsonResponse({'ok': True})
    return redirect('hub:notifications')


@login_required
@require_POST
def push_test(request):
    n = sum(1 for d in AppDevice.objects.filter(user=request.user)
            if WP.send(d, 'Alivente', 'Notifications work on this phone.',
                       '/app/notifications/', 'alivente-test'))
    return redirect('/app/notifications/?tested=%d' % n)
