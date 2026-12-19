"""study/reminders.py - RA86, 19 Dec 2026. Phone reminders and the
Sunday-evening email (spec: "Access, reminders, celebration and
motivation").

Run every 15 minutes from the Wellness reminders job (no new Railway
service): wellness_reminders calls run() first, guarded. Also on its own:

    python manage.py study_reminders [--dry-run]

What is sent, each at most once (ReminderSent keys):
  * before each lecture, exam or planned session, by the person's
    "Remind me before" (off = none);
  * a morning note (07:30-10:00 on their clock): deadlines today, tasks due
    within 3 days not yet planned, and sessions from earlier not ticked;
  * the Sunday-evening email (18:00-23:00 Sunday) for those who turned it
    on: next week's items and deadlines, and last week's hours.
Every time is the person's own (StudyProfile.time_zone, R37). Nothing
personal is logged.
"""
import datetime as dt
import logging

from . import calendar as C
from . import planner as P
from .models import ReminderSent, Session, StudyProfile, Task

logger = logging.getLogger(__name__)
MORNING = (dt.time(7, 30), dt.time(10, 0))
SUNDAY = (dt.time(18, 0), dt.time(23, 0))
STEP = dt.timedelta(minutes=15)


def _hm(m):
    h, r = divmod(int(m), 60)
    return ('%d h' % h + (' %02d' % r if r else '')) if h else '%d min' % r


def _sent(user, key):
    return ReminderSent.objects.filter(user=user, key=key).exists()


def _mark(user, key):
    ReminderSent.objects.get_or_create(user=user, key=key)


def before_items(user, prof, now):
    """Lectures, exams and planned sessions whose reminder time has come in
    the last quarter of an hour (or is due now)."""
    if not prof.remind_before_min:
        return []
    ahead = dt.timedelta(minutes=prof.remind_before_min)
    tz = now.tzinfo
    out = []
    for o in C.occurrences(user, now.date(), (now + ahead + STEP).date(), tz):
        due = o.start - ahead
        if due <= now < o.start and now - due < STEP + STEP:
            out.append(('b:f:%d:%s' % (o.activity.pk, o.key or
                                       o.start.strftime('%Y%m%d%H%M')),
                        o.title, 'Starts at %s%s.' % (
                            o.start.strftime('%H:%M'),
                            (' - ' + o.location) if o.location else ''),
                        '/study/today/'))
    for s in Session.objects.filter(
            task__user=user, status='planned', proposal__isnull=True,
            start__gt=now - STEP, start__lte=now + ahead + STEP
    ).select_related('task'):
        st = s.start.astimezone(tz)
        due = st - ahead
        if due <= now < st and now - due < STEP + STEP:
            out.append(('b:s:%d:%s' % (s.pk, st.strftime('%Y%m%d%H%M')),
                        s.task.title, 'Study session at %s - %s of work.' % (
                            st.strftime('%H:%M'), _hm(s.minutes)),
                        '/study/task/%d/' % s.task_id))
    return out


def morning_note(user, prof, now):
    """One note for the morning, or None."""
    today = now.date()
    tz = now.tzinfo
    lines = []
    for o in C.occurrences(user, today, today, tz):
        if o.is_deadline:
            lines.append('%s at %s' % (o.title, o.start.strftime('%H:%M')))
    for t in Task.objects.filter(user=user, complete_by=today).exclude(
            status='done'):
        lines.append('%s is due today' % t.title)
    from .planning import left_to_place
    soon = [t for t in Task.objects.filter(
        user=user, complete_by__gte=today,
        complete_by__lte=today + dt.timedelta(days=3)).exclude(status='done')
        if left_to_place(t) > 0]
    if soon:
        lines.append('%d task%s due soon %s not planned - Plan my week' % (
            len(soon), '' if len(soon) == 1 else 's',
            'is' if len(soon) == 1 else 'are'))
    today0 = dt.datetime.combine(today, dt.time(0)).replace(tzinfo=tz)
    late = Session.objects.filter(task__user=user, status='planned',
                                  proposal__isnull=True,
                                  start__lt=today0).exclude(
                                      task__status='done').count()
    if late:
        lines.append('%d session%s from earlier to tick' % (
            late, '' if late == 1 else 's'))
    if not lines:
        return None
    return ('Good morning', '; '.join(lines) + '.',
            '/study/check/' if late else '/study/today/')


