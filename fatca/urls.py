"""fatca.urls - RA51. Mounted at /fatca/ in mysite/urls.py."""
from django.urls import path

from fatca import views

app_name = "fatca"

urlpatterns = [
    path("", views.index, name="index"),
    path("countries/",                 views.country_list,   name="country_list"),
    path("countries/add/",             views.country_add,    name="country_add"),
    path("countries/<int:pk>/edit/",   views.country_edit,   name="country_edit"),
    path("countries/<int:pk>/delete/", views.country_delete, name="country_delete"),
    # RA52 - the workbooks, built on request from fatca.services.workbook.
    path("workbooks/blank/",           views.download_template, name="download_template"),
    path("workbooks/sample/",          views.download_sample,   name="download_sample"),
]
