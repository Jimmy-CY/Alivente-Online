"""test_ra98_fridge_add.py - RA98, 20 Dec 2026.

Recipes on the phone, part three: What can I make? (the computer's engine,
with what is ticked here), the pantry, adding a recipe from a photo or a
web link (read by the computer's reader - a fake here - checked, saved);
and for Passports: Send on every document, and a new scan on its own.

    python test_ra98_fridge_add.py
"""
import io
import os
import sys
from unittest import mock

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
import django  # noqa: E402

django.setup()

import tempfile  # noqa: E402

from django.contrib.auth.models import Permission, User  # noqa: E402
from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from django.test import TestCase, override_settings  # noqa: E402
from django.test.utils import get_runner  # noqa: E402

from hub import recipe_more as RM  # noqa: E402
from pages.models import (Ingredient, Passport, PantryStaple, Recipe,  # noqa: E402
                          RecipeIngredient, RecipeInstruction)
from pages.workspace import ensure_workspace  # noqa: E402

MEDIA = tempfile.mkdtemp(prefix='ra98media')


def _user(name, *perms):
    u = User.objects.create_user(name, '%s@example.com' % name, 'pw-x-123')
    for p in perms:
        u.user_permissions.add(Permission.objects.get(codename=p))
    return User.objects.get(pk=u.pk)


def _jpeg():
    from PIL import Image
    b = io.BytesIO()
    Image.new('RGB', (40, 30), (200, 210, 230)).save(b, 'JPEG')
    return SimpleUploadedFile('p.jpg', b.getvalue(), content_type='image/jpeg')


READ = {'recipe_name': 'Kourabiedes', 'description': 'Butter biscuits', 'servings': 40, 'prep_time': 20,
        'cook_time': 30, 'total_time': None,
        'ingredients': [{'quantity': '250', 'measurement': 'g', 'ingredient': 'butter', 'preparation': 'softened'},
                        {'quantity': '1/2', 'measurement': 'cup', 'ingredient': 'almonds', 'preparation': ''}],
        'instructions': ['Beat the butter.', 'Bake for 20 minutes.']}


class Base(TestCase):
    def setUp(self):
        self.u = _user('papa', 'can_access_recipes', 'can_edit_recipes')
        self.client.force_login(self.u)
        self.tom = Ingredient.objects.create(name='tomatoes', idf=1.0)
        self.rice = Ingredient.objects.create(name='rice', idf=1.0)
        self.r = Recipe.objects.create(recipe_name='Gemista', servings=6, weighted_total=2.0)
        RecipeIngredient.objects.create(recipe=self.r, ingredient=self.tom, amount=4)
        RecipeIngredient.objects.create(recipe=self.r, ingredient=self.rice, amount=200)


class Fridge(Base):
    def test_what_can_i_make(self):
        self.assertContains(self.client.get('/app/recipes/fridge/'), 'Add what you have')
        self.client.post('/app/recipes/fridge/', {'action': 'add', 'id': self.tom.ingredient_id})
        r = self.client.get('/app/recipes/fridge/')
        self.assertContains(r, 'Missing: rice')
        PantryStaple.objects.create(user=self.u, ingredient=self.rice)
        r = self.client.get('/app/recipes/fridge/')
        self.assertContains(r, '100%')
        self.assertContains(r, 'You have everything')
        self.client.post('/app/recipes/fridge/', {'action': 'clear'})
        self.assertNotContains(self.client.get('/app/recipes/fridge/'), '>tomatoes <')

    def test_ingredient_search(self):
        j = self.client.get('/app/recipes/ingredients/', {'q': 'tom'}).json()
        self.assertEqual(j['items'], [{'id': self.tom.ingredient_id, 'name': 'tomatoes'}])
        self.assertEqual(self.client.get('/app/recipes/ingredients/', {'q': 't'}).json(), {'items': []})

    def test_pantry_add_remove(self):
        self.client.get('/app/recipes/pantry/')
        self.client.post('/app/recipes/pantry/', {'action': 'add', 'id': self.rice.ingredient_id})
        self.assertTrue(PantryStaple.objects.filter(user=self.u, ingredient=self.rice).exists())
        self.assertContains(self.client.get('/app/recipes/pantry/'), 'rice')
        self.client.post('/app/recipes/pantry/', {'action': 'remove', 'id': self.rice.ingredient_id})
        self.assertFalse(PantryStaple.objects.filter(user=self.u, ingredient=self.rice).exists())


