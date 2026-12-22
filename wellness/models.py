# -*- coding: utf-8 -*-
"""wellness/models.py - WL-1, 30 Oct 2026.

Everything here hangs off a User. There is no workspace scoping and no
household pooling: a member logs in and sees their own Wellness, and only
theirs (decisions 1 and 2, 30 Oct 2026).
"""
from django.conf import settings
from django.db import models


class WellnessProfile(models.Model):
    """Per-person settings, made on the first visit."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL,
                                on_delete=models.CASCADE,
                                related_name='wellness_profile')
    # Welcome cards and starter set seen (the first-run flow).
    onboarded = models.BooleanField(default=False)
    # One-time tips already dismissed, as a list of tip keys.
    tips_seen = models.JSONField(default=list, blank=True)
    # WL-2, 30 Oct 2026 - Body. Height for the waist-to-height ratio; a
    # goal weight and an optional date for "on pace for".
    height_cm = models.DecimalField(max_digits=5, decimal_places=1,
                                    null=True, blank=True)
    weight_goal = models.DecimalField(max_digits=5, decimal_places=1,
                                      null=True, blank=True)
    goal_date = models.DateField(null=True, blank=True)
    # WL-3 - the kit this person trains with, so suggestions only offer
    # weights they own: {"barbell_max": 30, "dumbbells": [1, 2, 4, 6, 8],
    # "kettlebells": [], "plate_step": 2.5}.
    equipment = models.JSONField(default=dict, blank=True)
    # WL-4a - small personal settings and kept milestones:
    # {"weekly_email": false, "weekly_sent": "2026-11-02",
    #  "badges": {"first_step": "2026-10-30"}, "badges_seen": [...]}.
    prefs = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'wellness_profile'

    def __str__(self):
        return 'Wellness profile of %s' % self.user


class Habit(models.Model):
    KIND_YES_NO = 'yes_no'
    KIND_COUNT = 'count'
    KIND_DURATION = 'duration'
    KIND_AVOID = 'avoid'
    KINDS = [
        (KIND_YES_NO, 'Yes or no'),
        (KIND_COUNT, 'A count'),
        (KIND_DURATION, 'Minutes'),
        (KIND_AVOID, 'Something to avoid'),
    ]

    SCHEDULE_DAILY = 'daily'
    SCHEDULE_WEEKDAYS = 'weekdays'
    SCHEDULE_PER_WEEK = 'per_week'
    SCHEDULES = [
        (SCHEDULE_DAILY, 'Every day'),
        (SCHEDULE_WEEKDAYS, 'On chosen days'),
        (SCHEDULE_PER_WEEK, 'Times a week'),
    ]

    TIMES = [
        ('morning', 'Morning'),
        ('afternoon', 'Afternoon'),
        ('evening', 'Evening'),
        ('anytime', 'Any time'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL,
                             on_delete=models.CASCADE,
                             related_name='wellness_habits')
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=10, choices=KINDS,
                            default=KIND_YES_NO)
    # For count and duration habits: the amount that makes a day done.
    target = models.PositiveIntegerField(null=True, blank=True)
    unit = models.CharField(max_length=20, blank=True)
    schedule = models.CharField(max_length=10, choices=SCHEDULES,
                                default=SCHEDULE_DAILY)
    # For SCHEDULE_WEEKDAYS: the days as digits, Monday = 0 ("0246").
    weekdays = models.CharField(max_length=7, blank=True)
    # For SCHEDULE_PER_WEEK: how many times in a Monday-to-Sunday week.
    per_week = models.PositiveSmallIntegerField(null=True, blank=True)
    # WL-12, 1 Nov 2026: a challenge counts days (every day) or weeks
    # (times a week, chosen days). See challenge.py.
    challenge_unit = models.CharField(max_length=4, default='day',
                                      blank=True)
    time_of_day = models.CharField(max_length=10, choices=TIMES,
                                   default='anytime')
    # WL-3, 30 Oct 2026 - a habit that ticks itself: 'workout' is done on
    # any day a workout is finished. WL-7, 31 Oct 2026 - 'calm' is done
    # by Calm minutes (a minutes habit when they reach its target).
    auto_from = models.CharField(max_length=10, blank=True, default='',
                                 choices=[('', 'Ticked by hand'),
                                          ('workout', 'A finished workout'),
                                          ('calm', 'Calm minutes')])
    cue = models.CharField('After I...', max_length=120, blank=True)
    tiny_version = models.CharField('On a hard day, just...',
                                    max_length=120, blank=True)
    started_on = models.DateField()
    # WL-4b - a gentle reminder at this time on the days it is due, if
    # the person has turned reminders on for a phone. Empty means none.
    remind_at = models.TimeField(null=True, blank=True)
    # WL-8, 31 Oct 2026 - a challenge: this many done days from
    # challenge_from (7, 14, 21 or 30). challenge_seen is the last missed
    # day the person answered ("Carry on"); challenge_done_on the day the
    # last one was done. See challenge.py.
    challenge_days = models.PositiveSmallIntegerField(null=True, blank=True)
    challenge_from = models.DateField(null=True, blank=True)
    challenge_seen = models.DateField(null=True, blank=True)
    challenge_done_on = models.DateField(null=True, blank=True)
    paused = models.BooleanField(default=False)
    # WL-13, 1 Nov 2026: when it was paused - [[from, to or None], ...] as
    # ISO dates - so paused days are Rest, never Missed. See habits.py.
    pauses = models.JSONField(default=list, blank=True)
    established_at = models.DateField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'wellness_habit'
        ordering = ['position', 'created_at']

    def __str__(self):
        return self.name

    @property
    def measured(self):
        return self.kind in (self.KIND_COUNT, self.KIND_DURATION)

    def weekday_set(self):
        return {int(c) for c in self.weekdays if c.isdigit()}


class HabitLog(models.Model):
    """One row per habit per day it was done (or partly done)."""
    habit = models.ForeignKey(Habit, on_delete=models.CASCADE,
                              related_name='logs')
    date = models.DateField()
    # Count or minutes for measured habits; None for yes/no and avoid.
    value = models.PositiveIntegerField(null=True, blank=True)
    done = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'wellness_habit_log'
        unique_together = [('habit', 'date')]
        ordering = ['-date']

    def __str__(self):
        return '%s on %s' % (self.habit, self.date)


class JournalEntry(models.Model):
    """WL-2, 30 Oct 2026 - one journal entry.

    THE WORDS ARE ENCRYPTED (decision 5, 30 Oct). `body` holds a Fernet
    token of the entry's JSON - {"text": ...} for a free write or a note,
    {"best", "let_go", "intention"} for the evening check-in, {"lines":
    [...]} for gratitude. Only wellness/crypto.py reads or writes it. Mood,
    energy, kind, tags and the date stay plain so the list, the filters and
    the mood line work without opening anything; tags are the person's own
    short words and say nothing a heading would not.
    """
    KINDS = [
        ('checkin', 'Evening check-in'),
        ('free', 'Free write'),
        ('gratitude', 'Gratitude'),
        ('note', 'Quick note'),
    ]
    MOODS = [(1, 'Low'), (2, 'A bit low'), (3, 'Okay'), (4, 'Good'),
             (5, 'Great')]
    ENERGY = [(1, 'Drained'), (2, 'Low'), (3, 'Steady'), (4, 'High')]

    user = models.ForeignKey(settings.AUTH_USER_MODEL,
                             on_delete=models.CASCADE,
                             related_name='wellness_journal')
    date = models.DateField()
    kind = models.CharField(max_length=10, choices=KINDS, default='free')
    mood = models.PositiveSmallIntegerField(choices=MOODS, null=True,
                                            blank=True)
    energy = models.PositiveSmallIntegerField(choices=ENERGY, null=True,
                                              blank=True)
    tags = models.JSONField(default=list, blank=True)
    prompt = models.CharField(max_length=200, blank=True)
    body = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'wellness_journal_entry'
        ordering = ['-date', '-created_at']

    def __str__(self):
        return '%s - %s' % (self.date, self.get_kind_display())


class BodyMetric(models.Model):
    """WL-2, 30 Oct 2026 - one measurement on one day. A second reading of
    the same kind on the same day replaces the first."""
    KINDS = [
        ('weight', 'Weight'),
        ('waist', 'Waist'),
        ('hips', 'Hips'),
        ('chest', 'Chest'),
        ('arm', 'Arm'),
        ('thigh', 'Thigh'),
        ('neck', 'Neck'),
        ('bodyfat', 'Body fat'),
    ]
    UNITS = {'weight': 'kg', 'bodyfat': '%'}

    user = models.ForeignKey(settings.AUTH_USER_MODEL,
                             on_delete=models.CASCADE,
                             related_name='wellness_body')
    date = models.DateField()
    kind = models.CharField(max_length=10, choices=KINDS)
    value = models.DecimalField(max_digits=6, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'wellness_body_metric'
        unique_together = [('user', 'date', 'kind')]
        ordering = ['-date']

    def __str__(self):
        return '%s %s on %s' % (self.kind, self.value, self.date)

    @property
    def unit(self):
        return self.UNITS.get(self.kind, 'cm')


class Exercise(models.Model):
    """WL-3, 30 Oct 2026. user=None is the shared library (seeded by
    migration 0003); a row with a user is that person's own exercise."""
    TYPES = [
        ('weight', 'Weight and reps'),
        ('reps', 'Reps only'),
        ('time', 'Time'),
        ('distance', 'Distance and time'),
    ]
    MUSCLES = [
        ('chest', 'Chest'), ('back', 'Back'), ('shoulders', 'Shoulders'),
        ('arms', 'Arms'), ('legs', 'Legs'), ('core', 'Core'),
        ('full', 'Full body'), ('cardio', 'Cardio'),
        # WL-17, 12 Nov 2026 - Demetri, 07:54: "add a section like Sports".
        ('sport', 'Sports'),
    ]
    EQUIPMENT = [
        ('dumbbell', 'Dumbbells'), ('barbell', 'Barbell'),
        ('kettlebell', 'Kettlebell'), ('bodyweight', 'Bodyweight'),
        ('machine', 'Machine or cable'), ('band', 'Band'),
        ('ball', 'Racket or ball'),
        ('none', 'Nothing'),
    ]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.CASCADE,
                             related_name='wellness_exercises')
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=10, choices=TYPES, default='weight')
    muscle = models.CharField(max_length=10, choices=MUSCLES)
    equipment = models.CharField(max_length=12, choices=EQUIPMENT)
    # WL-17 - your own exercise, hidden: off every list and routine, still in
    # the workouts it was logged in. Bring it back from My exercises.
    hidden_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'wellness_exercise'
        ordering = ['name']

    def __str__(self):
        return self.name


