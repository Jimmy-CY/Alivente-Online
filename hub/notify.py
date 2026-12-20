"""hub/notify.py - RA91, 20 Dec 2026. Every phone notification goes here.

    send_to_user(user, part, title, body, url, tag) -> how many phones took it

- A person with the Alivente app on any phone: each of those phones whose
  switch for `part` is on. Their old per-app subscriptions (Wellness,
  Study) are left alone, so nothing arrives twice.
- Otherwise: the old per-app phones, exactly as before RA91, until the
  person installs the app.

What a notification says is decided by each part (wellness/reminders.py,
study/reminders.py); this only decides which phones get it.
"""
from wellness import push as WP

# The parts that send phone notifications today, in the page's order:
# key, name, what they send. Travel, Celebrations, Passports and Recipes
# join as they gain notifications.
PARTS = [
    ('study', 'Study', 'auth.can_access_study_planner',
     'Before lectures and sessions; the morning note'),
    ('wellness', 'Wellness', 'auth.can_access_wellness',
     'Habit, workout and journal reminders'),
    # RA92, 20 Dec 2026
    ('passports', 'Passports', 'auth.can_access_passports',
     'When a document is due for renewal'),
    # RA94, 20 Dec 2026
    ('celebrations', 'Celebrations', 'auth.can_access_celebrations',
     'A week before, the day before and on the day'),
    # RB01, 20 Dec 2026
    ('recipes', 'Recipes', 'auth.can_access_recipes',
     'Tomorrow\u2019s meals and what to defrost, each evening'),
]
# How each part looks on the Notifications page: icon, colour.
LOOK = {'study': ('study', '#0F7480'), 'wellness': ('leaf', '#4E7A5E'),
        'passports': ('doc', '#2C4A7C'), 'celebrations': ('gift', '#9A2C66'),
        'recipes': ('book', '#A8492A')}
NAMES = {p[0]: p[1] for p in PARTS}


def parts_for(user):
    return [p for p in PARTS if user.has_perm(p[2])]


def old_devices(user, part):
    if part == 'wellness':
        from wellness.models import PushDevice
        return list(PushDevice.objects.filter(user=user))
    if part == 'study':
        from study.models import PushDevice
        return list(PushDevice.objects.filter(user=user))
    return []


def phones_for(user, part):
    from .models import AppDevice
    app = list(AppDevice.objects.filter(user=user))
    if app:
        return [d for d in app if d.wants(part)]
    return old_devices(user, part)


def send_to_user(user, part, title, body, url, tag=None):
    return sum(1 for d in phones_for(user, part)
               if WP.send(d, title, body, url, tag or part))


def starting_parts_off(user):
    """A phone's first switches follow how the person had each part
    before: a part with an old phone starts on, one without starts off.
    Someone with no old phones at all starts with everything on."""
    had = [k for k, _n, _p, _w in parts_for(user) if old_devices(user, k)]
    if not had:
        return []
    return [k for k, _n, _p, _w in parts_for(user) if k not in had]


def label_for(request):
    ua = request.META.get('HTTP_USER_AGENT', '')
    phone = ('iPhone' if 'iPhone' in ua else 'iPad' if 'iPad' in ua else
             'Samsung' if 'SM-' in ua or 'Samsung' in ua else
             'Pixel' if 'Pixel' in ua else
             'Android phone' if 'Android' in ua else 'Computer')
    browser = ('Edge' if 'Edg/' in ua else 'Chrome' if 'Chrome' in ua else
               'Firefox' if 'Firefox' in ua else
               'Safari' if 'Safari' in ua else '')
    return ('%s · %s' % (phone, browser)) if browser else phone
