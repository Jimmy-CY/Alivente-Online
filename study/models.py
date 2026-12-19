"""study/models.py - RA81, 19 Dec 2026. The Study Planner's tables.

ONE PERSON, ONE PLANNER. Every row hangs off one login, directly or through
its profile, and every view looks rows up through request.user - a
superuser too. The administrator can read the tables in the database
(R17); in the app nobody sees anyone else's planner (R16).

TWO KINDS OF THING ON THE CALENDAR (R19):
    Activity - FIXED. A lecture, a seminar, an exam, the gym: a set time
               the planner works around. Deadlines are Activities too.
    Task     - PLANNABLE. Work with a time needed and a complete-by date
               but no time of its own; the planner places its Sessions.
Which one a new item becomes is decided by its ActivityType's kind (R40).
Changing a type's kind later leaves the items already made as they are:
an Activity stays fixed and a Task stays plannable, because which table a
row sits in IS its kind.

TIMES. Activity.start and Session.start are aware datetimes, stored in
UTC; StudyProfile.time_zone (the device's zone, R37) turns them back into
the wall-clock time the user sees. The windows in DayAllowance are wall-
clock times in that zone.

The tables after the settings ones arrive empty in RA81 and are used from
RA82 (Activity), RA83 (Task, Session, Proposal) and RA86 (Badge).
"""
import datetime as dt

from django.conf import settings
from django.db import models

USER = settings.AUTH_USER_MODEL

# The colours an item type or a course can take: the house's chart series,
# so the calendar stays on the tokens (--alv-series-1 .. -8).
COLOURS = [(1, 'Orange'), (2, 'Teal'), (3, 'Amber'), (4, 'Pink'),
           (5, 'Green'), (6, 'Indigo'), (7, 'Red'), (8, 'Blue')]

KIND_FIXED = 'fixed'
KIND_PLAN = 'plan'
KINDS = [(KIND_FIXED, 'Fixed'), (KIND_PLAN, 'Plannable')]

# RA84, 19 Dec 2026 - Demetri: "Should we give the user an option to say
# complete as soon as possible, or spread across multiple days?" A default
# in Settings, and each task may choose otherwise.
SPREAD, ASAP = 'spread', 'asap'
PLAN_STYLES = [(SPREAD, 'Spread over the days'),
               (ASAP, 'As soon as possible')]

# The icons a type can take (Font Awesome 5, as the rest of Alivente).
ICONS = [
    ('fa-chalkboard-teacher', 'Lecture'),
    ('fa-users', 'Group'),
    ('fa-file-alt', 'Document'),
    ('fa-project-diagram', 'Project'),
    ('fa-clipboard-check', 'Check'),
    ('fa-graduation-cap', 'Cap'),
    ('fa-running', 'Exercise'),
    ('fa-flask', 'Lab'),
    ('fa-book', 'Book'),
    ('fa-laptop', 'Laptop'),
    ('fa-microscope', 'Microscope'),
    ('fa-music', 'Music'),
    ('fa-briefcase', 'Work'),
    ('fa-star', 'Star'),
]

# R6 - the starting types. (code, name, kind, colour, icon, has_deadline)
BUILT_IN_TYPES = [
    ('lecture', 'Lecture', KIND_FIXED, 8, 'fa-chalkboard-teacher', False),
    ('seminar', 'Seminar', KIND_FIXED, 2, 'fa-users', False),
    ('assignment', 'Assignment', KIND_PLAN, 3, 'fa-file-alt', True),
    ('project', 'Project', KIND_PLAN, 1, 'fa-project-diagram', True),
    ('assessment', 'Assessment', KIND_PLAN, 4, 'fa-clipboard-check', True),
    ('exam', 'Exam', KIND_FIXED, 7, 'fa-graduation-cap', True),
    ('exercise', 'Exercise', KIND_FIXED, 6, 'fa-running', False),
]

