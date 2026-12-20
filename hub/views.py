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

SW_VERSION = 'ra90-1'
SHELL = '#0F5F6B'
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')
ASSET_TYPES = {
    'icon-192.png': 'image/png',
    'icon-512.png': 'image/png',
    'icon-maskable-512.png': 'image/png',
    'apple-touch-icon.png': 'image/png',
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

const inApp = (p) => APP.some((a) => p.startsWith(a));
const isFile = (p) => FILE_PATHS.some((a) => p.startsWith(a));

self.addEventListener('install', (e) => { self.skipWaiting(); });
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) =>
    k.startsWith('alv-') && k !== PAGES && k !== FILES).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (req.mode === 'navigate') {
    if (!inApp(url.pathname)) return;               // the rest of the site: untouched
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
