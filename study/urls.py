"""study/urls.py - RA81, 19 Dec 2026. Mounted at /study/."""
from django.urls import path

from . import views, views_calendar as cal, views_check as ck
from . import phone as ph
from . import views_tasks as tk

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
    # RA83, 19 Dec 2026 - plannable tasks and Plan my week.
    path('tasks/', tk.tasks, name='tasks'),
    path('task/<int:pk>/', tk.task, name='task'),
    path('task/<int:pk>/ready/', tk.task_ready, name='task_ready'),
    path('task/<int:pk>/delete/', tk.task_delete, name='task_delete'),
    path('task/<int:pk>/replan/', tk.task_replan, name='task_replan'),
    path('session/<int:pk>/change/', tk.session_change,
         name='session_change'),
    path('session/<int:pk>/remove/', tk.session_remove,
         name='session_remove'),
    path('session/<int:pk>/tick/', tk.session_tick, name='session_tick'),
    # RA85, 19 Dec 2026 - yesterday's check, and drag and drop.
    path('check/', ck.check, name='check'),
    path('move/', ck.move, name='move'),
    # RA86, 19 Dec 2026 - the phone app. app/ needs no sign-in (the
    # middleware lets study/app/ through); everything else keeps it.
    path('app/manifest.webmanifest', ph.manifest, name='manifest'),
    path('app/sw.js', ph.service_worker, name='service_worker'),
    path('app/<str:name>', ph.asset, name='asset'),
    path('phone/', ph.phone_page, name='phone'),
    path('push/subscribe/', ph.push_subscribe, name='push_subscribe'),
    path('push/unsubscribe/', ph.push_unsubscribe, name='push_unsubscribe'),
    path('push/test/', ph.push_test, name='push_test'),
    path('plan/', tk.plan, name='plan'),
    path('plan/make/', tk.plan_make, name='plan_make'),
    path('plan/accept/', tk.plan_accept, name='plan_accept'),
    path('plan/discard/', tk.plan_discard, name='plan_discard'),
    path('settings/', views.settings_page, name='settings'),
    path('settings/save/', views.save_settings, name='save_settings'),
    path('days-off/', views.days_off_page, name='days_off'),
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
