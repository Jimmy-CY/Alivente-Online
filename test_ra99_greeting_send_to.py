"""test_ra99_greeting_send_to.py - RA99, 20 Dec 2026.

Demetri: "I must be able to select Whatsapp, SMS or email, and enter the
details (phone number, email) manually". The greeting's Send to card,
filled from the contact, editable; every button always usable.

    python test_ra99_greeting_send_to.py
"""
import datetime as dt
import os
import sys

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402
from django.utils import timezone  # noqa: E402

from pages.models import CelebrationEvent, Contact  # noqa: E402
from pages.workspace import ensure_workspace  # noqa: E402


class SendTo(TestCase):
    def setUp(self):
        u = User.objects.create_user('papa', 'p@example.com', 'pw-x-123')
        u.user_permissions.add(Permission.objects.get(codename='can_access_celebrations'))
        self.client.force_login(u)
        self.ws = ensure_workspace(u)
        self.u = u

    def _person(self, phone='', email=''):
        c = Contact.objects.create(workspace=self.ws, name='Andrew Papadopoulos', relationship='friend',
                                   phone=phone, email=email, created_by=self.u)
        CelebrationEvent.objects.create(contact=c, event_type='birthday', created_by=self.u,
                                        event_date=(timezone.localdate() + dt.timedelta(days=9)).replace(year=1900))
        return c

    def test_no_details_buttons_still_usable_and_fields_to_type(self):
        c = self._person()
        r = self.client.get('/app/celebrations/%d/greeting/' % c.pk)
        self.assertNotContains(r, 'aria-disabled="true"')
        self.assertContains(r, 'data-to-tel value=""')
        self.assertContains(r, 'data-to-mail value=""')
        self.assertContains(r, 'used for this message only')

    def test_filled_from_the_contact(self):
        c = self._person('99 123456', 'andrew@example.com')
        r = self.client.get('/app/celebrations/%d/greeting/' % c.pk)
        self.assertContains(r, 'data-to-tel value="99 123456"')
        self.assertContains(r, 'data-to-mail value="andrew@example.com"')
        self.assertContains(r, 'function waNumber')


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
