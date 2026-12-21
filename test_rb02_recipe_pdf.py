"""test_rb02_recipe_pdf.py - RB02, 21 Dec 2026.

Demetri: "I want the ability to be able to forward a recipe from the App
to a Whatsapp or a email, in PDF format". The computer's recipe PDF, at the
servings chosen on the phone, sent through the phone's share sheet.

    python test_rb02_recipe_pdf.py
"""
import os
import sys
from decimal import Decimal

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402

from hub import recipes as RS  # noqa: E402
from pages.models import Ingredient, Recipe, RecipeIngredient, RecipeInstruction  # noqa: E402


class RecipePdf(TestCase):
    def setUp(self):
        u = User.objects.create_user('papa', 'p@example.com', 'pw-x-123')
        u.user_permissions.add(Permission.objects.get(codename='can_access_recipes'))
        self.client.force_login(u)
        self.r = Recipe.objects.create(recipe_name='Gemista', servings=6)
        RecipeIngredient.objects.create(recipe=self.r, ingredient=Ingredient.objects.create(name='tomatoes'), amount=4)
        RecipeInstruction.objects.create(recipe=self.r, step_number=1, instruction_text='Bake.')

    def test_pdf_at_the_chosen_servings(self):
        r = self.client.get('/app/recipes/%d/pdf/?s=3' % self.r.recipe_id)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertIn('gemista.pdf', r['Content-Disposition'])
        self.assertTrue(r.content.startswith(b'%PDF'))
        self.r.refresh_from_db()
        self.assertEqual(self.r.servings, 6)                 # never saved

    def test_button_and_amounts(self):
        page = self.client.get('/app/recipes/%d/' % self.r.recipe_id)
        self.assertContains(page, 'Send as PDF by WhatsApp or email')
        self.assertContains(page, '/app/recipes/%d/pdf/' % self.r.recipe_id)
        self.assertEqual(RS.nice(2.0), '2')
        self.assertEqual(RS.nice(1.5), '1\u00bd')
        self.assertEqual(RS.nice(0.333), '\u2153')
        self.assertEqual(RS.nice(float(Decimal('2.4'))), '2.4')

    def test_needs_access(self):
        self.client.force_login(User.objects.create_user('x', 'x@example.com', 'pw-x-123'))
        self.assertEqual(self.client.get('/app/recipes/%d/pdf/' % self.r.recipe_id).status_code, 403)


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
