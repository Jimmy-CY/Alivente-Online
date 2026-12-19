"""study_reminders - RA86, 19 Dec 2026. Study Planner phone reminders and
the Sunday email. Normally run from wellness_reminders (every 15 min);
this runs it on its own. --dry-run writes what it would send."""
from django.core.management.base import BaseCommand
from django.utils import timezone

from study import reminders as R
from wellness import push as WP


class Command(BaseCommand):
    help = 'Send the Study Planner reminders that are due now.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        pushed, emailed = R.run(timezone.now(), dry_run=opts['dry_run'],
                                write=self.stdout.write,
                                push_ok=WP.configured() or opts['dry_run'])
        self.stdout.write('Study reminders: %d sent, %d emails.'
                          % (pushed, emailed))
