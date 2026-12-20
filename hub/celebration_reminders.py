"""hub/celebration_reminders.py - RA94, 20 Dec 2026. Celebrations on the
phone, through the Alivente app's notifications (switch: Celebrations).

Once a morning (08:00-10:00, the server's time zone), for each day a week
away, a day away and today, as that day's own boxes say (Notify 1 week
before / 1 day before / same day). It goes to the household members the
day is relevant to who sign in and have Celebrations access - the same
people the emails go to, with the phone switch deciding instead of the
email subscription. Each line says where that person's own gift stands
(gifts are private). Sent once per day, step and person
(study.ReminderSent). The same-day email carries on as before.
"""
import datetime as dt

from django.utils import timezone

STEPS = {7: ('week', 'notify_one_week'), 1: ('day', 'notify_one_day'),
         0: ('today', 'notify_same_day')}


def words(name, e, when, left, gift):
    from . import celebrations as CS
    kind = CS.KIND.get(e.event_type, 'Celebration').lower()
    extra = CS.what_day(e, when).partition(' \u00b7 ')[2]
    extra = (' (%s)' % extra) if extra else ''
    if left == 0:
        line = 'Today: %s\u2019s %s%s.' % (name, kind, extra)
    elif left == 1:
        line = '%s\u2019s %s%s is tomorrow.' % (name, kind, extra)
    else:
        line = '%s\u2019s %s%s is in a week \u2013 %s %d %s.' % (
            name, kind, extra, when.strftime('%a'), when.day, when.strftime('%b'))
    if gift == 'Gift idea':
        line += ' You have a gift idea.'
    elif gift == 'No gift yet' and left > 0:
        line += ' No gift yet.'
    return line


def run(now=None, dry_run=False, write=print, push_ok=True):
    from pages.models import CelebrationEvent, Gift
    from study.models import ReminderSent
    from . import celebrations as CS
    from . import notify as N
    now = timezone.localtime(now or timezone.now())
    if not (dt.time(8, 0) <= now.time() < dt.time(10, 0)):
        return 0
    today = now.date()
    sent = 0
    events = CelebrationEvent.objects.select_related('contact').prefetch_related(
        'relevant_to__user')
    for e in events:
        when = e.get_next_occurrence()
        if not when:
            continue
        left = (when - today).days
        if left not in STEPS:
            continue
        step, box = STEPS[left]
        if not getattr(e, box, True):
            continue
        for m in e.relevant_to.all():
            u = m.user
            if not (m.is_active and u and u.is_active and u.has_perm(CS.VIEW)):
                continue
            key = 'cel:%d:%s:%s' % (e.pk, when.isoformat(), step)
            if ReminderSent.objects.filter(user=u, key=key).exists():
                continue
            gifts = list(Gift.objects.filter(owner=u, contact=e.contact))
            gift = CS.gift_state(gifts, e, when, left)[0]
            text = words(e.contact.name, e, when, left, gift)
            if dry_run:
                write('Celebrations: would tell %s - %s' % (u.username, text))
                continue
            if not push_ok:
                continue
            if N.send_to_user(u, 'celebrations', 'Celebrations', text,
                              '/app/celebrations/%d/' % e.contact_id,
                              'cel-%d' % e.pk):
                sent += 1
            ReminderSent.objects.get_or_create(user=u, key=key)
    return sent
