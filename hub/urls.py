from django.views.generic import RedirectView
from django.urls import path

from . import celebrations as CS
from . import investments as IN
from investments import views as IV
from . import passports as PS
from . import recipe_more as RM
from . import recipe_plan as RP
from . import recipes as RS
from . import views

app_name = 'hub'

urlpatterns = [
    # RB06, 21 Dec 2026 - Investments (the Share Tracker)
    path('investments/', IN.home, name='investments'),
    path('investments/add/', IN.add, name='investment_add'),
    path('investments/allocation/', IN.allocation, name='investment_allocation'),
    path('investments/value/', RedirectView.as_view(pattern_name='hub:investment_allocation'), name='investment_value'),   # RB07.3: old bookmark
    path('investments/dividends/', IN.dividends, name='investment_dividends'),
    # RB07.7 - the background price fetch and the share search, inside the
    # app's 30-day login (the same views as the computer's).
    path('investments/refresh/', IV.refresh_json, name='investment_refresh'),
    path('investments/search/', IV.search, name='investment_search'),
    path('investments/<int:pk>/', IN.holding, name='investment'),
    path('', views.home, name='home'),
    path('manifest.webmanifest', views.manifest, name='manifest'),
    path('sw.js', views.service_worker, name='service_worker'),
    path('a/<str:name>', views.asset, name='asset'),
    # RA91 - one notification set-up
    path('notifications/', views.notifications, name='notifications'),
    path('push/subscribe/', views.push_subscribe, name='push_subscribe'),
    path('push/state/', views.push_state, name='push_state'),
    path('push/part/', views.push_part, name='push_part'),
    path('push/forget/', views.push_forget, name='push_forget'),
    path('push/test/', views.push_test, name='push_test'),
    # RA92 - Passports on the phone
    path('passports/', PS.documents, name='passports'),
    path('passports/renewals/', PS.renewals, name='passport_renewals'),
    path('passports/<int:pk>/', PS.document, name='passport'),
    path('passports/<int:pk>/number/', PS.number, name='passport_number'),
    path('passports/<int:pk>/scan/', PS.scan, name='passport_scan'),
    path('passports/<int:pk>/status/', PS.set_status, name='passport_status'),
    # RA93 - add or replace from a photo
    path('passports/add/', PS.add, name='passport_add'),
    path('passports/read/', PS.read_photo, name='passport_read'),
    path('passports/<int:pk>/replace/', PS.replace, name='passport_replace'),
    path('passports/<int:pk>/scan/new/', PS.new_scan, name='passport_new_scan'),
    # RA94 - Celebrations on the phone
    path('celebrations/', CS.upcoming, name='celebrations'),
    path('celebrations/people/', CS.people, name='celebration_people'),
    path('celebrations/gifts/', CS.gifts, name='celebration_gifts'),
    path('celebrations/gift/', CS.gift_save, name='celebration_gift'),
    path('celebrations/<int:pk>/', CS.person, name='celebration_person'),
    # RA95 - greeting, ideas, adding a person, Secret Santa
    path('celebrations/<int:pk>/greeting/', CS.greeting, name='celebration_greeting'),
    path('celebrations/day/<int:pk>/write/', CS.greeting_write, name='celebration_greeting_write'),
    path('celebrations/<int:pk>/ideas/', CS.ideas, name='celebration_ideas'),
    path('celebrations/add/', CS.add_person, name='celebration_add'),
    path('celebrations/nameday/', CS.nameday, name='celebration_nameday'),
    path('celebrations/santa/', CS.santa, name='celebration_santa'),
    path('celebrations/santa/<int:pk>/wish/', CS.santa_wish, name='celebration_santa_wish'),
    # RA96 - Recipes on the phone
    path('recipes/', RS.find, name='recipes'),
    path('recipes/favourites/', RS.favourite_list, name='recipe_favourites'),
    # RA97 - the meal plan and the shopping list
    path('recipes/plan/', RP.plan, name='recipe_plan'),
    path('recipes/plan/add/', RP.add, name='recipe_plan_add'),
    path('recipes/plan/meal/<int:pk>/', RP.meal, name='recipe_plan_meal'),
    path('recipes/plan/menu/', RP.menu, name='recipe_plan_menu'),
    path('recipes/shopping/', RP.shopping, name='recipe_shopping'),
    path('recipes/shopping/tick/', RP.tick, name='recipe_shopping_tick'),
    # RA98 - What can I make?, the pantry, adding a recipe
    path('recipes/fridge/', RM.fridge, name='recipe_fridge'),
    path('recipes/pantry/', RM.pantry, name='recipe_pantry'),
    path('recipes/ingredients/', RM.ingredients, name='recipe_ingredients'),
    path('recipes/add/', RM.add, name='recipe_add'),
    path('recipes/add/<str:tid>/', RM.check, name='recipe_add_check'),
    path('recipes/<int:pk>/', RS.recipe, name='recipe'),
    path('recipes/<int:pk>/cook/', RS.cook, name='recipe_cook'),
    path('recipes/<int:pk>/pdf/', RS.recipe_pdf, name='recipe_pdf'),
    path('recipes/<int:pk>/shopping/', RP.recipe_list, name='recipe_one_list'),
    path('recipes/<int:pk>/favourite/', RS.favourite, name='recipe_favourite'),
    path('recipes/<int:pk>/cooked/', RS.cooked, name='recipe_cooked'),
]
