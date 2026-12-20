"""test_ra97_plan_shopping.py - RA97, 20 Dec 2026.

The meal plan and the shopping list on the phone: the next seven days of
the person's plan (or one shared with them), adding a recipe or a note,
one meal's servings / move / remove, stamping a menu, and the shopping list
by aisle - the planner's amounts, lines it could only warn about counted
too, pantry staples left out - with ticks kept per plan and shared.

    python test_ra97_plan_shopping.py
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

from hub import recipe_plan as RP  # noqa: E402
from hub.models import ShopTick  # noqa: E402
from pages import meal_calendar as MC  # noqa: E402
from pages.models import (Ingredient, IngredientCategory, MealEntry, MeasurementUnit,  # noqa: E402
                          Menu, MenuItem, PantryStaple, Recipe, RecipeIngredient)

TODAY = timezone.localdate()


def _user(name, *perms):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123')
    for p in perms:
        u.user_permissions.add(Permission.objects.get(codename=p))
    return User.objects.get(pk=u.pk)


class Base(TestCase):
    def setUp(self):
        self.u = _user('papa', 'can_access_recipes', 'can_edit_recipes')
        self.client.force_login(self.u)
        self.cal = MC.own(self.u)
        g = MeasurementUnit.objects.create(name='gram', abbreviation='g', unit_type='weight')
        veg = IngredientCategory.objects.create(name='Fruit & veg')
        self.rice = Ingredient.objects.create(name='rice', default_unit=g)
        self.oil = Ingredient.objects.create(name='olive oil')
        self.r = Recipe.objects.create(recipe_name='Gemista', servings=6)
        RecipeIngredient.objects.create(recipe=self.r, ingredient=Ingredient.objects.create(name='tomatoes', category=veg),
                                        amount=4, ingredient_order=0)
        RecipeIngredient.objects.create(recipe=self.r, ingredient=self.rice, amount=200, unit=g, ingredient_order=1)
        RecipeIngredient.objects.create(recipe=self.r, ingredient=self.oil, amount=3, unit=g, ingredient_order=2)

    def meal(self, days=0, servings=6, recipe=None, note='', cal=None):
        return MealEntry.objects.create(date=TODAY + dt.timedelta(days=days), recipe=recipe or (None if note else self.r),
                                        note=note, servings=servings, calendar=cal or self.cal, created_by=self.u)


class Plan(Base):
    def test_next_seven_days_from_today(self):
        self.meal(0)
        self.meal(1, note='Eating out')
        self.meal(8)
        r = self.client.get('/app/recipes/plan/')
        self.assertContains(r, 'Next 7 days')
        self.assertContains(r, 'Eating out')
        self.assertContains(r, '2 meals')

    def test_not_someone_elses_plan(self):
        other = _user('o', 'can_access_recipes')
        self.meal(0, cal=MC.own(other), note='SECRET')
        self.assertNotContains(self.client.get('/app/recipes/plan/'), 'SECRET')

    def test_a_shared_plan_can_be_chosen(self):
        other = _user('angy', 'can_access_recipes')
        theirs = MC.own(other)
        theirs.shared_with.add(self.u)
        self.meal(0, cal=theirs, note='Angy dinner')
        r = self.client.get('/app/recipes/plan/', {'calendar': theirs.pk})
        self.assertContains(r, 'Angy dinner')
        self.assertContains(r, 'shared with you')

    def test_add_a_recipe_and_a_note(self):
        d = (TODAY + dt.timedelta(days=2)).isoformat()
        r = self.client.post('/app/recipes/plan/add/', {'d': d, 'recipe_id': self.r.recipe_id})
        e = MealEntry.objects.get()
        self.assertEqual((e.calendar, e.servings, str(e.date)), (self.cal, 6, d))
        self.assertRedirects(r, '/app/recipes/plan/?w=%s' % TODAY.isoformat(), fetch_redirect_response=False)
        self.client.post('/app/recipes/plan/add/', {'d': d, 'note': ' Eating  out '})
        self.assertTrue(MealEntry.objects.filter(note='Eating out', recipe__isnull=True).exists())
        self.assertContains(self.client.get('/app/recipes/plan/add/', {'d': d, 'q': 'tomat'}), 'Gemista')

    def test_meal_servings_move_remove(self):
        e = self.meal(0)
        url = '/app/recipes/plan/meal/%d/' % e.meal_entry_id
        self.assertEqual(self.client.post(url, {'action': 'servings', 'servings': '200'}).json(), {'servings': 99})
        to = (TODAY + dt.timedelta(days=3)).isoformat()
        self.client.post(url, {'action': 'move', 'to': to})
        e.refresh_from_db()
        self.assertEqual(str(e.date), to)
        self.client.post(url, {'action': 'remove'})
        self.assertFalse(MealEntry.objects.exists())

    def test_viewers_cannot_change(self):
        e = self.meal(0)
        self.client.force_login(_user('viewer', 'can_access_recipes'))
        MC.own(User.objects.get(username='viewer'))
        self.cal.shared_with.add(User.objects.get(username='viewer'))
        self.assertEqual(self.client.get('/app/recipes/plan/add/').status_code, 403)
        self.assertEqual(self.client.post('/app/recipes/plan/meal/%d/' % e.meal_entry_id,
                                          {'action': 'remove', 'calendar': self.cal.pk}).status_code, 404)
        self.assertTrue(MealEntry.objects.exists())

    def test_menu(self):
        m = Menu.objects.create(name='Xmas', created_by=self.u)
        MenuItem.objects.create(menu=m, day_index=0, recipe=self.r, servings=10)
        MenuItem.objects.create(menu=m, day_index=1, note='Turkey soup', servings=6)
        self.assertContains(self.client.get('/app/recipes/plan/menu/'), '2 meals over 2 days')
        onto = (TODAY + dt.timedelta(days=4)).isoformat()
        self.client.post('/app/recipes/plan/menu/', {'menu_id': m.menu_id, 'onto': onto})
        self.assertEqual(MealEntry.objects.filter(calendar=self.cal).count(), 2)
        self.assertEqual(str(MealEntry.objects.get(recipe=self.r).date), onto)


class Shopping(Base):
    def test_list_by_aisle_with_pantry_left_out(self):
        self.meal(0, servings=6)
        self.meal(2, servings=3)
        PantryStaple.objects.create(user=self.u, ingredient=self.oil)
        aisles, skipped = RP.shopping_rows(self.cal, TODAY, TODAY + dt.timedelta(days=6), self.u)
        d = {a: {x['name']: x['qty'] for x in items} for a, items in aisles}
        self.assertEqual(d['Fruit & veg']['Tomatoes'], '6')
        self.assertTrue(d['Grains & Pasta']['Rice'].startswith('3'))
        self.assertEqual(skipped, ['olive oil'])
        self.assertTrue(any(x['name'] == 'Olive oil' and x['pantry'] for _, its in aisles for x in its))
        r = self.client.get('/app/recipes/shopping/')
        self.assertContains(r, 'in pantry</span>', count=1)
        self.assertContains(r, '<span data-done>0</span> of 3 ticked')
        self.assertFalse(ShopTick.objects.exists())          # never ticked for you

    def test_ticks_are_shared_on_the_plan(self):
        self.meal(0)
        aisles, _ = RP.shopping_rows(self.cal, TODAY, TODAY + dt.timedelta(days=6), self.u)
        k = aisles[0][1][0]['key']
        self.client.post('/app/recipes/shopping/tick/', {'w': TODAY.isoformat(), 'key': k, 'on': '1'})
        self.assertEqual(ShopTick.objects.get().calendar, self.cal)
        angy = _user('angy', 'can_access_recipes')
        self.cal.shared_with.add(angy)
        self.client.force_login(angy)
        j = self.client.get('/app/recipes/shopping/', {'state': '1', 'calendar': self.cal.pk}).json()
        self.assertEqual(j['ticked'], [k])
        self.client.post('/app/recipes/shopping/tick/', {'w': TODAY.isoformat(), 'key': k, 'on': '0'})
        self.assertFalse(ShopTick.objects.exists())

    def test_amounts(self):
        self.assertEqual(RP._n(Decimal('0.75')), '\u00be')
        self.assertEqual(RP._n(1.5), '1\u00bd')
        self.assertEqual(RP._n(3), '3')
        self.assertEqual(RP._up(Decimal('1.5')), 2)



class Nutrition(Base):
    def test_per_100g(self):
        from pages.models import RecipeNutritionCache
        RecipeNutritionCache.objects.update_or_create(recipe=self.r, defaults=dict(
            calories_per_100g=96, protein_per_100g=Decimal('2.64'), carbs_per_100g=Decimal('13.5'),
            fat_per_100g=Decimal('3.5'), calories_per_serving=412, is_complete=True))
        r = self.client.get('/app/recipes/%d/' % self.r.recipe_id)
        self.assertContains(r, 'Per 100 g')
        self.assertContains(r, '<strong>96</strong>')
        self.assertContains(r, '2.6 g')
        self.assertNotContains(r, '412')


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
