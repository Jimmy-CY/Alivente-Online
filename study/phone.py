"""study/phone.py - RA86, 19 Dec 2026. The Study Planner on the phone.

An installable web app over the whole planner (scope /study/), as Wellness
and Travel are (Q25): its own icon, 30 days signed in on the phone
(wellness/session.py), pages kept on the phone for reading without a
signal (Q26 - changes need a connection), and reminders by web push with
the same two keys Wellness uses.

    app/manifest.webmanifest, app/sw.js, app/<icon>   - no sign-in needed
    phone/                                            - how to install it
    push/subscribe/, push/unsubscribe/, push/test/    - this phone's reminders
"""
import json
import os

from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from wellness import push as WP

from .models import PushDevice
from .views import study_view

SW_VERSION = 'ra86-1'
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')
ASSET_TYPES = {
    'icon-192.png': 'image/png',
    'icon-512.png': 'image/png',
    'icon-maskable-512.png': 'image/png',
    'apple-touch-icon.png': 'image/png',
    'badge-96.png': 'image/png',
}


def manifest(request):
    data = {
        'name': 'Alivente Study Planner',
        'short_name': 'Study',
        'description': 'Your lectures, deadlines and planned study.',
        'id': '/study/',
        'start_url': '/study/today/?source=app',
        'scope': '/study/',
        'display': 'standalone',
        'orientation': 'portrait',
        'background_color': '#F3F5F6',
        'theme_color': '#0F7480',
        'icons': [
            {'src': '/study/app/icon-192.png', 'sizes': '192x192',
             'type': 'image/png'},
            {'src': '/study/app/icon-512.png', 'sizes': '512x512',
             'type': 'image/png'},
            {'src': '/study/app/icon-maskable-512.png', 'sizes': '512x512',
             'type': 'image/png', 'purpose': 'maskable'},
        ],
        'shortcuts': [
            {'name': 'Add', 'url': '/study/add/?back=today'},
            {'name': 'Tasks', 'url': '/study/tasks/'},
            {'name': 'Week', 'url': '/study/week/'},
        ],
    }
    return HttpResponse(json.dumps(data),
                        content_type='application/manifest+json')


def service_worker(request):
    """Pages fresh when there is a signal; the last copy of each kept on
    the phone for when there is not (Today, the week, the month and Tasks
    fetched ahead each time the app opens). Signed out, the copies go.
    Reminders arrive here and open the page they name."""
    body = r"""// Alivente Study Planner service worker - RA86, 19 Dec 2026. Version %(v)s.
const SHELL = 'study-shell-%(v)s';
const PAGES = 'study-pages';
const FILES = ['/study/app/icon-192.png', '/study/app/badge-96.png'];
const AHEAD = ['/study/today/', '/study/week/', '/study/month/', '/study/tasks/'];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(SHELL).then(c => c.addAll(FILES)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(
    keys.filter(k => k.startsWith('study-shell-') && k !== SHELL).map(k => caches.delete(k))
  )).then(() => self.clients.claim()));
});
function keep(req, r) {
  if (r.redirected && r.url.indexOf('/login/') !== -1) {
    caches.delete(PAGES);            // signed out: nothing personal stays
    return r;
  }
  if (r.ok && !r.redirected) {
    const u = new URL(req.url);
    const copy = r.clone();
    caches.open(PAGES).then(c => c.put(u.pathname + u.search, copy));
  }
  return r;
}
self.addEventListener('message', e => {
  if (e.data === 'ahead') {
    AHEAD.forEach(u => fetch(u, {credentials: 'same-origin'}).then(r => keep(new Request(u), r)).catch(() => null));
  }
  if (e.data === 'forget') { caches.delete(PAGES); }
});
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (url.origin !== location.origin || e.request.method !== 'GET') return;
  if (url.pathname.startsWith('/study/app/')) {
    e.respondWith(caches.match(e.request).then(r => r || fetch(e.request)));
    return;
  }
  if (url.pathname.startsWith('/study/')) {
    e.respondWith(fetch(e.request).then(r => keep(e.request, r)).catch(() =>
      caches.open(PAGES).then(c => c.match(url.pathname + url.search).then(r =>
        r || c.match(url.pathname)).then(r => r || offline()))));
  }
});
function offline() {
  return new Response(
    '<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<body style="margin:0;font-family:system-ui,sans-serif;background:#F3F5F6;color:#1D2B31;' +
    'display:flex;align-items:center;justify-content:center;height:100vh;text-align:center;padding:24px">' +
    '<div><p style="font-size:22px;margin:0 0 8px">No signal</p>' +
    '<p style="color:#5B6B72;margin:0">This page has not been opened on this phone yet.</p>' +
    '<p style="margin:20px 0 0"><a href="/study/today/" style="color:#0F7480">Today works offline</a></p></div>',
    {headers: {'Content-Type': 'text/html; charset=utf-8'}});
}
self.addEventListener('push', e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (err) { d = {body: e.data ? e.data.text() : ''}; }
  e.waitUntil(self.registration.showNotification(d.title || 'Study Planner', {
    body: d.body || '', tag: d.tag || 'study', data: {url: d.url || '/study/today/'},
    icon: '/study/app/icon-192.png', badge: '/study/app/badge-96.png'}));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || '/study/today/';
  e.waitUntil(clients.matchAll({type: 'window', includeUncontrolled: true}).then(list => {
    for (const c of list) { if (c.url.indexOf('/study/') !== -1 && 'focus' in c) { c.navigate(url); return c.focus(); } }
    return clients.openWindow(url);
  }));
});
""" % {'v': SW_VERSION}
    resp = HttpResponse(body, content_type='application/javascript')
    resp['Service-Worker-Allowed'] = '/study/'
    resp['Cache-Control'] = 'no-cache'
    return resp


