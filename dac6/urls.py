"""dac6.urls - RA62. Mounted at /dac6/ in mysite/urls.py."""
from django.urls import path

from dac6 import disclosure_views as dv
from dac6 import views

app_name = "dac6"

urlpatterns = [
    path("", views.index, name="index"),
    path("fis/",                       views.fi_list,        name="fi_list"),
    # RA63 - the workbook (one per arrangement), built on request.
    path("workbooks/blank/",           views.download_template, name="download_template"),
    path("workbooks/sample/",          views.download_sample,   name="download_sample"),
    # RA64 - Disclosures: one workbook, one XML; the IDs the Tax Department emails back.
    path("disclosures/",                          dv.disclosure_list,              name="disclosure_list"),
    path("disclosures/start/",                    dv.disclosure_start,             name="disclosure_start"),
    path("disclosures/<int:pk>/",                 dv.disclosure_detail,            name="disclosure_detail"),
    path("disclosures/<int:pk>/upload/",          dv.disclosure_upload,            name="disclosure_upload"),
    path("disclosures/<int:pk>/remove-workbook/", dv.disclosure_remove_workbook,   name="disclosure_remove_workbook"),
    path("disclosures/<int:pk>/workbook/",        dv.disclosure_workbook_download, name="disclosure_workbook_download"),
    path("disclosures/<int:pk>/generate-xml/",    dv.disclosure_generate_xml,      name="disclosure_generate_xml"),
    path("disclosures/<int:pk>/xml/",             dv.disclosure_xml_download,      name="disclosure_xml_download"),
    path("disclosures/<int:pk>/xml/view/",        dv.disclosure_xml_view,          name="disclosure_xml_view"),
    path("disclosures/<int:pk>/mark-submitted/",  dv.disclosure_mark_submitted,    name="disclosure_mark_submitted"),
    path("disclosures/<int:pk>/record-ids/",      dv.disclosure_record_ids,        name="disclosure_record_ids"),
    path("disclosures/<int:pk>/mark-rejected/",   dv.disclosure_mark_rejected,     name="disclosure_mark_rejected"),
    path("disclosures/<int:pk>/reopen/",          dv.disclosure_reopen,            name="disclosure_reopen"),
    path("disclosures/<int:pk>/delete/",          dv.disclosure_delete,            name="disclosure_delete"),
    path("hallmarks/",                 views.hallmark_list,  name="hallmark_list"),
    path("hallmarks/<int:pk>/edit/",   views.hallmark_edit,  name="hallmark_edit"),
    path("countries/",                 views.country_list,   name="country_list"),
    path("countries/add/",             views.country_add,    name="country_add"),
    path("countries/<int:pk>/edit/",   views.country_edit,   name="country_edit"),
    path("countries/<int:pk>/delete/", views.country_delete, name="country_delete"),
]