def sunday_email(user, prof, now):
    """(subject, text, html) for the coming week, or None."""
    tz = now.tzinfo
    monday = now.date() + dt.timedelta(days=1)
    sunday = monday + dt.timedelta(days=6)
    items = C.items(user, monday, sunday, tz, prof=prof)
    last_mon = monday - dt.timedelta(days=7)
    done = sum(s.minutes_logged or 0 for s in Session.objects.filter(
        task__user=user, status__in=('done', 'short'),
        start__gte=dt.datetime.combine(last_mon, dt.time(0)).replace(
            tzinfo=tz),
        start__lt=dt.datetime.combine(monday, dt.time(0)).replace(
            tzinfo=tz)))
    days = C.by_day(items, monday, sunday)
    text = ['Your week ahead, %s - %s' % (monday.strftime('%d %b'),
                                           sunday.strftime('%d %b')), '']
    html = ['<div style="font-family:Arial,sans-serif;color:#21343c;'
            'max-width:560px"><h2 style="margin:0 0 4px">Your week ahead'
            '</h2><p style="margin:0 0 14px;color:#5b6b73">%s &ndash; %s'
            '</p>' % (monday.strftime('%d %b'), sunday.strftime('%d %b'))]
    # RA87 - tasks finished last week and the streak (Q46).
    from . import motivation as MOT
    a = dt.datetime.combine(last_mon, dt.time(0)).replace(tzinfo=tz)
    b = dt.datetime.combine(monday, dt.time(0)).replace(tzinfo=tz)
    finished = Task.objects.filter(user=user, status='done', done_at__gte=a,
                                   done_at__lt=b).count()
    n = MOT.streak(user, prof, tz, now.date())
    bits = []
    if done:
        bits.append('you studied %s' % _hm(done))
    if finished:
        bits.append('finished %d task%s' % (finished,
                                             '' if finished == 1 else 's'))
    if bits:
        line = 'Last week ' + ' and '.join(bits) + '. Well done.'
        text.append(line)
        html.append('<p>%s</p>' % line.replace(
            _hm(done), '<b>%s</b>' % _hm(done), 1) if done else
            '<p>%s</p>' % line)
    if n >= 2:
        text.append('Your study streak: %d days in a row.' % n)
        html.append('<p>Your study streak: <b>%d days in a row</b>.</p>' % n)
    for d, its in days.items():
        if not its:
            continue
        text.append(d.strftime('%A %d %B'))
        html.append('<h3 style="margin:14px 0 4px;font-size:15px">%s</h3>'
                    '<ul style="margin:0;padding-left:18px">'
                    % d.strftime('%A %d %B'))
        for o in its:
            when = 'Due' if o.all_day else o.start.strftime('%H:%M')
            label = (' (%s)' % o.label) if getattr(o, 'label', '') and \
                o.kind == 'session' else ''
            text.append('  %s  %s%s' % (when, o.title, label))
            html.append('<li>%s &ndash; %s%s%s</li>' % (
                when, '<b>' if o.is_deadline else '', o.title + label,
                '</b>' if o.is_deadline else ''))
        html.append('</ul>')
    if len(text) <= 3:
        text.append('Nothing in the calendar yet.')
        html.append('<p>Nothing in the calendar yet.</p>')
    text += ['', 'You get this because the Sunday summary is on in the '
             'Study Planner settings.']
    html.append('<p style="margin:18px 0 0;font-size:12px;color:#5b6b73">'
                'You get this because the Sunday summary is on in the Study '
                'Planner settings. Turn it off there any time.</p></div>')
    return ('Your study week ahead', '\n'.join(text), ''.join(html))


def run(now_utc, dry_run=False, write=print, push_ok=True):
    """One pass for everybody with Study Planner. Returns (pushed, emailed)."""
    from .phone import send_to_user
    pushed = emailed = 0
    profs = StudyProfile.objects.select_related('user').filter(
        user__is_active=True)
    for prof in profs:
        user = prof.user
        if not user.has_perm('auth.can_access_study_planner'):
            continue
        tz = C.zone(prof.time_zone)
        now = now_utc.astimezone(tz)
        todo = []
        if push_ok and user.study_push_devices.exists():
            todo += before_items(user, prof, now)
            if MORNING[0] <= now.time() < MORNING[1]:
                key = 'm:%s' % now.date().isoformat()
                if not _sent(user, key):
                    note = morning_note(user, prof, now)
                    if note:
                        todo.append((key,) + note)
                    else:
                        _mark(user, key)
        for key, title, body, url in todo:
            if _sent(user, key):
                continue
            if dry_run:
                write('DRY RUN: study reminder for user %s (%s)'
                      % (user.pk, key.split(':')[0]))
                continue
            if send_to_user(user, title, body, url, tag=key[:60]):
                pushed += 1
            _mark(user, key)            # once, reached or not
        if prof.sunday_email_on and user.email and now.weekday() == 6 and \
                SUNDAY[0] <= now.time() < SUNDAY[1]:
            key = 'sun:%s' % now.date().isoformat()
            if not _sent(user, key):
                mail = sunday_email(user, prof, now)
                if dry_run:
                    write('DRY RUN: Sunday email for user %s' % user.pk)
                elif mail:
                    from wellness.weekly import send
                    if send(user.email, *mail):
                        emailed += 1
                    _mark(user, key)
    return pushed, emailed