def asset(request, name):
    if name not in ASSET_TYPES:
        raise Http404
    path = os.path.join(ASSETS, name)
    if not os.path.isfile(path):
        raise Http404
    with open(path, 'rb') as f:
        resp = HttpResponse(f.read(), content_type=ASSET_TYPES[name])
    resp['Cache-Control'] = 'public, max-age=86400'
    return resp


@study_view
def phone_page(request):
    from travel.barcodes import svg
    return render(request, 'study/phone.html', {
        'qr': svg(request.build_absolute_uri('/study/today/'), 'qr',
                  'Scan to open the Study Planner on your phone'),
        'push_ready': WP.configured(),
        'push_key': WP.raw_key_words(WP.public_key()),
        'devices': PushDevice.objects.filter(user=request.user).count(),
    })


# ------------------------------------------------------------------ push
def _subscribe(user, sub, label=''):
    endpoint = (sub or {}).get('endpoint') or ''
    keys = (sub or {}).get('keys') or {}
    p256dh, auth = keys.get('p256dh') or '', keys.get('auth') or ''
    if not endpoint.startswith('https://') or not p256dh or not auth or \
            len(p256dh) > 255 or len(auth) > 64 or len(endpoint) > 2000:
        return None
    h = WP.endpoint_hash(endpoint)
    dev = PushDevice.objects.filter(endpoint_hash=h).first() or \
        PushDevice(endpoint_hash=h)
    dev.user = user                 # a phone handed on re-subscribes
    dev.endpoint, dev.p256dh, dev.auth = endpoint, p256dh, auth
    dev.label = (label or '')[:80]
    dev.failures = 0
    dev.save()
    return dev


@require_POST
@study_view
def push_subscribe(request):
    try:
        body = json.loads(request.body.decode() or '{}')
    except ValueError:
        body = {}
    dev = _subscribe(request.user, body.get('subscription'),
                     body.get('label', ''))
    return JsonResponse({'ok': dev is not None})


@require_POST
@study_view
def push_unsubscribe(request):
    try:
        body = json.loads(request.body.decode() or '{}')
    except ValueError:
        body = {}
    n = PushDevice.objects.filter(
        user=request.user,
        endpoint_hash=WP.endpoint_hash(body.get('endpoint') or '')).delete()[0]
    return JsonResponse({'ok': True, 'removed': n})


@require_POST
@study_view
def push_test(request):
    sent = send_to_user(request.user, 'Study Planner',
                        'Reminders are on for this phone.', '/study/today/',
                        'study-test')
    return JsonResponse({'ok': bool(sent), 'sent': sent})


def send_to_user(user, title, body, url='/study/today/', tag='study'):
    return sum(1 for d in list(PushDevice.objects.filter(user=user))
               if WP.send(d, title, body, url, tag))
