"""study/urls.py - RA81, 19 Dec 2026. Mounted at /study/."""
from django.urls import path

from . import views

app_name = 'study'

urlpatterns = [
    path('', views.home, name='home'),
    path('settings/', views.settings_page, name='settings'),
    path('settings/save/', views.save_settings, name='save_settings'),
    path('settings/day-off/add/', views.day_off_add, name='day_off_add'),
    path('settings/day-off/<int:pk>/delete/', views.day_off_delete,
         name='day_off_delete'),
    path('settings/type/add/', views.type_add, name='type_add'),
    path('settings/type/<int:pk>/', views.type_save, name='type_save'),
    path('settings/type/<int:pk>/delete/', views.type_delete,
         name='type_delete'),
    path('settings/course/add/', views.course_add, name='course_add'),
    path('settings/course/<int:pk>/', views.course_save, name='course_save'),
    path('settings/course/<int:pk>/delete/', views.course_delete,
         name='course_delete'),
]