# R22/R39 - the week a new profile starts with. (weekday, on, start, end)
# Study time starts as Whole (None): the full window.
DEFAULT_WEEK = [
    (0, True, dt.time(9), dt.time(18)),
    (1, True, dt.time(9), dt.time(18)),
    (2, True, dt.time(9), dt.time(18)),
    (3, True, dt.time(9), dt.time(18)),
    (4, True, dt.time(9), dt.time(18)),
    (5, True, dt.time(10), dt.time(13)),
    (6, False, dt.time(10), dt.time(13)),
]
WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday',
            'Saturday', 'Sunday']


class StudyProfile(models.Model):
    """One per person, made on their first visit, with the defaults the
    spec gives (19 Dec): 15 min between activities, 30 min after every hour
    of work, 30 min shortest session, finish 1 day early."""
    user = models.OneToOneField(USER, on_delete=models.CASCADE,
                                related_name='study_profile')
    time_zone = models.CharField(max_length=64, default='Europe/London')
    break_between_min = models.PositiveSmallIntegerField(default=15)
    long_break_min = models.PositiveSmallIntegerField(default=30)
    long_break_every_min = models.PositiveSmallIntegerField(default=60)
    shortest_session_min = models.PositiveSmallIntegerField(default=30)
    finish_early_days = models.PositiveSmallIntegerField(default=1)
    remind_before_min = models.PositiveSmallIntegerField(default=15)
    sound_on = models.BooleanField(default=True)
    sunday_email_on = models.BooleanField(default=False)
    plan_style = models.CharField(max_length=6, choices=PLAN_STYLES,
                                  default=SPREAD)
    streak_days = models.PositiveIntegerField(default=0)
    best_streak = models.PositiveIntegerField(default=0)
    last_active_date = models.DateField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return 'Study Planner - %s' % self.user

    @classmethod
    def for_user(cls, user):
        """The person's profile, made with its week and its starting types
        the first time it is asked for."""
        prof, made = cls.objects.get_or_create(user=user)
        if made or not prof.days.exists():
            for wd, on, a, b in DEFAULT_WEEK:
                DayAllowance.objects.get_or_create(
                    profile=prof, weekday=wd,
                    defaults={'is_on': on, 'window_start': a,
                              'window_end': b})
        if not ActivityType.objects.filter(user=user).exists():
            for i, (code, name, kind, col, icon, dl) in \
                    enumerate(BUILT_IN_TYPES):
                ActivityType.objects.create(
                    user=user, builtin_code=code, name=name, kind=kind,
                    colour=col, icon=icon, has_deadline=dl, order=i)
        return prof

    def week(self):
        return list(self.days.order_by('weekday'))


class DayAllowance(models.Model):
    """R22, R39 - per weekday: whether study can be planned at all, the
    window it goes in, and the most study to plan that day (None = Whole,
    the full window). Fixed items are not held to the window."""
    profile = models.ForeignKey(StudyProfile, on_delete=models.CASCADE,
                                related_name='days')
    weekday = models.PositiveSmallIntegerField()        # 0 = Monday
    is_on = models.BooleanField(default=True)
    window_start = models.TimeField(default=dt.time(9))
    window_end = models.TimeField(default=dt.time(18))
    study_minutes = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        unique_together = [('profile', 'weekday')]
        ordering = ['weekday']

    @property
    def name(self):
        return WEEKDAYS[self.weekday]

    @property
    def window_minutes(self):
        a = self.window_start.hour * 60 + self.window_start.minute
        b = self.window_end.hour * 60 + self.window_end.minute
        return max(0, b - a)

    @property
    def usable_minutes(self):
        """What the planner may place that day: nothing on a day off, else
        the smaller of the window and the study-time cap."""
        if not self.is_on:
            return 0
        if self.study_minutes is None:
            return self.window_minutes
        return min(self.window_minutes, self.study_minutes)


class DayOff(models.Model):
    """A date, or a run of dates (RA82: "block off a range of days, e.g.
    Xmas" - Demetri, 19 Dec), with no study planned, beyond the weekday
    switches. end_date empty = the one day."""
    profile = models.ForeignKey(StudyProfile, on_delete=models.CASCADE,
                                related_name='days_off')
    date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=80, blank=True)

    class Meta:
        unique_together = [('profile', 'date')]
        ordering = ['date']

    @property
    def last(self):
        return self.end_date or self.date

    @property
    def days(self):
        return (self.last - self.date).days + 1


