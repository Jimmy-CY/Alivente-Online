"""test_rb01_finish.py - RB01, 20 Dec 2026.

The last release of the one-app plan: Passports' renewals one at a time
with "1 of N" (Demetri: "I want it then to say '1 of 4' or something"),
and Recipes reminders each evening - tomorrow's meals and what to defrost -
to everyone on the meal plan (Demetri: "Everyone on that meal plan").

    python test_rb01_finish.py
"""
import datetime as dt
import os
import sys
from unittest import mock

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402
from django.utils import timezone  # noqa: E402

from hub import notify as N  # noqa: E402
from hub import recipe_reminders as MR  # noqa: E402
from pages import meal_calendar as MC  # noqa: E402
from pages.models import Ingredient, IngredientCategory, MealEntry, Passport, Recipe, RecipeIngredient  # noqa: E402
from pages.workspace import ensure_workspace  # noqa: E402

TODAY = timezone.localdate()


def _user(name, *perms):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123')
    for p in perms:
        u.user_permissions.add(Permission.objects.get(codename=p))
    return User.objects.get(pk=u.pk)


class Renewals(TestCase):
    def test_one_of_n(self):
        u = _user('papa', 'can_access_passports', 'can_edit_passports')
        self.client.force_login(u)
        ws = ensure_workspace(u)
        for i, (h, days) in enumerate([('Erene', 20), ('Demetri', 84), ('Angy', 120), ('Alexandra', 3000)]):
            Passport.objects.create(workspace=ws, holder_name=h, document_type='passport', document_number='X%d' % i,
                                    country_of_issue='Greece', expiry_date=TODAY + dt.timedelta(days=days))
        r = self.client.get('/app/passports/')
        self.assertContains(r, '1 of 3')
        self.assertContains(r, 'aria-roledescription="slide"', count=3)
        html = r.content.decode()
        self.assertLess(html.index('Renew Erene'), html.index('Renew Demetri'))
        self.assertLess(html.index('Renew Demetri'), html.index('Renew Angy'))
        self.assertNotIn('Renew Alexandra', html)

    def test_one_needs_no_counter(self):
        u = _user('p2', 'can_access_passports')
        self.client.force_login(u)
        Passport.objects.create(workspace=ensure_workspace(u), holder_name='Erene', document_type='passport',
                                document_number='X', country_of_issue='Greece', expiry_date=TODAY + dt.timedelta(days=20))
        r = self.client.get('/app/passports/')
        self.assertContains(r, 'Renew Erene')
        self.assertNotContains(r, 'class="due-nav"')


class RecipeReminders(TestCase):
    def setUp(self):
        self.papa = _user('papa', 'can_access_recipes')
        self.angy = _user('angy', 'can_access_recipes')
        self.cal = MC.own(self.papa)
        self.cal.shared_with.add(self.angy)
        meat = IngredientCategory.objects.create(name='Meat & Poultry')
        self.r = Recipe.objects.create(recipe_name='Peri-peri chicken', servings=4)
        RecipeIngredient.objects.create(recipe=self.r, ingredient=Ingredient.objects.create(name='chicken thighs', category=meat), amount=1)
        RecipeIngredient.objects.create(recipe=self.r, ingredient=Ingredient.objects.create(name='lemons'), amount=2)
        self.tomorrow = TODAY + dt.timedelta(days=1)

    def _run(self, hour=19, day=None):
        sent = []
        when = timezone.make_aware(dt.datetime.combine(day or TODAY, dt.time(hour, 5)))
        with mock.patch('hub.notify.send_to_user',
                        lambda u, part, t, b, url, tag: sent.append((u.username, part, t, b, url)) or 1):
            MR.run(when)
        return sent

    def test_everyone_on_the_plan_once(self):
        MealEntry.objects.create(date=self.tomorrow, recipe=self.r, servings=4, calendar=self.cal, created_by=self.papa)
        MealEntry.objects.create(date=self.tomorrow, note='Salad', calendar=self.cal, created_by=self.papa)
        sent = self._run()
        self.assertEqual(sorted(s[0] for s in sent), ['angy', 'papa'])
        b = sent[0][3]
        self.assertIn('Tomorrow: Peri-peri chicken (4), Salad.', b)
        self.assertIn('Take out to defrost tonight: chicken thighs.', b)
        self.assertNotIn('lemons', b)
        self.assertEqual(sent[0][1], 'recipes')
        self.assertEqual(sent[0][2], 'Defrost tonight')
        self.assertEqual(self._run(), [])

    def test_evening_only_and_access(self):
        MealEntry.objects.create(date=self.tomorrow, note='Eating out', calendar=self.cal, created_by=self.papa)
        self.assertEqual(self._run(hour=9), [])
        self.angy.user_permissions.clear()
        sent = self._run()
        self.assertEqual([s[0] for s in sent], ['papa'])
        self.assertEqual(sent[0][2], 'Tomorrow\u2019s meals')

    def test_nothing_planned_nothing_sent(self):
        self.assertEqual(self._run(), [])

    def test_recipes_switch(self):
        self.assertIn('recipes', [p[0] for p in N.parts_for(self.papa)])



class Search(TestCase):
    def test_best_first_and_why(self):
        from hub import recipes as RS
        stock = Ingredient.objects.create(name='Chicken stock')
        a = Recipe.objects.create(recipe_name='Butternut Soup', servings=6)
        RecipeIngredient.objects.create(recipe=a, ingredient=stock, amount=1)
        b = Recipe.objects.create(recipe_name='Chicken Soup', servings=8)
        RecipeIngredient.objects.create(recipe=b, ingredient=stock, amount=1)
        c = Recipe.objects.create(recipe_name='Soup with Chicken', servings=4)
        got = RS.search('Chicken soup', '')
        self.assertEqual([r.recipe_name for r in got], ['Chicken Soup', 'Soup with Chicken', 'Butternut Soup'])
        self.assertEqual(got[2].why, 'with chicken stock')
        self.assertEqual(got[0].why, '')
        u = _user('cook', 'can_access_recipes')
        self.client.force_login(u)
        r = self.client.get('/app/recipes/', {'q': 'chicken soup'})
        self.assertContains(r, 'With chicken stock')
        html = r.content.decode()
        self.assertLess(html.index('Soup with Chicken'), html.index('Also, through an ingredient'))
        self.assertLess(html.index('Also, through an ingredient'), html.index('Butternut Soup'))


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
