"""dac8.urls - RA57. Mounted at /dac8/ in mysite/urls.py."""
from django.urls import path

from dac8 import views

app_name = "dac8"

urlpatterns = [
    path("", views.index, name="index"),
    path("fis/",                       views.fi_list,        name="fi_list"),
    # RA58 - the workbooks, built on request from dac8.services.workbook.
    path("workbooks/blank/",           views.download_template, name="download_template"),
    path("workbooks/sample/",          views.download_sample,   name="download_sample"),
    path("countries/",                 views.country_list,   name="country_list"),
    path("countries/add/",             views.country_add,    name="country_add"),
    path("countries/<int:pk>/edit/",   views.country_edit,   name="country_edit"),
    path("countries/<int:pk>/delete/", views.country_delete, name="country_delete"),
]
