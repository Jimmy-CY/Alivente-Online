from django.urls import path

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
]