def days_off(profile, first, last):
    """{date: note} for the dates in first..last that are days off."""
    out = {}
    for off in profile.days_off.filter(date__lte=last):
        d = max(first, off.date)
        while d <= min(last, off.last):
            out[d] = off.note
            d += dt.timedelta(days=1)
    return out


class ActivityType(models.Model):
    """R6, R7, R19, R40. Every person has their own copy of the starting
    types (builtin_code set) so renaming, recolouring, hiding or switching
    one between fixed and plannable is an ordinary edit of their own row.
    Any type, a starting one too (Demetri, 19 Dec), can be deleted while
    nothing uses it; one in use can be hidden. The last type stays.
    builtin_code only says which starting type a row began as."""
    user = models.ForeignKey(USER, on_delete=models.CASCADE,
                             related_name='study_types')
    builtin_code = models.CharField(max_length=20, blank=True)
    name = models.CharField(max_length=40)
    kind = models.CharField(max_length=5, choices=KINDS, default=KIND_FIXED)
    colour = models.PositiveSmallIntegerField(choices=COLOURS, default=1)
    icon = models.CharField(max_length=32, default='fa-star')
    has_deadline = models.BooleanField(default=False)
    hidden = models.BooleanField(default=False)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.name

    @property
    def is_builtin(self):
        return bool(self.builtin_code)

    @property
    def is_plannable(self):
        return self.kind == KIND_PLAN

    def in_use(self):
        return self.activities.exists() or self.tasks.exists()


class Course(models.Model):
    """An optional course an item belongs to, for the calendar filter."""
    user = models.ForeignKey(USER, on_delete=models.CASCADE,
                             related_name='study_courses')
    name = models.CharField(max_length=80)
    colour = models.PositiveSmallIntegerField(choices=COLOURS, default=1)

    class Meta:
        unique_together = [('user', 'name')]
        ordering = ['name']

    def __str__(self):
        return self.name


REPEAT_NONE = 'none'
REPEATS = [('none', 'Does not repeat'), ('daily', 'Every day'),
           ('weekly', 'Every week'), ('weeks', 'Every few weeks'),
           ('monthly', 'Every month')]