class Routine(models.Model):
    """A saved workout: its exercises, targets and rest. `weekdays` puts it
    on Today on those days (Monday = 0)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL,
                             on_delete=models.CASCADE,
                             related_name='wellness_routines')
    name = models.CharField(max_length=80)
    weekdays = models.CharField(max_length=7, blank=True)
    archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'wellness_routine'
        ordering = ['name']

    def __str__(self):
        return self.name

    def weekday_set(self):
        return {int(c) for c in self.weekdays if c.isdigit()}


class RoutineItem(models.Model):
    routine = models.ForeignKey(Routine, on_delete=models.CASCADE,
                                related_name='items')
    exercise = models.ForeignKey(Exercise, on_delete=models.PROTECT)
    position = models.PositiveSmallIntegerField(default=0)
    sets = models.PositiveSmallIntegerField(default=3)
    rep_min = models.PositiveSmallIntegerField(default=8)
    rep_max = models.PositiveSmallIntegerField(default=12)
    seconds = models.PositiveIntegerField(null=True, blank=True)
    rest = models.PositiveSmallIntegerField(default=60)
    # WL-17, 12 Nov 2026 - the starting weight (Demetri, 08:01: "Why do we
    # not put our starting weight when we set up the routine"). Fills the
    # first workout; after that last time's numbers lead.
    weight = models.DecimalField(max_digits=6, decimal_places=2, null=True,
                                 blank=True)

    class Meta:
        db_table = 'wellness_routine_item'
        ordering = ['position', 'id']


class WorkoutSession(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL,
                             on_delete=models.CASCADE,
                             related_name='wellness_sessions')
    routine = models.ForeignKey(Routine, null=True, blank=True,
                                on_delete=models.SET_NULL)
    name = models.CharField(max_length=80)
    date = models.DateField()
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)
    effort = models.PositiveSmallIntegerField(null=True, blank=True)
    note = models.CharField(max_length=280, blank=True)
    # WL-11, 1 Nov 2026: calories burnt, typed in from the watch. Optional.
    calories = models.PositiveSmallIntegerField(null=True, blank=True)
    # PT-1, 12 Nov 2026: a workout logged afterwards says how long it took;
    # finishing it then keeps that length rather than the minutes it took
    # to type it in.
    minutes = models.PositiveSmallIntegerField(null=True, blank=True)
    # RB08.1, 22 Dec 2026 - time a workout was closed before it was
    # continued: not part of its length. (RB08 moved the start instead,
    # which put a continued workout out of date order.)
    paused_seconds = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'wellness_workout_session'
        ordering = ['-started_at']

    def __str__(self):
        return '%s on %s' % (self.name, self.date)

    def length_seconds(self):
        """How long it took - finished less started, less any time it was
        closed before being continued. 0 while it is open."""
        if not (self.finished_at and self.started_at):
            return 0
        return max(0, (self.finished_at - self.started_at).total_seconds()
                   - (self.paused_seconds or 0))


class WorkoutSet(models.Model):
    session = models.ForeignKey(WorkoutSession, on_delete=models.CASCADE,
                                related_name='sets')
    exercise = models.ForeignKey(Exercise, on_delete=models.PROTECT)
    position = models.PositiveSmallIntegerField(default=0)
    set_no = models.PositiveSmallIntegerField(default=1)
    weight = models.DecimalField(max_digits=6, decimal_places=2, null=True,
                                 blank=True)
    reps = models.PositiveSmallIntegerField(null=True, blank=True)
    seconds = models.PositiveIntegerField(null=True, blank=True)
    distance_m = models.PositiveIntegerField(null=True, blank=True)
    done = models.BooleanField(default=False)
    is_pr = models.BooleanField(default=False)

    class Meta:
        db_table = 'wellness_workout_set'
        ordering = ['position', 'set_no']


class CalmSession(models.Model):
    """WL-7, 31 Oct 2026 - a few quiet minutes in Calm: a breath, a sit or a
    guided practice. Only how long and which - nothing is said or heard
    back. Kept so the week's minutes can be shown and a habit ticked.
    """
    KINDS = [
        ('breathe', 'Breathe'),
        ('sit', 'Sit'),
        ('guided', 'Guided'),
    ]
    user = models.ForeignKey(settings.AUTH_USER_MODEL,
                             on_delete=models.CASCADE,
                             related_name='wellness_calm_sessions')
    date = models.DateField()
    kind = models.CharField(max_length=10, choices=KINDS)
    # A breath pattern ('calm', 'box'...) or a guided practice's key.
    practice = models.CharField(max_length=24, blank=True)
    seconds = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'wellness_calm_session'
        ordering = ['-created_at']

    def __str__(self):
        return '%s, %s' % (self.get_kind_display(), self.date)


class ProgressPhoto(models.Model):
    """WL-19, 12 Nov 2026 - a progress photo. THE PICTURE IS LOCKED like
    the journal: the file on disk is encrypted with the journal key and is
    kept outside the public media folder (wellness/photos.py). The row
    holds only the date, the pose, a note and the file's name."""
    POSES = [('front', 'Front'), ('side', 'Side'), ('back', 'Back'),
             ('other', 'Other')]

    user = models.ForeignKey(settings.AUTH_USER_MODEL,
                             on_delete=models.CASCADE,
                             related_name='wellness_photos')
    date = models.DateField()
    pose = models.CharField(max_length=8, choices=POSES, default='front')
    note = models.CharField(max_length=120, blank=True)
    stem = models.CharField(max_length=64, unique=True)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'wellness_progress_photo'
        ordering = ['-date', '-created_at']

    def __str__(self):
        return 'Photo of %s on %s' % (self.user, self.date)


