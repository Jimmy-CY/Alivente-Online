from django.conf import settings
from django.conf.urls.static import static
from django.urls import path
from . import views
from . import views_activity  # RA15, 23 Nov 2026 - the activity log
from . import css_files
from .views_setup import setup_permissions


urlpatterns = [


    # ============================================================================
    # HOME
    # ============================================================================
    path('', views.home, name='home'),


    # ============================================================================
    # USER ADMIN
    # ============================================================================
    path('login/', views.login_user, name='login'),
    path('logout/', views.logout_user, name='logout'),
    path('admin_apms/', views.admin_apms, name='admin_apms'),
    path('personal/', views.personal_page, name='personal_page'),
    path('compliance/', views.compliance_page, name='compliance_page'),  # RA68
    # SP-1, 12 Nov 2026 - base.html's stylesheets as cached files.
    path('alv-css/<str:digest>.css', css_files.stylesheet, name='alv_css'),
    # HK-5, 29 Oct 2026 - admin_clear/ removed: no page linked to it.
    path('upload_title_deed/', views.upload_title_deed, name='upload_title_deed'),
    path('title_deeds_management/', views.title_deeds_management, name='title_deeds_management'),
    # ES-3a, 23 Oct 2026 - the envelope register. One row per ATTEMPT
    # to get a lease signed, which is why it is not a tab on Manage
    # Lease Agreements: that screen is one row per tenant, and one
    # tenant can have four attempts.
    path('lease-signing/', views.lease_signing_list, name='lease_signing_list'),
    # ES-3b, 24 Oct 2026 - the screen that MAKES an envelope. Under
    # lease-signing/ with the register it belongs to, and therefore
    # NOT covered by ES-4's 'sign/' exemption: this is a staff screen
    # and keeps its permission check.
    path('lease-signing/new/', views.lease_signing_create,
         name='lease_signing_create'),
    # ES-4, 24 Oct 2026 - THE SIGNING PAGE, and no login on the first
    # two: the token IS the credential, which is why it is stored
    # hashed and why a resend kills the old link.
    #
    # SHORT, AND AT THE ROOT, because it goes in an email and somebody
    # may retype it off a phone screen.
    path('sign/<str:token>/', views.lease_sign, name='lease_sign'),
    # THE DOCUMENT COMES BACK THROUGH THE SAME CHECK. A media URL for
    # a lease is a permanent read link to a contract, and it would
    # outlive the expiry the rest of this round takes seriously.
    path('sign/<str:token>/page/<int:number>/', views.lease_sign_page,
         name='lease_sign_page'),
    # AND THE SAME PAGE FOR THE HOUSE SIGNER, signed in rather than
    # emailed - decided 23 October. One page, two ways in.
    path('lease-signing/<int:pk>/sign/', views.lease_sign_session,
         name='lease_sign_session'),
    # AND ITS PAGES. The signing page is one page reached two ways,
    # but it is not one URL: the session route has no token to build
    # one from. Driving the flow found that; reading it did not.
    path('lease-signing/<int:pk>/page/<int:number>/',
         views.lease_sign_page_session, name='lease_sign_page_session'),
    # ES-5, 25 Oct 2026 - THE TWO REGISTER CONTROLS. POST only, behind
    # the tenants edit permission: one gives everybody still to sign
    # another seven days and a fresh link, the other withdraws the
    # envelope and keeps every signature already given.
    path('lease-signing/<int:pk>/extend/', views.lease_signing_extend,
         name='lease_signing_extend'),
    path('lease-signing/<int:pk>/cancel/', views.lease_signing_cancel,
         name='lease_signing_cancel'),
    # ES-6, 25 Oct 2026 - ONE ENVELOPE IN FULL, where the register's
    # View icon has pointed since 23 October with nowhere to go; the
    # sealed PDF behind a permission check; and the approval itself,
    # POST only, behind the tenants EDIT permission.
    path('lease-signing/<int:pk>/', views.lease_signing_detail,
         name='lease_signing_detail'),
    path('lease-signing/<int:pk>/signed.pdf', views.lease_signing_sealed,
         name='lease_signing_sealed'),
    # GE-1, 28 Oct 2026 - the Word version kept with an envelope, and the
    # files of a lease Generate built for e-signing.
    path('lease-signing/<int:pk>/word/', views.lease_signing_word,
         name='lease_signing_word'),
    path('lease-signing/generated/<int:pk>/<str:kind>/',
         views.generated_lease_file, name='generated_lease_file'),
    path('lease-signing/<int:pk>/approve/', views.lease_signing_approve,
         name='lease_signing_approve'),
    # ES-7b, 25 Oct 2026 - deleting an envelope, superuser only.
    path('lease-signing/<int:pk>/delete/', views.lease_signing_delete,
         name='lease_signing_delete'),
    # ES-7, 25 Oct 2026 - his saved signature and the company stamp,
    # superuser only. No route serves the images themselves.
    path('administration/signature-and-stamp/', views.house_marks,
         name='house_marks'),
    # GL-1, 28 Oct 2026 - Alivente's own details, which every lease names.
    path('administration/company-details/', views.company_details,
         name='company_details'),
    path('lease/<int:tenant_id>/', views.lease_agreement_report, name='lease_agreement_report'),
    path('lease/<str:filename>/view/', views.serve_lease, name='serve_lease'),
    path('upload_lease_agreement/', views.upload_lease_agreement, name='upload_lease_agreement'),
    path('setup-permissions/', setup_permissions, name='setup_permissions'),  # Now properly imported
    path('user-administration/', views.user_administration, name='user_administration'),
    path('user-administration/add/', views.user_add, name='user_add'),
    # RA15, 23 Nov 2026 - who used Alivente, how and when (superusers).
    path('user-administration/activity/', views_activity.user_activity,
         name='user_activity'),
    path('user-administration/<int:user_id>/edit/', views.user_edit, name='user_edit'),
    path('user-administration/<int:user_id>/permissions/', views.user_permissions, name='user_permissions'),
    path('user-administration/<int:user_id>/delete/', views.user_delete, name='user_delete'),
    # SET A PASSWORD BY EMAIL - Section A round A1, 1 Oct 2026.
    # One administrator trigger and three public pages.
    #
    # DJANGO'S OWN auth URLconf IS DELIBERATELY NOT INCLUDED. This project
    # authenticates SMTP with EMAIL_PASSWORD through smtplib and does not
    # use Django's send_mail - the note in views/expenses.py says so and
    # says why. The stock PasswordResetView calls send_mail, so including
    # it would produce a flow that looks complete, reports success, and
    # delivers nothing. Only the TOKEN GENERATOR is Django's; the sending
    # is the project's.
    path('user-administration/<int:user_id>/reset-password/', views.user_reset_password, name='user_reset_password'),
    path('forgot-password/', views.password_forgot, name='password_forgot'),
    # done/ before the two-segment pattern: one segment cannot match two,
    # so the order is for a reader rather than the resolver.
    path('set-password/done/', views.password_set_done, name='password_set_done'),
    path('set-password/<str:uidb64>/<str:token>/', views.password_set, name='password_set'),
    # Workspace Management (Personal-module multi-tenancy)
    path('workspace-management/', views.workspace_management, name='workspace_management'),
    path('workspace-management/add/', views.workspace_add, name='workspace_add'),
    path('workspace-management/<int:workspace_id>/edit/', views.workspace_edit, name='workspace_edit'),
    path('workspace-management/<int:workspace_id>/delete/', views.workspace_delete, name='workspace_delete'),
    path('my-profile/', views.my_profile, name='my_profile'),
    path('help/', views.help_page, name='help_page'),
    path('help/generate-manual/', views.generate_user_manual, name='generate_user_manual'),


    # ============================================================================
    # REPORTS DASHBOARD
    # ============================================================================
    path('title_deeds/', views.title_deeds, name='title_deeds'),
    path('prop_rep/', views.prop_rep, name='prop_rep'),
    path('tenant_rep/', views.tenant_rep, name='tenant_rep'),
    path('suppliers_rep/', views.suppliers_rep, name='suppliers_rep'),
    path('fsr_rep/', views.fsr_rep, name='fsr_rep'),
    path('petty_cash_rep/', views.petty_cash_rep, name='petty_cash_rep'),
    path('lease_agreements/', views.lease_agreements, name='lease_agreements'),
    path('issues_rep/', views.issues_rep, name='issues_rep'),
    path('property_report/<int:prop_id>', views.property_report, name='property_report'),
    path('supplier_report/<int:supplier_id>', views.supplier_report, name='supplier_report'),
    path('tenant_report/<int:tenant_id>', views.tenant_report, name='tenant_report'),
    path('lease_renewal_report/', views.lease_renewal_report, name='lease_renewal_report'),
    path('open_invoices_report/', views.open_invoices_report, name='open_invoices_report'),
    path('friday_status_report/', views.friday_status_report, name='friday_status_report'),
    path('resolved_issues_report/', views.resolved_issues_report, name='resolved_issues_report'),
    path('finance_pl_act/', views.finance_pl_act, name='finance_pl_act'),


    # ============================================================================
    # PROPERTY DASHBOARD
    # ============================================================================
    path('property_management_dashboard/', views.property_management_dashboard, name='property_management_dashboard'),
    path('property_detail/<int:property_id>/<str:box_type>/', views.property_detail, name='property_detail'),
    path('property/<int:property_id>/profit-loss/', views.dashboard_pl, name='dashboard_pl'),


    # ============================================================================
    # OCCUPANCY TRENDS
    # ============================================================================
    path('occupancy-trends/', views.occupancy_trends_view, name='occupancy_trends'),
    path('vacancy-management/', views.vacancy_management_view, name='vacancy_management'),


    # ============================================================================
    # CASH FLOW
    # ============================================================================
    path("forecast/", views.cashflow_forecast, name="cashflow_forecast"),


    # ============================================================================
    # NOTIFICATIONS DASHBOARD
    # ============================================================================
    path('notifications/', views.notifications_dashboard, name='notifications_dashboard'),


    # ============================================================================
    # PROJECTS
    # ============================================================================
    path('projects/', views.projects_list, name='projects'),
    path('projects/add/', views.projects_add, name='projects_add'),
    path('projects/edit/<int:project_id>/', views.projects_edit, name='projects_edit'),
    path('projects/delete/<int:project_id>/', views.projects_delete, name='projects_delete'),
    path('projects/detail/<int:project_id>/', views.projects_detail, name='projects_detail'),
    path('projects/<int:project_id>/gantt/', views.project_gantt, name='project_gantt'),
    # Project Tasks URLs
    path('projects/<int:project_id>/tasks/add/', views.project_tasks_add, name='project_tasks_add'),
    path('projects/<int:project_id>/tasks/edit/<int:task_id>/', views.project_tasks_edit, name='project_tasks_edit'),
    path('projects/<int:project_id>/tasks/delete/<int:task_id>/', views.project_tasks_delete, name='project_tasks_delete'),
    # Project Subtasks URLs
    path('projects/<int:project_id>/tasks/<int:parent_task_id>/subtasks/add/', views.project_subtasks_add, name='project_subtasks_add'),
    # AJAX URLs for dynamic updates
    path('ajax/projects/update-status/', views.ajax_update_project_status, name='ajax_update_project_status'),
    path('ajax/tasks/update-status/', views.ajax_update_task_status, name='ajax_update_task_status'),
    path('projects/ajax/duplicate/', views.ajax_duplicate_project, name='ajax_duplicate_project'),
    path('projects/<int:project_id>/assignees/', views.get_project_assignees, name='project_assignees'),
    path('projects/<int:project_id>/task-list/', views.project_task_list, name='project_task_list'),
    path('translate/', views.translate_text, name='translate_text'),
    # HK-2, 27 Oct 2026 - a second route for projects/<id>/assignees/ named
    # get_project_assignees stood here. Django only ever matched the first
    # (project_assignees, above) and nothing reverses either name.
    path('projects/ajax/delete-task/', views.ajax_delete_task, name='ajax_delete_task'),


    # ============================================================================
    # FINANCE
    # ============================================================================
    path('finance/', views.finance, name='finance'),
    path('finance_valuations/', views.finance_valuations, name='finance_valuations'),
    path('finance_valuations_add/', views.finance_valuations_add, name='finance_valuations_add'),
    path('finance_valuations_commit/', views.finance_valuations_commit, name='finance_valuations_commit'),
    path('finance_valuations_edit/<int:prop_values_id>/', views.finance_valuations_edit, name='finance_valuations_edit'),
    path('finance_valuations_edit_commit/<int:prop_values_id>/', views.finance_valuations_edit_commit, name='finance_valuations_edit_commit'),
    path('finance_revenue/', views.finance_revenue, name='finance_revenue'),
    path('finance_revenue_add/', views.finance_revenue_add, name='finance_revenue_add'),
    path('finance_revenue_commit/', views.finance_revenue_commit, name='finance_revenue_commit'),
    path('finance_revenue_edit/<int:revenue_id>', views.finance_revenue_edit, name='finance_revenue_edit'),
    path('finance_revenue_edit_commit/<int:revenue_id>', views.finance_revenue_edit_commit, name='finance_revenue_edit_commit'),
    path('finance_expense/', views.finance_expense, name='finance_expense'),
    path('finance_expense_add/', views.finance_expense_add, name='finance_expense_add'),
    path('finance_expense_commit/', views.finance_expense_commit, name='finance_expense_commit'),
    path('finance_expense_edit/<int:expense_id>', views.finance_expense_edit, name='finance_expense_edit'),
    path('finance_expense_edit_commit/<int:expense_id>', views.finance_expense_edit_commit, name='finance_expense_edit_commit'),
    path('finance_revenue_types/', views.finance_revenue_types, name='finance_revenue_types'),
    path('finance_expense_types/', views.finance_expense_types, name='finance_expense_types'),
    path('finance_revenue_line_types/', views.finance_revenue_line_types, name='finance_revenue_line_types'),
    path('finance_expense_line_types/', views.finance_expense_line_types, name='finance_expense_line_types'),
    path('finance_revenue_line_types_add/', views.finance_revenue_line_types_add, name='finance_revenue_line_types_add'),
    path('finance_revenue_line_types_commit/', views.finance_revenue_line_types_commit, name='finance_revenue_line_types_commit'),
    path('finance_expense_line_types_add/', views.finance_expense_line_types_add, name='finance_expense_line_types_add'),
    path('finance_expense_line_types_commit/', views.finance_expense_line_types_commit, name='finance_expense_line_types_commit'),
    path('finance_expense_line_types_edit/<expense_line_types_id>', views.finance_expense_line_types_edit, name='finance_expense_line_types_edit'),
    path('finance_expense_line_types_edit_commit/<int:expense_line_types_id>', views.finance_expense_line_types_edit_commit, name='finance_expense_line_types_edit_commit'),
    path('finance/expense-line-types/check-expenses/<int:expense_line_type_id>/', views.check_expenses_for_line_type, name='check_expenses_for_line_type'),
    path('finance/expense-line-types/delete/<int:expense_line_type_id>/', views.delete_expense_line_type, name='delete_expense_line_type'),
    path('finance_revenue_line_types_edit/<revenue_line_types_id>', views.finance_revenue_line_types_edit, name='finance_revenue_line_types_edit'),
    path('finance_revenue_line_types_edit_commit/<int:revenue_line_types_id>', views.finance_revenue_line_types_edit_commit, name='finance_revenue_line_types_edit_commit'),
    path('finance_revenue_types_add/', views.finance_revenue_types_add, name='finance_revenue_types_add'),
    path('finance_revenue_types_commit/', views.finance_revenue_types_commit, name='finance_revenue_types_commit'),
    path('finance_expense_types_add/', views.finance_expense_types_add, name='finance_expense_types_add'),
    path('finance_expense_types_commit/', views.finance_expense_types_commit, name='finance_expense_types_commit'),
    path('finance_revenue_types_edit/<revenue_types_id>', views.finance_revenue_types_edit, name='finance_revenue_types_edit'),
    path('finance_revenue_types_edit_commit/<int:revenue_types_id>', views.finance_revenue_types_edit_commit, name='finance_revenue_types_edit_commit'),
    path('finance_expense_types_edit/<expense_types_id>', views.finance_expense_types_edit, name='finance_expense_types_edit'),
    path('finance_expense_types_edit_commit/<int:expense_types_id>', views.finance_expense_types_edit_commit, name='finance_expense_types_edit_commit'),
    path('revenue-details/', views.revenue_details_view, name='revenue_details_view'),
    path('budget-expense-details/', views.budget_expense_details_view, name='budget_expense_details_view'),
    path('total-expense-details/', views.total_expense_details_view, name='total_expense_details_view'),
    path('financial-indicators/', views.financial_indicators_view, name='financial_indicators'),
    path('finance/expense-line-types/preview-prorata-change/<int:expense_line_types_id>/',
         views.preview_prorata_amount_change,
         name='preview_prorata_amount_change'),
    path('finance/expense-line-types/edit-and-recalc/<int:expense_line_types_id>/',
         views.finance_expense_line_types_edit_and_recalc_commit,
         name='finance_expense_line_types_edit_and_recalc_commit'),
    path('finance/valuations/preview-change/<int:prop_values_id>/',
         views.preview_valuation_change,
         name='preview_valuation_change'),
    path('finance/valuations/edit-and-recalc/<int:prop_values_id>/',
         views.finance_valuations_edit_and_recalc_commit,
         name='finance_valuations_edit_and_recalc_commit'),
    path('finance/expense/<int:expense_id>/delete/', views.finance_expense_delete, name='finance_expense_delete'),


    # ============================================================================
    # LEASE AGREEMENT GENERATION
    # ============================================================================
    path('generate-lease-agreement/', views.generate_lease_agreement_view, name='generate_lease_agreement'),
    path('get-property-tenant-data/', views.get_property_tenant_data, name='get_property_tenant_data'),


    # ============================================================================
    # TENANTS
    # ============================================================================
    path('tenant/', views.tenant_page, name='tenant'),
    path('tenant_add/', views.tenant_add, name='tenant_add'),
    path('tenant_edit/<tenant_id>', views.tenant_edit, name='tenant_edit'),
    path('tenant_edit_commit/<tenant_id>', views.tenant_edit_commit, name='tenant_edit_commit'),
    path('tenant_commit/', views.tenant_commit, name='tenant_commit'),
    path('tenant_lease_agreement/', views.tenant_lease_agreement, name='tenant_lease_agreement'),
    path('lease-timeline/', views.lease_timeline_view, name='lease_timeline'),
    # LS-1, 27 Oct 2026 - the read-only Lease Signing Status report.
    path('tenant-lease-signing/', views.lease_signing_status,
         name='lease_signing_status'),
    path('rent-roll/', views.rent_roll, name='rent_roll'),  # RA75
    path('tenant-payment-days/', views.tenant_payment_days_view,
         name='tenant_payment_days'),
    path('tenant/duplicate/<int:tenant_id>/', views.duplicate_tenant_view, name='duplicate_tenant'),
    path('tenant/delete/<int:tenant_id>/', views.delete_tenant_view, name='delete_tenant'),


    # ============================================================================
    # PROPERTIES
    # ============================================================================
    path('properties/', views.properties_page, name='properties'),
    path('properties_add/', views.properties_add, name='properties_add'),
    path('properties_edit/<prop_id>', views.properties_edit, name='properties_edit'),
    path('properties_commit/', views.properties_commit, name='properties_commit'),
    path('properties_edit_commit/<prop_id>', views.properties_edit_commit, name='properties_edit_commit'),
    path('properties/map/', views.properties_map_view, name='properties_map_view'),


    # ============================================================================
    # PETTY CASH
    # ============================================================================
    path('petty_cash/', views.petty_cash, name='petty_cash'),
    path('petty_cash_add/', views.petty_cash_add, name='petty_cash_add'),
    path('petty_cash_commit/', views.petty_cash_commit, name='petty_cash_commit'),


    # ============================================================================
    # ACTUAL EXPENSES
    # ============================================================================
    path('act_expense_all/', views.act_expense_all, name='act_expense_all'),
    path('act_expense_view/', views.act_expense_view, name='act_expense_view'),
    path('act_expense_add/', views.act_expense_add, name='act_expense_add'),
    path('act_expense_commit/', views.act_expense_commit, name='act_expense_commit'),
    path('act_expense_edit/<expense_id>', views.act_expense_edit, name='act_expense_edit'),
    path('act_expense_edit_commit/<expense_id>', views.act_expense_edit_commit, name='act_expense_edit_commit'),
    path('mark_approved/<expense_id>', views.mark_approved, name='mark_approved'),
    path('mark_paid/<expense_id>', views.mark_paid, name='mark_paid'),
    path('mark_deleted/<expense_id>', views.mark_deleted, name='mark_deleted'),
    path('act_expense_manage_document/', views.act_expense_manage_document, name='act_expense_manage_document'),
    path('act_expense_report_data/', views.act_expense_report_data, name='act_expense_report_data'),
    path('act_expense_analysis_data/', views.act_expense_analysis_data, name='act_expense_analysis_data'),
    path('act_expense_report_property/', views.act_expense_report_property, name='act_expense_report_property'),

    # ============================================================================
    # INVOICES
    # ============================================================================
    path('invoices/', views.invoices_page, name='invoices'),
    path('invoices_commit/<invoice_id>', views.invoices_commit, name='invoices_commit'),
    path("physical-invoices/preview/", views.render_invoice_preview, name="physical_invoice_preview"),
    path("physical-invoices/<int:physical_invoice_id>/pdf/", views.render_stored_invoice_pdf, name="physical_invoice_pdf"),
    path("physical-invoices/list/", views.physical_invoice_list, name="physical_invoice_list"),
    path("physical-invoices/<int:physical_invoice_id>/edit/", views.physical_invoice_edit, name="physical_invoice_edit"),
    path("physical-invoices/<int:physical_invoice_id>/approve/", views.physical_invoice_approve, name="physical_invoice_approve"),
    path("physical-invoices/<int:physical_invoice_id>/unapprove/", views.physical_invoice_unapprove, name="physical_invoice_unapprove"),
    path("physical-invoices/set-next-number/", views.physical_invoice_set_next_number, name="physical_invoice_set_next_number"),
    path("invoice-customers/", views.customer_list, name="customer_list"),
    path("invoice-customers/add/", views.customer_add, name="customer_add"),
    path("invoice-customers/<int:customer_id>/edit/", views.customer_edit, name="customer_edit"),
    path("invoice-customers/<int:customer_id>/delete/", views.customer_delete, name="customer_delete"),
    path("invoice-customers/new-invoice/", views.customer_invoice_create, name="customer_invoice_create"),
    path("invoice-customers/invoice/<int:physical_invoice_id>/edit/", views.customer_invoice_edit, name="customer_invoice_edit"),
    path("invoice-customers/invoice/<int:physical_invoice_id>/send/", views.customer_invoice_send, name="customer_invoice_send"),
    path("invoice-customers/invoice/<int:physical_invoice_id>/duplicate/", views.customer_invoice_duplicate, name="customer_invoice_duplicate"),
    path("physical-invoices/<int:physical_invoice_id>/delete/", views.physical_invoice_delete, name="physical_invoice_delete"),

    # ============================================================================
    # CASH RECEIPTS
    # ============================================================================
    path("receipts/", views.cash_receipt_list, name="cash_receipt_list"),
    path("receipts/new/", views.cash_receipt_add, name="cash_receipt_add"),
    path("receipts/issue/", views.cash_receipt_commit, name="cash_receipt_commit"),
    # RV-1, 23 Oct 2026 - the record behind the receipt. G2.
    path("receipts/<int:cash_receipt_id>/", views.cash_receipt_detail, name="cash_receipt_detail"),
    path("receipts/<int:cash_receipt_id>/void/", views.cash_receipt_void, name="cash_receipt_void"),
    path("receipts/<int:cash_receipt_id>/unvoid/", views.cash_receipt_unvoid, name="cash_receipt_unvoid"),
    path("receipts/<int:cash_receipt_id>/edit/", views.cash_receipt_edit, name="cash_receipt_edit"),
    path("receipts/<int:cash_receipt_id>/update/", views.cash_receipt_update, name="cash_receipt_update"),
    path("receipts/<int:cash_receipt_id>/pdf/", views.cash_receipt_pdf, name="cash_receipt_pdf"),
    # CR-2, 27 Oct 2026 - email the receipt to its payer.
    path("receipts/<int:cash_receipt_id>/send/", views.cash_receipt_send, name="cash_receipt_send"),

    # ============================================================================
    # SUPPLIERS
    # ============================================================================
    path('suppliers/', views.suppliers, name='suppliers'),
    path('suppliers_add/', views.suppliers_add, name='suppliers_add'),
    path('suppliers_edit/<supplier_id>', views.suppliers_edit, name='suppliers_edit'),
    path('suppliers_commit/', views.suppliers_commit, name='suppliers_commit'),
    path('suppliers_edit_commit/<supplier_id>', views.suppliers_edit_commit, name='suppliers_edit_commit'),
    path('suppliers/delete/<int:supplier_id>/', views.suppliers_delete, name='suppliers_delete'),


    # ============================================================================
    # FRIDAY STATUS REPORT - ISSUES
    # ============================================================================
    path('fsr/', views.fsr, name='fsr'),
    path('fsr_add/', views.fsr_add, name='fsr_add'),
    path('fsr_commit/', views.fsr_commit, name='fsr_commit'),
    path('fsr_details/<issues_id>', views.fsr_details, name='fsr_details'),
    path('fsr_commit_status_change/', views.fsr_commit_status_change, name='fsr_commit_status_change'),
    path('fsr_comment_add/<issues_id>', views.fsr_comment_add, name='fsr_comment_add'),
    path('fsr_edit_commit/<issues_id>', views.fsr_edit_commit, name='fsr_edit_commit'),
    path('fsr_comment_edit_commit/', views.fsr_comment_edit_commit, name='fsr_comment_edit_commit'),
    path('fsr_notification/', views.fsr_notification, name='fsr_notification'),
    path('fsr/pdf/', views.fsr_pdf, name='fsr_pdf'),
    path('issues/delete/<int:issue_id>/', views.delete_issue, name='delete_issue'),
    path('comments-report/', views.comments_report, name='comments_report'),
    path('delete-comment/<int:comment_id>/', views.delete_comment, name='delete_comment'),
    path('issue-details/<int:issue_id>/', views.get_issue_details, name='get_issue_details'),
    path('issues-analysis-data/', views.issues_analysis_data, name='issues_analysis_data'),
    path('issues/comments/<int:comment_id>/notify-urgent/', views.notify_comment_urgent, name='notify_comment_urgent'),


    # ============================================================================
    # PASSPORTS
    # ============================================================================
    path('passport-management/', views.passport_management, name='passport_management'),


    # ============================================================================
    # RECIPE MANAGEMENT
    # ============================================================================
    path('recipe_management/', views.recipe_management, name='recipe_management'),
    path('recipes/duplicate/<int:recipe_id>/', views.duplicate_recipe, name='duplicate_recipe'),
    path('view_recipe/<int:recipe_id>/', views.view_recipe, name='view_recipe'),
    path('recipe/<int:recipe_id>/pdf/', views.recipe_pdf, name='recipe_pdf'),
    # RD-1, 19 Oct 2026 - the quick-look partial. Beside view_recipe
    # and the PDF, because it is the same recipe in a third shape.
    path('recipe/<int:recipe_id>/quick-look/', views.recipe_quicklook,
         name='recipe_quicklook'),
    path('create_recipe/', views.create_recipe, name='create_recipe'),
    path('recipe/<int:recipe_id>/edit/', views.edit_recipe, name='edit_recipe'),
    path('spell-check-instructions/', views.spell_check_instructions, name='spell_check_instructions'),
    path('ajax/add_recipe_course/', views.add_recipe_course, name='add_recipe_course'),
    path('ajax/add_recipe_category/', views.add_recipe_category, name='add_recipe_category'),
    path('ajax/add_recipe_ingredient/', views.add_recipe_ingredient, name='add_recipe_ingredient'),
    path('add-recipe-protein/', views.add_recipe_protein, name='add_recipe_protein'),
    path('import_recipe/', views.import_recipe, name='import_recipe'),
    path('preview_imported_recipe/<str:temp_id>/', views.preview_imported_recipe, name='preview_imported_recipe'),
    path('ajax/add_measurement/', views.add_measurement_ajax, name='add_measurement_ajax'),
    path('ajax/add_ingredient/', views.add_ingredient_ajax, name='add_ingredient_ajax'),
    path('ajax/add_preparation/', views.add_preparation_ajax, name='add_preparation_ajax'),
    path('recipe/send_shopping_list/', views.send_shopping_list, name='send_shopping_list'),
    path('recipe/generate_shopping_list/', views.generate_recipe_shopping_list, name='generate_recipe_shopping_list'),
    path('recipe/manage-document/', views.recipe_manage_document, name='recipe_manage_document'),
    path('recipe/book-detail/<int:recipe_id>/', views.recipe_book_detail, name='recipe_book_detail'),
    path('recipe/check-name/', views.recipe_check_name, name='recipe_check_name'),
    path('recipe/<int:recipe_id>/favourite/', views.toggle_recipe_favourite, name='toggle_recipe_favourite'),
    # RC-3, 12 Nov 2026 - Cooked it, with a rating and a note.
    path('recipe/<int:recipe_id>/cooked/', views.recipe_cooked, name='recipe_cooked'),
    path('recipes/<int:recipe_id>/suggest_modification/', views.suggest_recipe_modification, name='suggest_recipe_modification'),
    # Meal Planning URLs
    # MN-1, 18 Oct 2026 - RELEASE 3. Seven routes for seven screens
    # became one planner, and two of the names stay because other
    # pages reverse them: recipe_management.html links to `meal_plans`
    # from its bar and from its More menu.
    #
    # `meal_plan_calendar` keeps its name too and lands on the same
    # planner - every bookmark, every Back control written before
    # today and every `?from=calendar` in the tree still resolves.
    # Push 3 removes the aliases once nothing reverses them.
    path('meal_plans/', views.meal_planner, name='meal_plans'),
    path('meal_plans/planner/', views.meal_planner, name='meal_planner'),
    path('meal_plans/calendar/', views.meal_planner, name='meal_plan_calendar'),
    path('meal_plans/shopping_list/', views.meal_shopping_list, name='meal_shopping_list'),
    # PP-1, 20 Oct 2026 - the plan, laid out for paper. Beside the
    # shopping list because it takes the same two parameters.
    # MS-1, 12 Nov 2026 - who can see and change my meal plan.
    path('meal_plans/share/', views.meal_plan_share, name='meal_plan_share'),
    path('meal_plans/print/', views.meal_plan_print,
         name='meal_plan_print'),
    # RA16, 23 Nov 2026 - Send the plan in view: its text for WhatsApp
    # and Copy (GET), or an email to the household roster (POST).
    path('meal_plans/send/', views.meal_plan_send, name='meal_plan_send'),
    path('meal_plans/send_shopping_list/', views.send_meal_plan_shopping_list, name='send_meal_plan_shopping_list'),
    path('meal_plans/add/', views.add_meal_entry, name='add_meal_entry'),
    path('meal_plans/remove/', views.remove_meal_entry, name='remove_meal_entry'),
    # RD-2, 19 Oct 2026 - move a meal to another day. Beside remove,
    # because the chip menu offers them together.
    path('meal_plans/move/', views.move_meal_entry, name='move_meal_entry'),
    # RO-1, 21 Oct 2026 - what comes first on a day. Beside move,
    # because the two are halves of where a meal sits: move says which
    # day, this says where on it.
    path('meal_plans/reorder/', views.reorder_meal_day,
         name='reorder_meal_day'),
    # PS-1, 19 Oct 2026 - what is on one day, for the picker's strip.
    path('meal_plans/day_entries/', views.meal_day_entries,
         name='meal_day_entries'),
    path('meal_plans/servings/', views.set_meal_servings, name='set_meal_servings'),
    # PF-2, 19 Oct 2026 - the picker's rows. GET, because it selects
    # and never writes, and because a filter you can link to is worth
    # more than one you cannot.
    path('meal_plans/picker_recipes/', views.picker_recipes, name='picker_recipes'),
    # MW-1, 19 Oct 2026 - the week moves. Five routes, no migration:
    # Menu and MenuItem arrived with 0100 in push 1.
    path('meal_plans/week_preview/', views.meal_week_preview, name='meal_week_preview'),
    path('meal_plans/copy_week/', views.copy_meal_week, name='copy_meal_week'),
    # CP-2, 21 Oct 2026 - any span of days onto a landing date. The
    # week endpoint above is left alone; its preview is week-shaped.
    path('meal_plans/copy_range/', views.copy_meal_range,
         name='copy_meal_range'),
    path('meal_plans/menus/save/', views.save_menu, name='save_menu'),
    path('meal_plans/menus/apply/', views.apply_menu, name='apply_menu'),
    path('meal_plans/menus/delete/', views.delete_menu, name='delete_menu'),
    # MO-1, 19 Oct 2026 - the day speaks. Two routes, no migration:
    # both columns came with 0100 and nothing could fill them.
    path('meal_plans/note/', views.add_meal_note, name='add_meal_note'),
    path('meal_plans/leftover/', views.add_leftover, name='add_leftover'),
    path('save_unit_conversion/', views.save_unit_conversion, name='save_unit_conversion'),
    # Unit Conversion Management
    path('unit_conversions/', views.unit_conversions_management, name='unit_conversions_management'),
    path('unit_conversions/add/', views.add_conversion, name='add_conversion'),
    path('add_unit_conversion_manual/', views.add_unit_conversion_manual, name='add_unit_conversion_manual'),
    path('edit_unit_conversion/', views.edit_unit_conversion, name='edit_unit_conversion'),
    path('delete_unit_conversion/', views.delete_unit_conversion, name='delete_unit_conversion'),
    # Ingredient Base Unit Management
    path('ingredient_base_units/', views.ingredient_base_units_management, name='ingredient_base_units_management'),
    path('update_ingredient_base_unit/', views.update_ingredient_base_unit, name='update_ingredient_base_unit'),
    path('check-ingredient-usage/', views.check_ingredient_usage, name='check_ingredient_usage'),
    path('delete-ingredient/', views.delete_ingredient, name='delete_ingredient'),
    path('update-ingredient-full/', views.update_ingredient_full, name='update_ingredient_full'),
    # Ingredient Nutrition Mapping (USDA FoodData Central)
    path('recipes/ingredients/map-nutrition/', views.map_ingredients_wizard, name='map_ingredients_wizard'),
    path('recipes/nutrition/search/', views.usda_search, name='usda_search'),
    path('recipes/nutrition/preview/', views.usda_select_and_preview, name='usda_select_and_preview'),
    path('recipes/nutrition/save-mapping/', views.save_ingredient_mapping, name='save_ingredient_mapping'),
    path('recipe/<int:recipe_id>/nutrition-data/', views.recipe_nutrition_data, name='recipe_nutrition_data'),
    path('recipe/<int:recipe_id>/unconvertible/', views.recipe_unconvertible_ingredients, name='recipe_unconvertible_ingredients'),
    path('recipes/ingredients/set-conversions/', views.unit_conversions_wizard, name='unit_conversions_wizard'),
    # Categories
    path('categories-management/', views.categories_management, name='categories_management'),
    path('add-category/', views.add_category, name='add_category'),
    path('update-category/', views.update_category, name='update_category'),
    path('check-category-usage/', views.check_category_usage, name='check_category_usage'),
    path('delete-category/', views.delete_category, name='delete_category'),
    path('measurement-units-management/', views.measurement_units_management, name='measurement_units_management'),
    path('add-measurement-unit/', views.add_measurement_unit, name='add_measurement_unit'),
    path('update-measurement-unit/', views.update_measurement_unit, name='update_measurement_unit'),
    path('check-unit-usage/', views.check_unit_usage, name='check_unit_usage'),
    path('delete-measurement-unit/', views.delete_measurement_unit, name='delete_measurement_unit'),
    # === WCIM (What Can I Make?) URLs ===
    path('recipes/pantry-staples/', views.pantry_staples_management, name='pantry_staples_management'),
    path('recipes/wcim/', views.wcim_landing, name='wcim_landing'),
    path('recipes/wcim/extras/', views.wcim_extras, name='wcim_extras'),
    path('recipes/wcim/results/', views.wcim_results, name='wcim_results'),
    path('recipes/wcim/recipe/<int:recipe_id>/quick-view/', views.wcim_recipe_quick_view, name='wcim_recipe_quick_view'),
    path('recipes/find-matching/', views.wcim_landing, name='find_matching_recipes'),
    path('recipes/ingredient-families/', views.ingredient_families_management, name='ingredient_families_management'),


    # ============================================================================
    # CELEBRATION MANAGEMENT
    # ============================================================================
    path('celebrations/', views.celebration_dashboard, name='celebration_dashboard'),
    path('celebrations/contacts/', views.celebration_management, name='celebration_management'),
    path('celebrations/calendar/', views.celebration_calendar, name='celebration_calendar'),
    path('celebrations/import/', views.import_celebrations, name='import_celebrations'),
    # CG-1, 13 Nov 2026 - gifts, My gifts and the Christmas list, greetings.
    path('celebrations/gifts/', views.my_gifts, name='celebration_gifts'),
    path('celebrations/gifts/save/', views.celebration_gift_save, name='celebration_gift_save'),
    # RA31, 26 Nov 2026 - Secret Santa
    path('celebrations/secret-santa/', views.secret_santa, name='secret_santa'),
    path('celebrations/secret-santa/save/', views.secret_santa_save, name='secret_santa_save'),
    path('celebrations/secret-santa/preview/', views.secret_santa_preview, name='secret_santa_preview'),
    # RB11, 26 Dec 2026 - who drew whom, by year
    path('celebrations/secret-santa/history/', views.secret_santa_history, name='secret_santa_history'),
    path('celebrations/event/<int:event_id>/greeting/', views.celebration_greeting, name='celebration_greeting'),
    path('celebrations/event/<int:event_id>/update-notifications/', views.update_event_notifications, name='update_event_notifications'),


    # ============================================================================
    # NOTIFICATION SETTINGS
    # ============================================================================
    path('notifications/settings/', views.notification_settings, name='notification_settings'),
    path('notifications/personal/', views.personal_notification_settings, name='personal_notification_settings'),
    path('personal/household-members/', views.household_member_management, name='household_member_management'),

    # ============================================================================
    # ASSET MANAGEMENT
    # ============================================================================
    path('properties/<int:prop_id>/assets/', views.property_assets, name='property_assets'),
    path('properties/<int:prop_id>/assets/add/', views.add_asset, name='add_asset'),
    path('assets/<int:asset_id>/', views.asset_detail, name='asset_detail'),
    path('assets/<int:asset_id>/edit/', views.edit_asset, name='edit_asset'),
    path('assets/<int:asset_id>/delete/', views.delete_asset, name='delete_asset'),
    path('assets/<int:asset_id>/invoice/delete/', views.delete_asset_invoice, name='delete_asset_invoice'),
    path('assets/<int:asset_id>/photos/<int:photo_id>/delete/', views.delete_asset_photo, name='delete_asset_photo'),
    path('assets/<int:asset_id>/photos/<int:photo_id>/set-cover/', views.set_cover_photo, name='set_cover_photo'),


    # ============================================================================
    # MAINTENANCE
    # ============================================================================
    path('assets/<int:asset_id>/maintenance/add/', views.add_maintenance, name='add_maintenance'),
    path('maintenance/<int:maintenance_id>/delete/', views.delete_maintenance, name='delete_maintenance'),
    path('maintenance/<int:maintenance_id>/edit/', views.edit_maintenance, name='edit_maintenance'),


    # ============================================================================
    # AJAX URLs
    # ============================================================================
    path('ajax/category/<int:category_id>/subcategories/', views.get_subcategories, name='get_subcategories'),
    path('ajax/category/add/', views.add_category_ajax, name='add_category_ajax'),
    path('ajax/subcategory/add/', views.add_subcategory_ajax, name='add_subcategory_ajax'),
    path('ajax/supplier/add/', views.add_supplier_ajax, name='add_supplier_ajax'),

]