# -*- coding: utf-8 -*-
"""test_ra51_fatca_foundation.py - round RA51, 8 Dec 2026.

RELEASE RA51 - FATCA REPORTING: THE FOUNDATION.

Demetri, 8 Dec 2026: "I want to create a whole new module called FATCA
Reporting. Let's insert a box next to CRS Reporting. I want to replicate all
of the sections for CRS Reporting" - "Let's duplicate/use as much from the
CRS side as possible" - "At present, only Cyprus".

    - fatca app: FatcaCountryConfiguration (CRS's fields plus IGA model,
      files go to, placeholder TINs), migration 0001.
    - fatca views/urls/templates: copies of CRS's home, country list and
      form; the form inherits CRS's checks.
    - fatca_seed_countries: Cyprus, a dry run unless --apply.
    - the FATCA tile beside CRS under Compliance; /fatca gated by
      can_access_crs like /crs/; Help (pages/help_content/fatca.html).
"""

# --- CONSOLE ENCODING ----------------------------------- 16 Sep 2026 --
# This file prints text it read out of the templates, and some of that
# text is not ASCII - projects/project_task_list.html carries a Greek
# heading behind the language switch, and it will not be the last. On
# Windows, Python writes stdout as cp1252 whenever it is not a UTF-8
# console, and cp1252 cannot encode Greek: the print itself raises
# UnicodeEncodeError and the run dies part-way through. A crash blocks a
# push exactly as hard as a failure and says far less about why.
#
# So keep the encoding the console really has - forcing UTF-8 only moves
# the problem to whoever decodes us - and change the ERROR HANDLER, so a
# character the console cannot draw arrives as a question mark instead of
# ending the run. stderr too, because a traceback is a print as well.
# Guarded, because stdout is not always a stream that can be told.
# See test_console_encoding.py.
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    try:
        _stream.reconfigure(errors='replace')
    except Exception:
        pass
# ------------------------------------------------------------------------

import io
import os
import re
import sys
import datetime as dt
from types import SimpleNamespace as NS

ROOT = os.getcwd()
sys.path.insert(0, ROOT)

SUFFIX = '.bak_ra51'
ME = 'test_ra51_fatca_foundation.py'
PATCHER = 'apply_ra51_fatca_foundation.py'
PS1 = 'Push-PendingChanges.ps1'
J = os.path.join

passed = failed = skipped = 0


def ok(cond, msg, detail=''):
    global passed, failed
    if cond:
        passed += 1
        print('  ok   %s' % msg)
    else:
        failed += 1
        print('  FAIL %s' % msg)
        if detail:
            for line in str(detail).split('\n')[:8]:
                print('         %s' % line)
    return bool(cond)


def skip(msg, why):
    global skipped
    skipped += 1
    print('  --   %s  (%s)' % (msg, why))


def read(p):
    if not os.path.isfile(p):
        return ''
    with open(p, encoding='utf-8-sig', errors='replace') as f:
        return f.read().replace('\r\n', '\n')


def head(t):
    print('')
    print('=' * 74)
    print(t)
    print('=' * 74)








head('1. ON DISK')
for f in ('fatca/__init__.py', 'fatca/apps.py', 'fatca/models.py', 'fatca/forms.py', 'fatca/views.py',
          'fatca/urls.py', 'fatca/migrations/0001_initial.py', 'fatca/management/commands/fatca_seed_countries.py',
          'fatca/templates/fatca/index.html', 'fatca/templates/fatca/country_list.html',
          'fatca/templates/fatca/country_form.html', 'pages/help_content/fatca.html'):
    ok(os.path.isfile(J(ROOT, f)), 'shipped: %s' % f)
ok('"fatca",' in read(J(ROOT, 'mysite/settings.py')), 'fatca is an installed app')
ok('path("fatca/", include("fatca.urls"))' in read(J(ROOT, 'mysite/urls.py')), 'mounted at /fatca/')
ok("('fatca', 'auth.can_access_crs')" in read(J(ROOT, 'pages/middleware.py')), 'the URL gate: /fatca needs can_access_crs, as /crs/')
P = read(J(ROOT, 'pages/templates/personal.html'))
ok("{% url 'fatca:index' %}" in P and P.index("CRS Reporting") < P.index("FATCA Reporting") < P.index('{% endif %}', P.index("FATCA Reporting")),
   'the FATCA tile sits beside CRS, under the same permission')
CL = read(J(ROOT, 'crs/templates/crs/country_list.html'))
FL = read(J(ROOT, 'fatca/templates/fatca/country_list.html'))
ok('alv-table crs-country-table' in FL and 'viewCountryModal' in FL and FL.count('icon-action-btn') == CL.count('icon-action-btn'),
   'the FATCA country list is the CRS one: same table, pop-up and actions')
