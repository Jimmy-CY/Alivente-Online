"""test_rb03_fridge.py - RB03, 21 Dec 2026.

What can I make?, from what you have (Demetri: "The what can I make part is
a bit confusing ... like if i choose boneless, skinless thighs instead of
chicken in general??"): nothing until something is added; only recipes
using what was added; "Any chicken" or a cut, the other cuts as a swap.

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

    def _post(self, **kw):
        return self.client.post('/app/recipes/fridge/', kw)

    def test_nothing_until_something_is_added(self):
        r = self.client.get('/app/recipes/fridge/')
        self.assertContains(r, 'Tell it what you have')
        self.assertNotContains(r, 'Shortbread')

    def test_a_cut_counts_fully_and_other_cuts_as_a_swap(self):
        self._post(action='add', id=self.thighs.ingredient_id)
        r = self.client.get('/app/recipes/fridge/')
        html = r.content.decode()
        self.assertIn('Lemon chicken thighs', html)
        self.assertIn('Chicken breast salad', html)
        self.assertLess(html.index('Lemon chicken thighs'), html.index('Chicken breast salad'))
        self.assertContains(r, 'Swap: Chicken breasts \u2013 you have chicken thighs, boneless skinless')
        self.assertNotContains(r, 'Shortbread')            # uses nothing you added

    def test_any_chicken_counts_every_cut(self):
        self._post(action='add_any', group='chicken')
        rows = F.match(self.u, [], ['chicken'])
        self.assertEqual({x['recipe'].recipe_name: x['pct'] for x in rows},
                         {'Lemon chicken thighs': 100, 'Chicken breast salad': 100})
        r = self.client.get('/app/recipes/fridge/')
        self.assertContains(r, 'Any chicken')
        self.assertNotContains(r, 'Swap:')

    def test_the_chooser(self):
        r = self.client.get('/app/recipes/fridge/?pick=chicken')
        self.assertContains(r, 'Which chicken?')
        self.assertContains(r, 'Any chicken')
        self.assertContains(r, 'Chicken thighs, boneless skinless')
        self.assertContains(r, 'Chicken breasts')
        self.assertNotContains(r, '>Lemons<')

    def test_groups_by_word(self):
        self.assertTrue(F.in_group('Pork belly', 'pork'))
        self.assertTrue(F.in_group('Prawns, king', 'fish'))
        self.assertFalse(F.in_group('Eggplant', 'eggs'))
        self.assertFalse(F.in_group('Chickpeas', 'chicken'))


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