class AddRecipe(Base):
    def _check_and_save(self, r):
        tid = r['Location'].rstrip('/').rsplit('/', 1)[1]
        page = self.client.get('/app/recipes/add/%s/' % tid)
        self.assertContains(page, 'value="Kourabiedes"')
        self.assertContains(page, 'Bake for 20 minutes.')
        r = self.client.post('/app/recipes/add/%s/' % tid, {
            'recipe_name': 'Kourabiedes', 'servings': '40', 'prep_time': '20', 'cook_time': '30',
            'ing_qty': ['250', '1/2', ''], 'ing_unit': ['g', 'cup', ''], 'ing_name': ['butter', 'almonds', ''],
            'ing_prep': ['softened', '', ''], 'step': ['Beat the butter.', '', 'Bake for 20 minutes.']})
        new = Recipe.objects.get(recipe_name='Kourabiedes')
        self.assertRedirects(r, '/app/recipes/%d/' % new.recipe_id, fetch_redirect_response=False)
        self.assertEqual(new.recipe_ingredients.count(), 2)
        self.assertEqual(list(RecipeInstruction.objects.filter(recipe=new).values_list('step_number', flat=True)), [1, 2])
        self.assertTrue(new.is_ai_imported)
        return new

    def test_from_a_photo(self):
        with mock.patch('pages.views.recipes.ai_extract.extract_recipe_with_ai', return_value=READ) as ai:
            r = self.client.post('/app/recipes/add/', {'how': 'photo', 'photo': _jpeg()})
        self.assertEqual(ai.call_args[0][1], 'jpg')
        self._check_and_save(r)

    def test_from_a_link_uses_the_pages_recipe_data(self):
        html = ('<html><script type="application/ld+json">{"@graph": [{"@type": "Recipe", "name": "Kourabiedes",'
                ' "recipeIngredient": ["250 g butter"], "recipeInstructions": [{"@type": "HowToStep", "text": "Beat"}]}]}'
                '</script><body>ads ads</body></html>')
        with mock.patch.object(RM, 'fetch', return_value=html), \
                mock.patch('pages.views.recipes.ai_extract.extract_recipe_with_ai', return_value=READ) as ai:
            r = self.client.post('/app/recipes/add/', {'how': 'link', 'url': 'Look https://example.com/k (yum)'})
        sent = ai.call_args[0][0]
        self.assertIn('- 250 g butter', sent)
        self.assertIn('1. Beat', sent)
        self.assertNotIn('ads ads', sent)
        self._check_and_save(r)

    def test_only_public_addresses(self):
        for bad in ('http://127.0.0.1/x', 'http://localhost/x', 'ftp://example.com/x', 'http://10.1.2.3/'):
            with self.assertRaises(RM.FetchError):
                RM.fetch(bad)

    def test_a_failed_read_says_so(self):
        from pages.views.recipes.ai_extract import RecipeExtractionError
        with mock.patch('pages.views.recipes.ai_extract.extract_recipe_with_ai',
                        side_effect=RecipeExtractionError('No key on the server.')):
            r = self.client.post('/app/recipes/add/', {'how': 'photo', 'photo': _jpeg()}, follow=True)
        self.assertContains(r, 'No key on the server.')
        self.assertFalse(Recipe.objects.filter(recipe_name='Kourabiedes').exists())

    def test_needs_edit_rights(self):
        self.client.force_login(_user('viewer', 'can_access_recipes'))
        self.assertEqual(self.client.get('/app/recipes/add/').status_code, 403)
        self.assertNotContains(self.client.get('/app/recipes/'), '/app/recipes/add/')



class OneRecipeList(Base):
    def test_shopping_list_for_one_recipe(self):
        PantryStaple.objects.create(user=self.u, ingredient=self.rice)
        page = self.client.get('/app/recipes/%d/' % self.r.recipe_id)
        self.assertContains(page, '/app/recipes/%d/shopping/?s=6' % self.r.recipe_id)
        r = self.client.get('/app/recipes/%d/shopping/?s=3' % self.r.recipe_id)
        self.assertContains(r, 'Gemista, serves 3')
        self.assertContains(r, '>Tomatoes')
        self.assertContains(r, '>2<')                    # 4 tomatoes for 6 -> 2 for 3
        self.assertContains(r, 'in pantry</span>', count=1)
        self.assertNotContains(r, 'class="weeknav"')

@override_settings(MEDIA_ROOT=MEDIA)
class PassportScan(TestCase):
    def setUp(self):
        self.u = _user('papa', 'can_access_passports', 'can_edit_passports')
        self.client.force_login(self.u)
        self.d = Passport.objects.create(workspace=ensure_workspace(self.u), holder_name='Erene',
                                         document_type='passport', document_number='AB1', country_of_issue='Greece')

    def test_new_scan_only(self):
        page = self.client.get('/app/passports/%d/' % self.d.pk)
        self.assertContains(page, '/app/passports/%d/scan/new/' % self.d.pk)
        self.assertContains(self.client.get('/app/passports/%d/scan/new/' % self.d.pk), 'Save the new scan')
        r = self.client.post('/app/passports/%d/scan/new/' % self.d.pk, {'photo': _jpeg()})
        self.assertRedirects(r, '/app/passports/%d/' % self.d.pk, fetch_redirect_response=False)
        self.d.refresh_from_db()
        self.assertTrue(self.d.document_file.name.startswith('passports/'))
        self.assertEqual(self.d.document_number, 'AB1')

    def test_viewers_cannot(self):
        self.client.force_login(_user('v', 'can_access_passports'))
        self.assertEqual(self.client.get('/app/passports/%d/scan/new/' % self.d.pk).status_code, 403)


if __name__ == '__main__':
    runner = get_runner(django.conf.settings)(verbosity=1)
    failures = runner.run_tests(['__main__'])
    sys.exit(bool(failures))
