from django.urls import path

from . import views

app_name = 'investments'

urlpatterns = [
    path('', views.portfolio, name='portfolio'),
    path('holding/<int:pk>/', views.holding, name='holding'),
    path('trade/add/', views.trade_add, name='trade_add'),
    path('trade/<int:pk>/', views.trade_edit, name='trade_edit'),
    path('search/', views.search, name='search'),
    path('rate/', views.rate, name='rate'),
    path('refresh/', views.refresh_json, name='refresh'),
    path('instrument/<int:pk>/', views.instrument, name='instrument'),
    path('accounts/', views.accounts, name='accounts'),
    path('settings/', views.settings_page, name='settings'),
    path('import/', views.import_holdings, name='import'),
    path('dividends/', views.dividend_calendar, name='dividends'),
    path('reports/', views.reports, name='reports'),
    path('performance/', views.performance, name='performance'),   # RB09
]
