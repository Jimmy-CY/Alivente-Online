"""hub/passport_reminders.py - RA92, 20 Dec 2026. Passport renewals on the
phone, through the Alivente app's notifications (switch: Passports).

Once a morning (08:00-10:00, the server's time zone, as the renewal emails
are), each person with Passports access gets one notification per document
of their workspace at each step it reaches: entering its own reminder
window (6, 9 or 12 months before), 60, 30 and 7 days before, and the day it
expires. Only the latest step a document has reached is ever sent, so the
first run sends one per document, not a backlog; each is sent once
(study.ReminderSent, keyed by the document, its expiry date and the step:
a renewed document with a new date starts again). Documents marked Applied
for renewal or Inactive are left alone. The renewal emails carry on as
before.
"""
import datetime as dt

from django.contrib.auth.models import User
from django.utils import timezone

STEPS = [(-10 ** 6, 'gone'), (7, 'd7'), (30, 'd30'), (60, 'd60')]


def step(left, window):
    if left < 0:
        return 'gone'
    for limit, name in STEPS[1:]:
        if left <= limit:
            return name
    return 'start' if left <= window else None


def words(r):
    d = r['d']
    when = d.expiry_date.strftime('%d %b %Y').lstrip('0')
    if r['left'] < 0:
        return '%s\u2019s %s expired on %s.' % (r['holder'], r['kind'].lower(), when)
    if r['left'] == 0:
        return '%s\u2019s %s expires today.' % (r['holder'], r['kind'].lower())
    return '%s\u2019s %s expires on %s \u2013 in %d day%s.' % (
        r['holder'], r['kind'].lower(), when, r['left'],
        '' if r['left'] == 1 else 's')


def run(now=None, dry_run=False, write=print, push_ok=True):
    from study.models import ReminderSent
    from . import notify as N
    from . import passports as PS
    now = timezone.localtime(now or timezone.now())
    if not (dt.time(8, 0) <= now.time() < dt.time(10, 0)):
        return 0
    today = now.date()
    sent = 0
    for user in User.objects.filter(is_active=True):
        if not user.has_perm(PS.VIEW):
            continue
        for r in PS.needing(user, today):
            if r['d'].status != 'active':
                continue
            s = step(r['left'], PS.window(r['d']))
            if not s:
                continue
            key = 'pass:%d:%s:%s' % (r['d'].pk, r['d'].expiry_date.isoformat(), s)
            if ReminderSent.objects.filter(user=user, key=key).exists():
                continue
            if dry_run:
                write('Passports: would tell %s - %s' % (user.username, words(r)))
                continue
            if not push_ok:
                continue
            if N.send_to_user(user, 'passports', 'Passports', words(r),
                              '/app/passports/%d/' % r['d'].pk,
                              'pass-%d' % r['d'].pk):
                sent += 1
            # Marked even when no phone took it: it is a reminder for today,
            # not one to repeat every quarter of an hour.
            ReminderSent.objects.get_or_create(user=user, key=key)
    return sent
