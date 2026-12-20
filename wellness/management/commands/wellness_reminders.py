# -*- coding: utf-8 -*-
"""wellness_reminders - WL-4b, 30 Oct 2026. Gentle phone reminders.

Run every 15 minutes by its own Railway cron service:

    python manage.py wellness_reminders

Each reminder goes at most once a day, at or within two hours after its
time (wellness/reminders.py). Without the two push keys in Railway it says
so and sends nothing. --dry-run writes what it would send.

WL-4c, 30 Oct 2026 - each run also makes the day's line from Claude for
anyone still without one (wellness/daily_line.py), before the reminders.
"""
from django.core.management.base import BaseCommand
from django.utils import timezone

from wellness import push as P
from wellness import reminders as R


class Command(BaseCommand):
    help = 'Send the Wellness reminders that are due now.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        # WL-4c - first, the day's line from Claude for anyone who has
        # none yet. Guarded: a failure here never stops the reminders.
        if not opts['dry_run']:
            try:
                from wellness import daily_line as DL
                DL.run(timezone.localtime(), write=self.stdout.write)
            except Exception as exc:                      # noqa: BLE001
                self.stdout.write('Wellness daily line failed: %s' % exc)
        # RA86, 19 Dec 2026 - the Study Planner's reminders and Sunday
        # email ride on this same quarter-hour job (no new Railway
        # service). Guarded: a failure there never stops Wellness's.
        try:
            from study import reminders as SR
            sp, se = SR.run(timezone.now(), dry_run=opts['dry_run'],
                            write=self.stdout.write,
                            push_ok=P.configured() or opts['dry_run'])
            self.stdout.write('Study reminders: %d sent, %d emails.'
                              % (sp, se))
        except Exception as exc:                          # noqa: BLE001
            self.stdout.write('Study reminders failed: %s' % exc)
        # RA92, 20 Dec 2026 - passport renewals on the phone, through the
        # Alivente app's notifications. Guarded like Study's.
        try:
            from hub import passport_reminders as PR
            pp = PR.run(timezone.now(), dry_run=opts['dry_run'],
                        write=self.stdout.write,
                        push_ok=P.configured() or opts['dry_run'])
            self.stdout.write('Passport reminders: %d sent.' % pp)
        except Exception as exc:                          # noqa: BLE001
            self.stdout.write('Passport reminders failed: %s' % exc)
        # RA94, 20 Dec 2026 - celebrations on the phone. Guarded likewise.
        try:
            from hub import celebration_reminders as CR
            cp = CR.run(timezone.now(), dry_run=opts['dry_run'],
                        write=self.stdout.write,
                        push_ok=P.configured() or opts['dry_run'])
            self.stdout.write('Celebration reminders: %d sent.' % cp)
        except Exception as exc:                          # noqa: BLE001
            self.stdout.write('Celebration reminders failed: %s' % exc)
        # RB01, 20 Dec 2026 - tomorrow's meals and what to defrost.
        try:
            from hub import recipe_reminders as MR
            mp = MR.run(timezone.now(), dry_run=opts['dry_run'],
                        write=self.stdout.write,
                        push_ok=P.configured() or opts['dry_run'])
            self.stdout.write('Recipe reminders: %d sent.' % mp)
        except Exception as exc:                          # noqa: BLE001
            self.stdout.write('Recipe reminders failed: %s' % exc)
        if not P.configured() and not opts['dry_run']:
            self.stdout.write('Wellness reminders: WELLNESS_VAPID_PUBLIC and '
                              'WELLNESS_VAPID_PRIVATE are not set on this '
                              'service - nothing sent.')
            return
        sent, people = R.run(timezone.localtime(), dry_run=opts['dry_run'],
                             write=self.stdout.write)
        self.stdout.write('Wellness reminders: %d sent, %d people with a '
                          'phone allowed.' % (sent, people))
