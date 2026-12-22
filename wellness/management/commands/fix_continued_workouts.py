"""RB08.1, 22 Dec 2026 - put continued workouts back on their own day.

RB08's "Continue this workout" moved a workout's start forward by the time
it had been closed, so a workout from 19 Dec continued on 22 Dec started on
22 Dec - out of date order in Recent workouts, and counted as the newest for
"last time". RB08.1 keeps the start and stores that time in paused_seconds.

This finds the workouts whose start falls on a later day than their own date
(and were not logged afterwards), moves the start back to their own day at
the same time of day, and puts the difference into paused_seconds - so each
keeps exactly the length it shows now.

    python manage.py fix_continued_workouts            # dry run: lists them
    python manage.py fix_continued_workouts --apply    # changes them
"""
import datetime as dt

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from wellness.models import WorkoutSession


class Command(BaseCommand):
    help = 'Put workouts continued under RB08 back on their own day (dry run unless --apply).'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='make the changes')

    def handle(self, *args, **opts):
        rows = []
        for s in WorkoutSession.objects.filter(minutes__isnull=True).order_by('pk'):
            local = timezone.localtime(s.started_at)
            if local.date() <= s.date:
                continue
            new = timezone.make_aware(dt.datetime.combine(s.date, local.time().replace(tzinfo=None)))
            gap = int((s.started_at - new).total_seconds())
            rows.append((s, new, gap))
        if not rows:
            self.stdout.write('Nothing to fix.')
            return
        for s, new, gap in rows:
            before = int(s.length_seconds() // 60)
            self.stdout.write('#%d %s %s: start %s -> %s, paused +%d min, length %d min (unchanged)' % (
                s.pk, s.date, s.name, timezone.localtime(s.started_at).strftime('%d %b %H:%M'),
                timezone.localtime(new).strftime('%d %b %H:%M'), gap // 60, before))
        if not opts['apply']:
            self.stdout.write('Dry run - nothing changed. Run again with --apply.')
            return
        with transaction.atomic():
            for s, new, gap in rows:
                s.started_at = new
                s.paused_seconds = (s.paused_seconds or 0) + gap
                s.save(update_fields=['started_at', 'paused_seconds'])
        self.stdout.write('Fixed %d workout%s.' % (len(rows), '' if len(rows) == 1 else 's'))
