"""test_rb03_fridge.py - RB03, 21 Dec 2026.

What can I make?, from what you have (Demetri: "The what can I make part is
a bit confusing ... like if i choose boneless, skinless thighs instead of
chicken in general??"). RB05 replaced these screens with the guided steps
(test_rb05_wcim.py); what is left here is the grouping by word.

    python test_rb03_fridge.py
"""
import os
import sys

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402

from hub import fridge as F  # noqa: E402
from pages.models import Ingredient, PantryStaple, Recipe, RecipeIngredient  # noqa: E402


class Fridge(TestCase):
    def setUp(self):
        self.u = User.objects.create_user('papa', 'p@example.com', 'pw-x-123')
        self.u.user_permissions.add(Permission.objects.get(codename='can_access_recipes'))
        self.client.force_login(self.u)
        I = lambda n: Ingredient.objects.create(name=n, idf=1.0)  # noqa: E731,E741
        self.thighs, self.breast, self.lemon, self.flour, self.butter = (
            I('Chicken thighs, boneless skinless'), I('Chicken breasts'), I('Lemons'), I('Flour'), I('Butter'))
        for x in (self.flour, self.butter, self.lemon):
            PantryStaple.objects.create(user=self.u, ingredient=x)

        def R(name, *ings):
            r = Recipe.objects.create(recipe_name=name, servings=4)
            for i in ings:
                RecipeIngredient.objects.create(recipe=r, ingredient=i, amount=1)
            return r
        R('Lemon chicken thighs', self.thighs, self.lemon)
        R('Chicken breast salad', self.breast, self.lemon)
        R('Shortbread', self.flour, self.butter)

    def test_groups_by_word(self):
        self.assertTrue(F.in_group('Pork belly', 'pork'))
        self.assertTrue(F.in_group('Prawns, king', 'fish'))
        self.assertFalse(F.in_group('Eggplant', 'eggs'))
        self.assertFalse(F.in_group('Chickpeas', 'chicken'))


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
