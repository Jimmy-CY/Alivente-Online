"""test_ra88_cleanup.py - RA88, 19 Dec 2026. Clean-up guards.

    - finance._val_div caught InvalidOperation without importing it: a
      valuation that is not a number raised NameError (a 500) instead of
      giving no figure.
    - lease_template set rental_amount, communal_expenses and
      security_deposit twice; the later, formatted values won.
    - No dictionary in the apps repeats a key; every {% url 'name' %} in the
      templates names a real route.

    python test_ra88_cleanup.py
"""
import ast
import glob
import os
import re
import sys

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.test import SimpleTestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402
from django.urls import get_resolver  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
APPS = ('acquisitions', 'crs', 'dac6', 'dac8', 'fatca', 'mysite', 'pages',
        'passkeys', 'study', 'travel', 'wellness')


def _py_files():
    for app in APPS:
        for p in glob.glob(os.path.join(ROOT, app, '**', '*.py'),
                           recursive=True):
            if os.sep + 'migrations' + os.sep not in p:
                yield p


class Cleanup(SimpleTestCase):
    def test_val_div_survives_a_value_that_is_not_a_number(self):
        from pages.views.finance import _val_div
        self.assertIsNone(_val_div('not a number', 2))
        self.assertEqual(_val_div(10, 4), 2.5)

    def test_no_dictionary_repeats_a_key(self):
        dups = []
        for p in _py_files():
            with open(p, encoding='utf-8-sig') as fh:
                tree = ast.parse(fh.read())
            for n in ast.walk(tree):
                if isinstance(n, ast.Dict):
                    seen = set()
                    for k in n.keys:
                        if isinstance(k, ast.Constant):
                            if k.value in seen:
                                dups.append('%s:%d %r' % (
                                    os.path.relpath(p, ROOT), k.lineno,
                                    k.value))
                            seen.add(k.value)
        self.assertEqual(dups, [])

    def test_lease_amounts_keep_their_thousand_separators(self):
        src = open(os.path.join(ROOT, 'pages', 'views', 'lease_template.py'),
                   encoding='utf-8').read()
        self.assertIn("'rental_amount': f'{_n(monthly_rent)}',", src)
        self.assertEqual(src.count("'rental_amount':"), 1)

    def test_every_url_name_in_the_templates_exists(self):
        names = set()

        def walk(r, ns=''):
            for p in r.url_patterns:
                if hasattr(p, 'url_patterns'):
                    walk(p, ns + p.namespace + ':' if p.namespace else ns)
                elif p.name:
                    names.add(ns + p.name)
        walk(get_resolver())
        missing = []
        files = glob.glob(os.path.join(ROOT, '**', 'templates', '**',
                                       '*.html'), recursive=True)
        files += glob.glob(os.path.join(ROOT, 'pages', 'help_content',
                                        '*.html'))
        tag = re.compile(r"{%\s*url\s+['\"]([^'\"]+)['\"](\s|%)")
        for f in files:
            if 'venv' in f or '.bak' in f:
                continue
            with open(f, encoding='utf-8', errors='replace') as fh:
                for m in tag.finditer(fh.read()):
                    if m.group(1) not in names:
                        missing.append('%s: %s' % (os.path.relpath(f, ROOT),
                                                   m.group(1)))
        self.assertEqual(missing, [])


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
