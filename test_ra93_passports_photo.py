"""test_ra93_passports_photo.py - RA93, 20 Dec 2026.

Add a passport or ID from a photo on the phone, and the renewed one over
the old record. Claude reads the photo only when asked (Demetri: "AI reads
it"); here Claude is always a fake - no real or paid call is made.

    python test_ra93_passports_photo.py
"""
import datetime as dt
import io
import os
import sys
from unittest import mock

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from django.test import TestCase, override_settings  # noqa: E402
from django.test.utils import get_runner  # noqa: E402

from hub import passport_photo as PP  # noqa: E402
from pages.models import HouseholdMember, Passport  # noqa: E402
from pages.workspace import ensure_workspace  # noqa: E402

TODAY = dt.date.today()
import tempfile  # noqa: E402
MEDIA = tempfile.mkdtemp(prefix='ra93media')


def _user(name, *perms):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123')
    for p in perms:
        u.user_permissions.add(Permission.objects.get(codename=p))
    return User.objects.get(pk=u.pk)


def _jpeg():
    from PIL import Image
    b = io.BytesIO()
    Image.new('RGB', (40, 30), (200, 210, 230)).save(b, 'JPEG')
    return b.getvalue()


def _photo(name='page.jpg'):
    return SimpleUploadedFile(name, _jpeg(), content_type='image/jpeg')


class Block:
    def __init__(self, data):
        self.type, self.input = 'tool_use', data


class FakeClaude:
    def __init__(self, data):
        self.data, self.calls = data, []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        return mock.Mock(content=[Block(self.data)])


READ = {'kind': 'passport', 'holder_name': 'ALEXANDRA MARIA MANIA',
        'document_number': 'AT 98 76543', 'country_of_issue': 'Greece',
        'date_of_issue': '2026-11-02', 'expiry_date': '2031-11-01'}


@override_settings(MEDIA_ROOT=MEDIA)
class Base(TestCase):
    def setUp(self):
        self.u = _user('papa', 'can_access_passports', 'can_edit_passports')
        self.ws = ensure_workspace(self.u)
        # RA96 - documents are added for the household only.
        self.m = {n: HouseholdMember.objects.create(workspace=self.ws, name=n)
                  for n in ('Alexandra', 'Angy', 'Demetri', 'Erene')}
        self.client.force_login(self.u)

    def _doc(self, holder='Alexandra Mania', days=40, status='active'):
        return Passport.objects.create(
            workspace=self.ws, holder_name=holder, document_type='passport',
            document_number='AN1111111', country_of_issue='Greece',
            expiry_date=TODAY + dt.timedelta(days=days), status=status)


class Reading(Base):
    def test_clean_keeps_only_real_values(self):
        got = PP.clean({'kind': 'other', 'holder_name': '  ERENE   MANIA ',
                        'document_number': 'AB 12 3', 'country_of_issue': 'Cyprus',
                        'date_of_issue': '02/11/2026', 'expiry_date': '2031-11-01'})
        self.assertEqual(got['document_type'], '')
        self.assertEqual(got['holder_name'], 'ERENE MANIA')
        self.assertEqual(got['document_number'], 'AB123')
        self.assertEqual(got['date_of_issue'], '')
        self.assertEqual(got['expiry_date'], '2031-11-01')

    def test_the_register_name_is_used_when_it_is_plainly_the_same_person(self):
        self.assertEqual(PP.same_person('ALEXANDRA MARIA MANIA',
                                        ['Alexandra Mania', 'Erene Mania']), 'Alexandra Mania')
        self.assertEqual(PP.same_person('Mania', ['Alexandra Mania', 'Erene Mania']), 'Mania')
        self.assertEqual(PP.same_person('Δημήτριος', ['Demetri Manias']), 'Δημήτριος')

    def test_no_real_call_from_a_test(self):
        with self.assertRaises(PP.ReadError):
            PP.read(_jpeg(), 'image/jpeg')

    def test_read_fills_the_form_and_keeps_nothing(self):
        self._doc()
        fake = FakeClaude(READ)
        with mock.patch.object(PP, '_client', lambda c: fake):
            r = self.client.post('/app/passports/read/', {'photo': _photo()})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Cache-Control'], 'no-store, private')
        f = r.json()['fields']
        self.assertEqual(f['member'], str(self.m['Alexandra'].pk))     # RA96: the household member
        self.assertEqual(f['document_number'], 'AT9876543')
        self.assertEqual(f['expiry_date'], '2031-11-01')
        self.assertEqual(Passport.objects.count(), 1)              # nothing saved
        sent = fake.calls[0]
        self.assertEqual(sent['tool_choice']['name'], 'record_document')
        self.assertEqual(sent['messages'][0]['content'][0]['source']['media_type'], 'image/jpeg')

    def test_a_failure_says_so(self):
        def boom(c):
            raise PP.ReadError('Claude could not be reached (Timeout).')
        with mock.patch.object(PP, '_client', boom):
            r = self.client.post('/app/passports/read/', {'photo': _photo()})
        self.assertEqual(r.status_code, 502)
        self.assertIn('could not be reached', r.json()['error'])

    def test_needs_a_photo_and_edit_rights(self):
        self.assertEqual(self.client.post('/app/passports/read/').status_code, 400)
        v = _user('viewer', 'can_access_passports')
        self.client.force_login(v)
        self.assertEqual(self.client.post('/app/passports/read/', {'photo': _photo()}).status_code, 403)
        self.assertEqual(self.client.get('/app/passports/add/').status_code, 403)


