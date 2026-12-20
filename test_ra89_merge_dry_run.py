"""test_ra89_merge_dry_run.py - RA89, 20 Dec 2026.

merge_duplicate_ingredients --dry-run reports the real merge and keeps
nothing; without it, the duplicate is merged. A recipe listing both is
named.

    python test_ra89_merge_dry_run.py
"""
import io
import os
import sys

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import User  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402

from pages.models import (Ingredient, PantryStaple, Recipe,  # noqa: E402
                          RecipeIngredient)


class MergeDryRun(TestCase):
    def setUp(self):
        self.u = User.objects.create_user('papa', 'p@example.com', 'pw-x-1')
        self.src = Ingredient.objects.create(
            ingredient_id=154, name="Nando's Lemon And Herb Sauce")
        self.tgt = Ingredient.objects.create(
            ingredient_id=264, name="Nando's Lemon & Herb Sauce",
            fdc_id=0, nutrition_source='manual')
        self.r1 = Recipe.objects.create(recipe_name='Peri chicken', servings=4)
        self.r2 = Recipe.objects.create(recipe_name='Both sauces', servings=2)
        RecipeIngredient.objects.create(recipe=self.r1, ingredient=self.src,
                                        amount=2)
        RecipeIngredient.objects.create(recipe=self.r2, ingredient=self.src,
                                        amount=1)
        RecipeIngredient.objects.create(recipe=self.r2, ingredient=self.tgt,
                                        amount=1)
        PantryStaple.objects.create(user=self.u, ingredient=self.src)
        PantryStaple.objects.create(user=self.u, ingredient=self.tgt)

    def _run(self, *args):
        out = io.StringIO()
        call_command('merge_duplicate_ingredients', *args, stdout=out)
        return out.getvalue()

    def test_dry_run_reports_and_keeps_nothing(self):
        out = self._run('--dry-run')
        self.assertIn('DRY RUN, nothing will be kept', out)
        self.assertIn('Database:', out)
        self.assertIn("Keep 264", out)
        self.assertIn('RecipeIngredient.ingredient: repointed 2', out)
        self.assertIn('PantryStaple.ingredient: repointed 0, dropped 1', out)
        self.assertIn('Recipe %s lists both' % self.r2.pk, out)
        self.assertIn('rolled back', out)
        self.assertTrue(Ingredient.objects.filter(pk=154).exists())
        self.assertEqual(RecipeIngredient.objects.filter(
            ingredient_id=154).count(), 2)
        self.assertEqual(PantryStaple.objects.count(), 2)

    def test_merge_without_dry_run(self):
        out = self._run()
        self.assertNotIn('rolled back', out)
        self.assertFalse(Ingredient.objects.filter(pk=154).exists())
        self.assertEqual(RecipeIngredient.objects.filter(
            ingredient_id=264).count(), 3)
        self.assertEqual(PantryStaple.objects.count(), 1)
        self.assertIn('Skipping', self._run('--dry-run'))   # idempotent

    def test_hand_entered_nutrition_keeps_fdc_id_zero(self):
        # 20 Dec 2026: fdc_id 0 is the marker for nutrition entered by hand
        # (nutrition.py saves it, and "mapped" means fdc_id is not null),
        # so it is not cleaned to NULL.
        self._run()
        t = Ingredient.objects.get(pk=264)
        self.assertEqual((t.fdc_id, t.nutrition_source), (0, 'manual'))


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
