"""test_rb05_wcim.py - RB05, 21 Dec 2026.

What can I make? in three guided steps, on the phone (/app/recipes/fridge/)
and on the computer (/recipes/wcim/): 1 the main thing, 2 which cut, 3 what
else - then the recipes in three groups by what is missing (none / 1-2 /
3+). A cut you didn't tick is a swap, not missing; pantry staples count
quietly; "Last time" brings the last selection back.

    python test_rb05_wcim.py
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

APP = '/app/recipes/fridge/'
PC = '/recipes/wcim/'


class Wcim(TestCase):
    def setUp(self):
        self.u = User.objects.create_user('papa', 'p@example.com', 'pw-x-123')
        self.u.user_permissions.add(Permission.objects.get(codename='can_access_recipes'))
        self.client.force_login(self.u)
        I = lambda n: Ingredient.objects.create(name=n, idf=1.0)  # noqa: E731,E741
        self.thighs, self.breast = I('Chicken thighs, boneless skinless'), I('Chicken breasts')
        self.lemon, self.flour, self.butter, self.salt = I('Lemons'), I('Flour'), I('Butter'), I('Salt')
        self.cream, self.spinach, self.oregano = I('Cream'), I('Spinach'), I('Oregano')
        self.pitta, self.tzatziki, self.peppers = I('Pitta'), I('Tzatziki'), I('Red peppers')
        for x in (self.flour, self.butter, self.salt):
            PantryStaple.objects.create(user=self.u, ingredient=x)

        def R(name, *ings):
            r = Recipe.objects.create(recipe_name=name, servings=4)
            for i in ings:
                RecipeIngredient.objects.create(recipe=r, ingredient=i, amount=1)
            return r
        R('Creamy chicken and spinach', self.thighs, self.cream, self.spinach, self.salt)
        R('Chicken breast bake', self.breast, self.cream, self.spinach, self.butter)
        R('Lemon chicken', self.thighs, self.cream, self.oregano)
        R('Chicken souvlaki', self.thighs, self.pitta, self.tzatziki, self.peppers)
        R('Shortbread', self.flour, self.butter)
        self.sel = {'main': 'chicken', 'c': [self.thighs.ingredient_id],
                    'x': [self.cream.ingredient_id, self.spinach.ingredient_id]}

    def _q(self, **more):
        return F.Pick(self.sel).query(**more)

    # ---- the phone -----------------------------------------------------------
    def test_step1_the_main_thing(self):
        r = self.client.get(APP)
        self.assertContains(r, 'Step 1 of 3')
        self.assertContains(r, 'What&rsquo;s the main thing?')
        self.assertContains(r, '4 recipes')                 # chicken
        self.assertContains(r, 'Surprise me')
        self.assertNotContains(r, 'Shortbread')

    def test_step2_which_chicken(self):
        r = self.client.get(APP + '?main=chicken')
        self.assertContains(r, 'Which chicken?')
        self.assertContains(r, 'Any chicken')
        self.assertContains(r, 'Chicken thighs, boneless skinless')
        self.assertContains(r, 'Chicken breasts')
        self.assertNotContains(r, '>Lemons<')

    def test_step3_often_used_with(self):
        r = self.client.get(APP + '?main=chicken&step=3&c=%d' % self.thighs.ingredient_id)
        html = r.content.decode()
        self.assertIn('Often used with chicken', html)
        self.assertIn('Cream', html)
        self.assertNotIn('>Salt', html)                     # a pantry staple
        self.assertNotIn('Chicken breasts <small>', html)   # the main thing itself
        self.assertIn('You have </em><strong>chicken thighs, boneless skinless', html)

    def test_three_groups_by_what_is_missing(self):
        res = F.results(self.u, F.Pick(self.sel))
        names = {k: [x['recipe'].recipe_name for x in v] for k, v in res.items()}
        self.assertEqual(names['now'], ['Creamy chicken and spinach', 'Chicken breast bake'])
        self.assertEqual(names['almost'], ['Lemon chicken'])
        self.assertEqual(names['shop'], ['Chicken souvlaki'])
        r = self.client.get(APP + '?' + self._q(step='r'))
        self.assertContains(r, 'Make it now')
        self.assertContains(r, 'Almost there')
        self.assertContains(r, 'Worth a shop')
        self.assertContains(r, 'Missing: oregano')
        self.assertContains(r, 'Missing: pitta, tzatziki, red peppers')
        self.assertNotContains(r, 'Shortbread')

    def test_a_cut_you_didnt_tick_is_a_swap_not_missing(self):
        r = self.client.get(APP + '?' + self._q(step='r'))
        self.assertContains(r, 'Swap: chicken breasts \u2013 you have chicken thighs, boneless skinless')
        res = F.results(self.u, F.Pick(self.sel))
        bake = [x for x in res['now'] if x['recipe'].recipe_name == 'Chicken breast bake'][0]
        self.assertEqual(bake['missing'], [])

    def test_any_chicken_has_no_swaps(self):
        res = F.results(self.u, F.Pick({'main': 'chicken', 'any': '1', 'x': self.sel['x']}))
        self.assertFalse(any(x['swaps'] for v in res.values() for x in v))
        r = self.client.get(APP + '?main=chicken&step=r')     # nothing ticked = any
        self.assertContains(r, 'any chicken')

    def test_pantry_staples_never_missing(self):
        res = F.results(self.u, F.Pick(self.sel))
        self.assertFalse(any('Salt' in x['missing'] or 'Butter' in x['missing'] for v in res.values() for x in v))

    def test_last_time(self):
        self.client.get(APP + '?' + self._q(step='r'))
        r = self.client.get(APP)
        self.assertContains(r, 'Last time: chicken thighs, boneless skinless, cream, spinach')

    def test_dessert_and_anything(self):
        r = self.client.get(APP + '?main=anything&step=r')
        self.assertNotContains(r, 'Shortbread')              # uses nothing you ticked
        r = self.client.get(APP + '?main=anything&step=r&x=%d' % self.cream.ingredient_id)
        self.assertContains(r, 'Lemon chicken')

    # ---- the computer --------------------------------------------------------
    def test_computer_steps(self):
        r = self.client.get(PC)
        self.assertContains(r, 'WHAT CAN I MAKE?')
        self.assertContains(r, 'What&rsquo;s the main thing?')
        r = self.client.post(PC, {'main': 'chicken'})
        self.assertRedirects(r, PC + '?main=chicken', fetch_redirect_response=False)
        r = self.client.get(PC + '?main=chicken')
        self.assertContains(r, 'WHICH CHICKEN?')
        self.assertContains(r, 'Chicken breasts')
        r = self.client.post(PC, {'main': 'vegetarian'})
        self.assertRedirects(r, '/recipes/wcim/extras/?main=vegetarian', fetch_redirect_response=False)

    def test_computer_step3_and_results(self):
        r = self.client.get('/recipes/wcim/extras/?' + self._q())
        self.assertContains(r, 'WHAT ELSE DO YOU HAVE?')
        self.assertContains(r, 'Often used with chicken')
        self.assertContains(r, 'Make it now')
        self.assertContains(r, 'Missing: oregano')
        r = self.client.get('/recipes/wcim/extras/?' + self._q(part='1'))
        self.assertContains(r, 'data-wcim-groups')
        self.assertNotContains(r, 'WHAT ELSE DO YOU HAVE?')
        r = self.client.get('/recipes/wcim/results/?' + self._q())
        self.assertContains(r, 'RESULTS')
        self.assertContains(r, 'Chicken souvlaki')
        self.assertEqual(self.client.session['wcim_extras'],
                         sorted([self.thighs.ingredient_id, self.cream.ingredient_id, self.spinach.ingredient_id]))


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