class Adding(Base):
    def _post(self, url, **kw):
        data = {'member': str(self.m['Erene'].pk), 'document_type': 'id',
                'document_number': 'C 123 456', 'country_of_issue': 'Cyprus',
                'date_of_issue': '2026-01-05', 'expiry_date': '2036-01-04',
                'remind_months': ''}
        data.update(kw)
        return self.client.post(url, data)

    def test_the_form(self):
        r = self.client.get('/app/passports/add/')
        self.assertContains(r, 'Read the details')
        self.assertContains(r, 'capture="environment"')
        self.assertContains(r, 'Claude reads the photo once')

    def test_add_with_the_photo_as_the_scan(self):
        r = self._post('/app/passports/add/', photo=_photo())
        d = Passport.objects.get()
        self.assertRedirects(r, '/app/passports/%d/' % d.pk, fetch_redirect_response=False)
        self.assertEqual(d.workspace, self.ws)
        self.assertEqual(d.document_number, 'C123456')
        self.assertEqual(d.expiry_date, dt.date(2036, 1, 4))
        self.assertEqual(d.status, 'active')
        self.assertTrue(d.document_file.name.startswith('passports/'))

    def test_add_without_a_photo(self):
        self._post('/app/passports/add/')
        self.assertFalse(Passport.objects.get().document_file)

    def test_mistakes_come_back_with_what_was_typed(self):
        r = self._post('/app/passports/add/', document_number='', expiry_date='2020-01-01')
        self.assertEqual(r.status_code, 400)
        self.assertContains(r, 'The document number is missing.', status_code=400)
        self.assertContains(r, 'before the issue date', status_code=400)
        self.assertContains(r, 'value="%d" selected' % self.m['Erene'].pk, status_code=400)
        self.assertFalse(Passport.objects.exists())

    def test_a_scan_must_be_a_photo_or_pdf(self):
        r = self._post('/app/passports/add/', photo=SimpleUploadedFile('x.txt', b'hi', content_type='text/plain'))
        self.assertContains(r, 'photo or a PDF', status_code=400)

    def test_the_renewed_one_replaces_the_old(self):
        d = self._doc(status='renewal')
        r = self.client.get('/app/passports/%d/replace/' % d.pk)
        self.assertContains(r, 'The renewed passport')
        self.assertContains(r, 'value="%d" selected' % self.m['Alexandra'].pk)
        self.assertNotContains(r, 'AN1111111')               # the old number does not carry over
        self._post('/app/passports/%d/replace/' % d.pk, member=str(self.m['Alexandra'].pk),
                   document_type='passport', document_number='AT2222222',
                   country_of_issue='Greece', photo=_photo())
        d.refresh_from_db()
        self.assertEqual(Passport.objects.count(), 1)
        self.assertEqual((d.document_number, d.status), ('AT2222222', 'active'))
        self.assertEqual(d.expiry_date, dt.date(2036, 1, 4))

    def test_only_my_documents_can_be_replaced(self):
        other = _user('other', 'can_access_passports', 'can_edit_passports')
        theirs = Passport.objects.create(
            workspace=ensure_workspace(other), holder_name='X', document_type='passport',
            document_number='Z1', country_of_issue='Greece')
        self.assertEqual(self.client.get('/app/passports/%d/replace/' % theirs.pk).status_code, 404)

    def test_buttons(self):
        d = self._doc(days=40)
        self.assertContains(self.client.get('/app/passports/'), '/app/passports/add/')
        self.assertContains(self.client.get('/app/passports/%d/' % d.pk), 'The new one has arrived')
        far = self._doc(holder='Erene Mania', days=2000)
        self.assertNotContains(self.client.get('/app/passports/%d/' % far.pk), 'The new one has arrived')

    def test_the_form_is_never_cached(self):
        js = self.client.get('/app/sw.js').content.decode()
        self.assertIn("'/passports/add/'", js)
        self.assertIn("'/replace/'", js)