class CycleRecord(models.Model):
    """CY-1, 30 Oct 2026 - the cycle tracker's whole record, one row per
    person who has turned it on.

    EVERYTHING IS LOCKED (decision 3 of 30 Oct, "encrypt the whole
    record"). `prefs` is a Fernet token of {"on", "fertile", "mode",
    "remind"}; `days` is a Fernet token of {"days": {"2026-10-07": {"flow",
    "sym", "pain", "relief", "note"}}}. There is deliberately no date
    column: a plain list of dates would give a period away on its own.
    Only wellness/cycle.py opens or closes these.
    """
    user = models.OneToOneField(settings.AUTH_USER_MODEL,
                                on_delete=models.CASCADE,
                                related_name='wellness_cycle')
    prefs = models.TextField(blank=True)
    days = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'wellness_cycle_record'

    def __str__(self):
        return 'Cycle record of %s' % self.user


class PushDevice(models.Model):
    """WL-4b, 30 Oct 2026 - one phone (or browser) a person allowed to
    receive Wellness reminders. The endpoint is the push service's address
    for that phone; p256dh and auth are the phone's keys, so only it can
    read what is sent. A dead endpoint (404/410 from the push service) is
    removed the first time it answers so.
    """
    user = models.ForeignKey(settings.AUTH_USER_MODEL,
                             on_delete=models.CASCADE,
                             related_name='wellness_push_devices')
    # The endpoint can be long; MySQL indexes at most 255 characters of a
    # unique column, so uniqueness is on its SHA-256 instead.
    endpoint = models.TextField()
    endpoint_hash = models.CharField(max_length=64, unique=True)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=64)
    label = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_ok_at = models.DateTimeField(null=True, blank=True)
    failures = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = 'wellness_push_device'
        ordering = ['-created_at']

    def __str__(self):
        return 'Push device of %s' % self.user
