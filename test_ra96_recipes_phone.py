"""test_ra96_recipes_phone.py - RA96, 20 Dec 2026.

Recipes on the phone in the one Alivente app: find (search by name or
ingredient, quick filters, today's meal from the plan, favourites, cooked
lately), one recipe (servings, nutrition, pantry ticks, your own favourite),
cook mode (steps, the ingredients each uses, timers) and "I cooked it".

    python test_ra96_recipes_phone.py
"""
import datetime as dt
import os
import sys
from decimal import Decimal

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402
from django.utils import timezone  # noqa: E402

from hub import recipes as RS  # noqa: E402
from pages import meal_calendar as MC  # noqa: E402
from pages.models import (CustomProtein, Ingredient, MealEntry, MeasurementUnit,  # noqa: E402
                          PantryStaple, Recipe, RecipeCook, RecipeFavourite,
                          RecipeIngredient, RecipeInstruction)

TODAY = timezone.localdate()


def _user(name, *perms):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123')
    for p in perms:
        u.user_permissions.add(Permission.objects.get(codename=p))
    return User.objects.get(pk=u.pk)


class Base(TestCase):
    def setUp(self):
        self.u = _user('papa', 'can_access_recipes')
        self.client.force_login(self.u)
        g = MeasurementUnit.objects.create(name='gram', abbreviation='g', unit_type='weight')
        self.r = Recipe.objects.create(recipe_name='Gemista', prep_time=30, cook_time=50, servings=6,
                                       is_vegetarian=True)
        self.rice = Ingredient.objects.create(name='long-grain rice')
        RecipeIngredient.objects.create(recipe=self.r, ingredient=Ingredient.objects.create(name='large tomatoes'),
                                        amount=4, ingredient_order=0)
        RecipeIngredient.objects.create(recipe=self.r, ingredient=self.rice, amount=Decimal('200'), unit=g,
                                        ingredient_order=1)
        RecipeInstruction.objects.create(recipe=self.r, step_number=1, instruction_text='Scoop out the large tomatoes.')
        RecipeInstruction.objects.create(recipe=self.r, step_number=2,
                                         instruction_text='Bake for 50-60 minutes with the rice.')
        self.quick = Recipe.objects.create(recipe_name='Toast', total_time=10, servings=1)


class Find(Base):
    def test_home_tonight_favourites_lately(self):
        MealEntry.objects.create(date=TODAY, recipe=self.r, servings=6, calendar=MC.own(self.u), created_by=self.u)
        RecipeFavourite.objects.create(user=self.u, recipe=self.quick)
        RecipeCook.objects.create(user=self.u, recipe=self.quick, cooked_on=TODAY)
        r = self.client.get('/app/recipes/')
        self.assertContains(r, 'Today &middot; on the plan')
        self.assertContains(r, '/app/recipes/%d/cook/?s=6' % self.r.recipe_id)
        self.assertContains(r, 'Favourites')
        self.assertContains(r, 'Cooked once')

    def test_someone_elses_plan_is_not_mine(self):
        other = _user('x', 'can_access_recipes')
        MealEntry.objects.create(date=TODAY, recipe=self.r, calendar=MC.own(other), created_by=other)
        self.assertNotContains(self.client.get('/app/recipes/'), 'on the plan')

    def test_search_by_name_or_ingredient_and_filters(self):
        self.assertContains(self.client.get('/app/recipes/', {'q': 'rice'}), 'Gemista')
        self.assertContains(self.client.get('/app/recipes/', {'q': 'gem'}), '1 recipe<')
        r = self.client.get('/app/recipes/', {'f': 'quick'})
        self.assertContains(r, 'Toast')
        self.assertNotContains(r, '>Gemista<')
        self.assertContains(self.client.get('/app/recipes/', {'f': 'veg'}), 'Gemista')
        p = CustomProtein.objects.create(name='Chicken')
        self.quick.proteins.add(p)
        self.assertContains(self.client.get('/app/recipes/'), '?f=p%d' % p.pk)
        self.assertContains(self.client.get('/app/recipes/', {'q': 'nothingatall'}), 'Nothing matches')

    def test_needs_access(self):
        self.client.force_login(_user('nobody'))
        self.assertEqual(self.client.get('/app/recipes/').status_code, 403)


class OneRecipe(Base):
    def test_page(self):
        PantryStaple.objects.create(user=self.u, ingredient=self.rice)
        r = self.client.get('/app/recipes/%d/' % self.r.recipe_id)
        self.assertContains(r, 'in pantry', count=1)
        self.assertContains(r, 'data-amt="200')
        self.assertContains(r, '1 h 20')
        self.assertContains(r, 'Start cooking')

    def test_favourite_is_mine(self):
        url = '/app/recipes/%d/favourite/' % self.r.recipe_id
        self.assertEqual(self.client.post(url).json(), {'favourite': True})
        self.assertTrue(RecipeFavourite.objects.filter(user=self.u, recipe=self.r).exists())
        self.assertEqual(self.client.post(url).json(), {'favourite': False})

    def test_cooked(self):
        r = self.client.post('/app/recipes/%d/cooked/' % self.r.recipe_id, {'rating': '4', 'note': ' More  mint '})
        self.assertRedirects(r, '/app/recipes/%d/' % self.r.recipe_id, fetch_redirect_response=False)
        c = RecipeCook.objects.get()
        self.assertEqual((c.user, c.rating, c.note, c.cooked_on), (self.u, 4, 'More mint', TODAY))
        self.assertContains(self.client.get('/app/recipes/%d/' % self.r.recipe_id), 'Cooked 1&times;')


class Cook(Base):
    def test_cook_mode(self):
        r = self.client.get('/app/recipes/%d/cook/?s=3' % self.r.recipe_id)
        self.assertContains(r, '"mins": 60')
        self.assertContains(r, '"uses": ["large tomatoes"]')
        self.assertContains(r, 'wakeLock')
        self.assertContains(r, '3 / 6')

    def test_step_minutes(self):
        S = lambda t, e=None: RecipeInstruction(instruction_text=t, time_estimate=e)  # noqa: E731
        self.assertEqual(RS.step_minutes(S('Simmer 10-12 minutes')), 12)
        self.assertEqual(RS.step_minutes(S('Rest for 1.5 hours')), 90)
        self.assertEqual(RS.step_minutes(S('Chop', 7)), 7)
        self.assertIsNone(RS.step_minutes(S('Chop the onion')))
        self.assertEqual(RS.hm(80), '1 h 20')
        self.assertEqual(RS.hm(45), '45 min')

    def test_tile(self):
        from hub import parts
        MealEntry.objects.create(date=TODAY, recipe=self.r, calendar=MC.own(self.u), created_by=self.u)
        t = [x for x in parts.tiles(self.u) if x['key'] == 'recipes'][0]
        self.assertEqual(t['line'], 'Today: Gemista')


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
