"""study/urls.py - RA81, 19 Dec 2026. Mounted at /study/."""
from django.urls import path

from . import views, views_calendar as cal

app_name = 'study'

urlpatterns = [
    # RA82, 19 Dec 2026 - the calendar. The computer opens on the month.
    path('', cal.home, name='home'),
    path('today/', cal.today, name='today'),
    path('day/', cal.day, name='day'),
    path('week/', cal.week, name='week'),
    path('month/', cal.month, name='month'),
    path('add/', cal.add, name='add'),
    path('item/<int:pk>/', cal.edit, name='edit'),
    path('item/<int:pk>/delete/', cal.delete, name='delete'),
    path('settings/', views.settings_page, name='settings'),
    path('settings/save/', views.save_settings, name='save_settings'),
    path('settings/day-off/add/', views.day_off_add, name='day_off_add'),
    path('settings/day-off/<int:pk>/delete/', views.day_off_delete,
         name='day_off_delete'),
    path('settings/type/add/', views.type_add, name='type_add'),
    path('settings/type/<int:pk>/delete/', views.type_delete,
         name='type_delete'),
    path('settings/course/add/', views.course_add, name='course_add'),
    path('settings/course/<int:pk>/delete/', views.course_delete,
         name='course_delete'),
]