class Activity(models.Model):
    """A FIXED item, or a deadline: one row per series (R11)."""
    user = models.ForeignKey(USER, on_delete=models.CASCADE,
                             related_name='study_activities')
    type = models.ForeignKey(ActivityType, on_delete=models.PROTECT,
                             related_name='activities')
    title = models.CharField(max_length=120)
    course = models.ForeignKey(Course, null=True, blank=True,
                               on_delete=models.SET_NULL,
                               related_name='activities')
    location = models.CharField(max_length=120, blank=True)
    link = models.URLField(max_length=400, blank=True)
    notes = models.TextField(blank=True)
    start = models.DateTimeField()
    duration_min = models.PositiveIntegerField(default=60)
    repeat = models.CharField(max_length=8, choices=REPEATS,
                              default=REPEAT_NONE)
    repeat_days = models.CharField(max_length=14, blank=True)  # "0,2"
    repeat_interval = models.PositiveSmallIntegerField(default=1)
    repeat_until = models.DateField(null=True, blank=True)
    repeat_count = models.PositiveSmallIntegerField(null=True, blank=True)
    mark = models.CharField(max_length=20, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['start']


class ActivityException(models.Model):
    """'Just this one' on a repeating item: moved, cancelled, or changed.

    RA83, 19 Dec 2026 - the changed occurrence STAYS PART OF ITS SERIES.
    RA82 made a separate one-off item, which then no longer asked "just
    this one or all following" (Demetri: "This time it didn't prompt
    me"). Now the changes are kept here, field by field (empty = as the
    series), and the occurrence is still the series' own."""
    activity = models.ForeignKey(Activity, on_delete=models.CASCADE,
                                 related_name='exceptions')
    original_start = models.DateTimeField()
    new_start = models.DateTimeField(null=True, blank=True)
    cancelled = models.BooleanField(default=False)
    type = models.ForeignKey(ActivityType, null=True, blank=True,
                             on_delete=models.SET_NULL, related_name='+')
    title = models.CharField(max_length=120, blank=True)
    course = models.ForeignKey(Course, null=True, blank=True,
                               on_delete=models.SET_NULL, related_name='+')
    location = models.CharField(max_length=120, blank=True)
    link = models.URLField(max_length=400, blank=True)
    notes = models.TextField(blank=True)
    duration_min = models.PositiveIntegerField(null=True, blank=True)
    changed = models.BooleanField(default=False)

    class Meta:
        unique_together = [('activity', 'original_start')]


TASK_UNPLANNED, TASK_PLANNED, TASK_DONE = 'unplanned', 'planned', 'done'
TASK_STATUS = [(TASK_UNPLANNED, 'Not planned'), (TASK_PLANNED, 'Planned'),
               (TASK_DONE, 'Done')]


class Task(models.Model):
    """A PLANNABLE item (R20): time needed and a complete-by date."""
    user = models.ForeignKey(USER, on_delete=models.CASCADE,
                             related_name='study_tasks')
    type = models.ForeignKey(ActivityType, on_delete=models.PROTECT,
                             related_name='tasks')
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    course = models.ForeignKey(Course, null=True, blank=True,
                               on_delete=models.SET_NULL,
                               related_name='tasks')
    minutes_needed = models.PositiveIntegerField()
    complete_by = models.DateField()
    important = models.BooleanField(default=False)
    # Empty = the person's default from Settings.
    plan_style = models.CharField(max_length=6, choices=PLAN_STYLES,
                                  blank=True, default='')
    status = models.CharField(max_length=10, choices=TASK_STATUS,
                              default=TASK_UNPLANNED)
    minutes_done = models.PositiveIntegerField(default=0)
    mark = models.CharField(max_length=20, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    done_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['complete_by', '-important', 'id']


PROPOSAL_STATUS = [('open', 'Open'), ('accepted', 'Accepted'),
                   ('discarded', 'Discarded')]


class Proposal(models.Model):
    """R31 - a plan waiting for Accept, Adjust or Discard."""
    user = models.ForeignKey(USER, on_delete=models.CASCADE,
                             related_name='study_proposals')
    created = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=PROPOSAL_STATUS,
                              default='open')
    warnings = models.JSONField(default=list, blank=True)


SESSION_STATUS = [('planned', 'Planned'), ('done', 'Done'),
                  ('short', 'Done in less time'), ('missed', 'Not done')]


class Session(models.Model):
    """One block of a Task on the calendar (R28, R38). A session of an
    open Proposal is a draft and shows nowhere else until accepted."""
    task = models.ForeignKey(Task, on_delete=models.CASCADE,
                             related_name='sessions')
    proposal = models.ForeignKey(Proposal, null=True, blank=True,
                                 on_delete=models.CASCADE,
                                 related_name='sessions')
    start = models.DateTimeField()
    minutes = models.PositiveIntegerField()
    pinned = models.BooleanField(default=False)
    status = models.CharField(max_length=8, choices=SESSION_STATUS,
                              default='planned')
    minutes_logged = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ['start']


class Badge(models.Model):
    """Q44 - a badge earned, once."""
    user = models.ForeignKey(USER, on_delete=models.CASCADE,
                             related_name='study_badges')
    code = models.CharField(max_length=30)
    earned = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('user', 'code')]


class PushDevice(models.Model):
    """RA86, 19 Dec 2026 - a phone that allowed Study Planner reminders.
    Shaped like wellness.PushDevice so wellness/push.py sends to it with
    the same keys; kept apart because the Study app has its own service
    worker, and so its own push address on the phone."""
    user = models.ForeignKey(USER, on_delete=models.CASCADE,
                             related_name='study_push_devices')
    endpoint = models.TextField()
    endpoint_hash = models.CharField(max_length=64, unique=True)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=64)
    label = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_ok_at = models.DateTimeField(null=True, blank=True)
    failures = models.PositiveSmallIntegerField(default=0)


class ReminderSent(models.Model):
    """RA86 - one reminder or email, sent once (key names what and when)."""
    user = models.ForeignKey(USER, on_delete=models.CASCADE,
                             related_name='+')
    key = models.CharField(max_length=120)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('user', 'key')]
