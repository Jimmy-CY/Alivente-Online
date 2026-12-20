from django.urls import path

from . import celebrations as CS
from . import passports as PS
from . import recipes as RS
from . import views

app_name = 'hub'

urlpatterns = [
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
    path('recipes/<int:pk>/', RS.recipe, name='recipe'),
    path('recipes/<int:pk>/cook/', RS.cook, name='recipe_cook'),
    path('recipes/<int:pk>/favourite/', RS.favourite, name='recipe_favourite'),
    path('recipes/<int:pk>/cooked/', RS.cooked, name='recipe_cooked'),
]