class HouseholdOnly(Base):
    """RA96 - Demetri, 20 Dec: "One must only be able to add a document for
    a person in our list of Angy, Alexandra, Demetri and Erene", and the
    renewed passport grouped apart from the rest."""

    def _post(self, **kw):
        data = {'document_type': 'passport', 'document_number': 'X1', 'country_of_issue': 'Greece',
                'expiry_date': '2036-01-04'}
        data.update(kw)
        return self.client.post('/app/passports/add/', data)

    def test_the_form_offers_the_household_only(self):
        r = self.client.get('/app/passports/add/')
        for n in ('Alexandra', 'Angy', 'Demetri', 'Erene'):
            self.assertContains(r, '>%s</option>' % n)
        self.assertNotContains(r, 'name="holder_name"')

    def test_must_be_one_of_them(self):
        self.assertContains(self._post(), 'Choose whose document it is.', status_code=400)
        other = HouseholdMember.objects.create(workspace=ensure_workspace(_user('o')), name='Stranger')
        self.assertContains(self._post(member=str(other.pk)), 'Choose someone from the household.', status_code=400)
        self.assertFalse(Passport.objects.exists())

    def test_saved_with_the_name_the_others_use(self):
        Passport.objects.create(workspace=self.ws, holder_name='Demetri Manias', document_type='id',
                                document_number='A', country_of_issue='Cyprus')
        self._post(member=str(self.m['Demetri'].pk))
        d = Passport.objects.get(document_number='X1')
        self.assertEqual((d.holder, d.holder_name), (self.m['Demetri'], 'Demetri Manias'))

    def test_linked_and_typed_land_together(self):
        Passport.objects.create(workspace=self.ws, holder_name='Demetri Manias', document_type='id',
                                document_number='A', country_of_issue='Cyprus', expiry_date=TODAY + dt.timedelta(days=900))
        Passport.objects.create(workspace=self.ws, holder_name='Demetri', holder=self.m['Demetri'],
                                document_type='passport', document_number='B', country_of_issue='Greece',
                                expiry_date=TODAY + dt.timedelta(days=900))
        html = self.client.get('/app/passports/').content.decode()
        self.assertEqual(html.count('<h2 class="p-h2">Demetri</h2>'), 1)
        self.assertNotIn('>Demetri Manias<', html)

    def test_read_also_fits_the_photo(self):
        found = dict(READ, box={'left': 0.1, 'top': 0.2, 'right': 0.9, 'bottom': 0.7}, rotate=90)
        with mock.patch.object(PP, '_client', lambda c: FakeClaude(found)):
            j = self.client.post('/app/passports/read/', {'photo': _photo()}).json()
        self.assertEqual(j['box'], {'left': 0.08, 'top': 0.18, 'right': 0.92, 'bottom': 0.72, 'rotate': 90})
        self.assertNotIn('box', j['fields'])
        self.assertIsNone(PP.fit({'box': {'left': 0, 'top': 0, 'right': 0.1, 'bottom': 0.1}}))
        self.assertContains(self.client.get('/app/passports/add/'), 'Auto-fit')

    def test_send_button_only_with_a_scan(self):
        d = Passport.objects.create(workspace=self.ws, holder_name='Erene', holder=self.m['Erene'],
                                    document_type='passport', document_number='Z', country_of_issue='Greece')
        self.assertContains(self.client.get('/app/passports/%d/' % d.pk), 'Send the details by WhatsApp or email')   # RA98
        d.document_file.save('p.jpg', _photo(), save=True)
        r = self.client.get('/app/passports/%d/' % d.pk)
        self.assertContains(r, 'Send by WhatsApp or email')
        self.assertContains(r, 'navigator.share')


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