ok('FATCA Rules' in FL and 'vc_iga' in FL and 'vc_strategy' not in FL and "/fatca/countries/" in FL,
   '  with FATCA Rules in place of the Receiving Country Strategy')
FI = read(J(ROOT, 'fatca/templates/fatca/index.html'))
ok('crs-panel' in FI and "{% url 'crs:fi_list' %}" in FI and FI.count('coming-soon') >= 3,
   'the FATCA home is the CRS one: Reporting FIs opens the shared list; Submissions and Workbooks not open yet')
H = read(J(ROOT, 'pages/help_content/fatca.html'))
ok('data-module-slug="fatca"' in H and 'data-module-slug="fatca_country_configurations"' in H and 'Model 1' in H,
   'HELP: FATCA Reporting and FATCA Country Configurations')

os.environ.setdefault('SECRET_KEY', 'test-only-not-a-secret')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django                                                 # noqa: E402
django.setup()

head('2. THE FORM AND THE MODEL')
from fatca.forms import FatcaCountryForm                      # noqa: E402
from fatca.models import FatcaCountryConfiguration as FC      # noqa: E402
from crs.forms import CountryConfigurationForm                # noqa: E402
ok(issubclass(FatcaCountryForm, CountryConfigurationForm), 'the FATCA form is the CRS form (its checks inherited)')
base = dict(country_code='zz', country_name='Testland', is_active='on', schema_version='2.0.1', iga_model='1',
            files_go_to='Tax office', placeholder_tins='222222222, 333333333', default_currency='eur',
            tin_regex=r'^[0-9]{9}$', message_ref_id_template='[GIIN]_[YEAR]_[UUID]', fi_doc_ref_id_template='[GIIN].[UUID]',
            account_doc_ref_id_template='[GIIN].[UUID]', output_filename_template='[GIIN]_FATCA_[YEAR].xml',
            amount_decimals='2', deadline_day='30', deadline_month='6', authority_notes='')
f = FatcaCountryForm(base)
ok(f.is_valid() and f.cleaned_data['country_code'] == 'ZZ' and f.cleaned_data['default_currency'] == 'EUR',
   'a good row: code and currency upper-cased (CRS checks)', getattr(f, 'errors', ''))
f = FatcaCountryForm(dict(base, schema_version='3.0'))
ok(not f.is_valid() and 'schema_version' in f.errors, 'schema 3.0 refused - FATCA XML is 2.0.1 or 2.0')
f = FatcaCountryForm(dict(base, placeholder_tins='222222222, 12345'))
ok(not f.is_valid() and 'placeholder_tins' in f.errors, 'a placeholder code that is not 9 digits is refused')
f = FatcaCountryForm(dict(base, deadline_month=''))
ok(not f.is_valid(), 'a deadline needs both day and month (CRS check)')
ok(FC(placeholder_tins='222222222,\n333333333').placeholder_list == ['222222222', '333333333'],
   'placeholder codes read as a list')
ok(FC(deadline_day=30, deadline_month=6).deadline_label == '30 June (following year)', 'deadline label as CRS')

head('3. DRIVEN')
have_db = False
try:
    from django.db import transaction
    from django.test import Client
    from django.core.management import call_command
    from django.contrib.auth.models import User, Permission
    from pages.models import UserProfile
    from pages.workspace import ensure_workspace
    from crs.models import CountryConfiguration
    FC.objects.exists()
    have_db = True
except Exception as e:                                        # noqa: BLE001
    skip('section 3', 'the database would not start: %s' % str(e).split('\n')[0][:80])


class Rollback(Exception):
    """Nothing this suite writes survives it."""


