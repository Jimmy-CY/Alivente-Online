"""dac6.urls - RA62. Mounted at /dac6/ in mysite/urls.py."""
from django.urls import path

from dac6 import views

app_name = "dac6"

urlpatterns = [
    path("", views.index, name="index"),
    path("fis/",                       views.fi_list,        name="fi_list"),
    # RA63 - the workbook (one per arrangement), built on request.
    path("workbooks/blank/",           views.download_template, name="download_template"),
    path("workbooks/sample/",          views.download_sample,   name="download_sample"),
    path("hallmarks/",                 views.hallmark_list,  name="hallmark_list"),
    path("hallmarks/<int:pk>/edit/",   views.hallmark_edit,  name="hallmark_edit"),
    path("countries/",                 views.country_list,   name="country_list"),
    path("countries/add/",             views.country_add,    name="country_add"),
    path("countries/<int:pk>/edit/",   views.country_edit,   name="country_edit"),
    path("countries/<int:pk>/delete/", views.country_delete, name="country_delete"),
]
