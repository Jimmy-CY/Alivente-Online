"""fatca.urls - RA51. Mounted at /fatca/ in mysite/urls.py."""
from django.urls import path

from fatca import submission_views as sub
from fatca import views

app_name = "fatca"

urlpatterns = [
    path("", views.index, name="index"),
    path("countries/",                 views.country_list,   name="country_list"),
    path("countries/add/",             views.country_add,    name="country_add"),
    path("countries/<int:pk>/edit/",   views.country_edit,   name="country_edit"),
    path("countries/<int:pk>/delete/", views.country_delete, name="country_delete"),
    # RA52 - the workbooks, built on request from fatca.services.workbook.
    # RA54 - the shared Reporting FI list, as FATCA's (title and links say FATCA).
    path("fis/",                       views.fi_list,           name="fi_list"),
    path("workbooks/blank/",           views.download_template, name="download_template"),
    path("workbooks/sample/",          views.download_sample,   name="download_sample"),
    # RA53 - Submissions: the CRS routes, for FATCA (no header Save - it is fixed).
    path("submissions/",                       sub.submission_list,            name="submission_list"),
    path("submissions/start/",                 sub.submission_start,           name="submission_start"),
    path("submissions/<int:pk>/",              sub.submission_detail,          name="submission_detail"),
    path("submissions/<int:pk>/fix-cell/",     sub.submission_fix_cell,        name="submission_fix_cell"),
    path("submissions/<int:pk>/upload-excel/", sub.submission_upload_excel,    name="submission_upload_excel"),
    path("submissions/<int:pk>/remove-excel/", sub.submission_remove_excel,    name="submission_remove_excel"),
    path("submissions/<int:pk>/excel/",        sub.submission_excel_download,  name="submission_excel_download"),
    path("submissions/<int:pk>/generate-xml/", sub.submission_generate_xml,    name="submission_generate_xml"),
    path("submissions/<int:pk>/xml-files/download-all/",           sub.submission_xml_files_download_all, name="submission_xml_files_download_all"),
    path("submissions/<int:pk>/xml-files/<int:xml_file_id>/view/", sub.submission_xml_file_view,          name="submission_xml_file_view"),
    path("submissions/<int:pk>/xml-files/<int:xml_file_id>/",      sub.submission_xml_file_download,      name="submission_xml_file_download"),
    path("submissions/<int:pk>/close/",              sub.submission_close,              name="submission_close"),
    path("submissions/<int:pk>/mark-submitted/",     sub.submission_mark_submitted,     name="submission_mark_submitted"),
    path("submissions/<int:pk>/mark-acknowledged/",  sub.submission_mark_acknowledged,  name="submission_mark_acknowledged"),
    path("submissions/<int:pk>/mark-rejected/",      sub.submission_mark_rejected,      name="submission_mark_rejected"),
    path("submissions/<int:pk>/delete/",             sub.submission_delete,             name="submission_delete"),
]