if have_db:
    import io
    from django.conf import settings as _dj
    if 'testserver' not in _dj.ALLOWED_HOSTS and '*' not in _dj.ALLOWED_HOSTS:
        _dj.ALLOWED_HOSTS = list(_dj.ALLOWED_HOSTS) + ['testserver']
    try:
        with transaction.atomic():
            crs_before = list(CountryConfiguration.objects.order_by('pk').values_list('pk', 'country_code', 'updated_at'))
            FC.objects.filter(country_code='CY').delete()
            out = io.StringIO()
            call_command('fatca_seed_countries', stdout=out)
            ok('CY: would be created' in out.getvalue() and not FC.objects.filter(country_code='CY').exists(),
               'SEED: a dry run by default - says Cyprus would be created, writes nothing')
            out = io.StringIO()
            call_command('fatca_seed_countries', apply=True, stdout=out)
            cy = FC.objects.filter(country_code='CY').first()
            ok(cy and cy.iga_model == '1' and cy.schema_version == '2.0.1' and cy.deadline_label.startswith('30 June')
               and 'Tax Department' in cy.files_go_to, 'SEED --apply: Cyprus, Model 1, v2.0.1, 30 June, the Tax Department')
            out = io.StringIO()
            call_command('fatca_seed_countries', apply=True, stdout=out)
            ok('no change' in out.getvalue() and FC.objects.count() >= 1, 'SEED again: no change (idempotent)')
            ok(list(CountryConfiguration.objects.order_by('pk').values_list('pk', 'country_code', 'updated_at')) == crs_before,
               'the CRS country configurations are untouched')

            acc = Permission.objects.get(codename='can_access_crs', content_type__app_label='auth')
            edit = Permission.objects.get(codename='can_edit_crs', content_type__app_label='auth')
            u = User.objects.create_user('ra51fatca', 'ra51fatca@example.com', 'x')
            u.user_permissions.add(acc, edit)
            UserProfile.objects.update_or_create(user=u, defaults={'workspace': ensure_workspace(u)})
            A = Client(SERVER_NAME='localhost')
            A.force_login(u)
            v = User.objects.create_user('ra51view', 'ra51view@example.com', 'x')
            v.user_permissions.add(acc)
            UserProfile.objects.update_or_create(user=v, defaults={'workspace': ensure_workspace(v)})
            V = Client(SERVER_NAME='localhost')
            V.force_login(v)
            n = User.objects.create_user('ra51none', 'ra51none@example.com', 'x')
            UserProfile.objects.update_or_create(user=n, defaults={'workspace': ensure_workspace(n)})
            N = Client(SERVER_NAME='localhost')
            N.force_login(n)

            h = A.get('/personal/?tab=compliance').content.decode('utf-8')
            ok('FATCA Reporting' in h and '/fatca/' in h, 'PERSONAL: the FATCA Reporting tile under Compliance')
            r = A.get('/fatca/')
            h = r.content.decode('utf-8')
            ok(r.status_code == 200 and 'FATCA REPORTING' in h and '/fatca/countries/' in h and '/crs/fis/' in h,
               'HOME: the four tiles; Reporting FIs opens the shared CRS list')
            ok('fatcaHelpModal' in h and 'What is the FATCA Reporting module?' in h, '  its Help')
            r = N.get('/fatca/')
            ok(r.status_code in (302, 403), 'a user without CRS access cannot open FATCA (%s)' % r.status_code)
            h = A.get('/fatca/countries/').content.decode('utf-8')
            ok('FATCA COUNTRY CONFIGURATIONS' in h and 'Cyprus' in h and 'FATCA XML v2.0.1' in h and 'Model 1' in h,
               'COUNTRIES: Cyprus, its schema and FATCA Rules in the pop-up')
            ok('/fatca/countries/%d/edit/' % cy.pk in h, '  with Edit for an editor')
            h = V.get('/fatca/countries/').content.decode('utf-8')
            ok('/fatca/countries/%d/edit/' % cy.pk not in h and V.get('/fatca/countries/add/').status_code == 403,
               '  a viewer sees no Edit and cannot add')
            r = A.post('/fatca/countries/add/', dict(base, country_code='gr', country_name='Greece', iga_model='1'))
            gr = FC.objects.filter(country_code='GR').first()
            ok(r.status_code == 302 and gr and gr.placeholder_tins == '222222222, 333333333', 'ADD: Greece added')
            r = A.post('/fatca/countries/%d/edit/' % gr.pk, dict(base, country_code='XX', country_name='Hellas'))
            gr.refresh_from_db()
            ok(r.status_code == 302 and gr.country_code == 'GR' and gr.country_name == 'Hellas',
               'EDIT: saved; the code cannot change')
            ok(A.get('/fatca/countries/%d/delete/' % gr.pk).status_code == 405, 'DELETE: POST only')
            r = A.post('/fatca/countries/%d/delete/' % gr.pk)
            ok(r.status_code == 302 and not FC.objects.filter(pk=gr.pk).exists(), 'DELETE: gone')
            h = A.get('/fatca/countries/%d/edit/' % cy.pk).content.decode('utf-8')
            ok('FATCA Rules' in h and 'name="iga_model"' in h and 'name="placeholder_tins"' in h
               and 'receiving_country_strategy' not in h, 'FORM: the CRS form with FATCA Rules')
            raise Rollback
    except Rollback:
        pass

head('4. REGISTERED')
import alv_rounds as RR                                       # noqa: E402
ok(SUFFIX in RR.ROUNDS, '%s is in alv_rounds.ROUNDS' % SUFFIX)
ok("'%s'" % ME in read(J(ROOT, PS1)), 'on the push gate suite list')
ok(os.path.isfile(J(ROOT, PATCHER)), 'the patcher is on disk')

print('')
print('=' * 74)
print('%d passed, %d failed, %d skipped' % (passed, failed, skipped))
print('=' * 74)
sys.exit(1 if failed else 0)
