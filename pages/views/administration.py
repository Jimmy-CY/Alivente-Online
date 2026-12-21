"""
Administration views.

Extracted from the legacy pages/views/main.py during the modular views
split.

User-account administration (CRUD on User objects and per-user module
permissions) lives in users.py - a different concern with a different
decorator stack.

Functions
---------
- admin_apms             : Admin landing page (properties + tenants).
- personal_page          : Personal-management landing page.
- my_profile             : Self-service profile editing (own details,
                           photo, menu preference).
- upload_lease_agreement : Upload a tenant lease-agreement PDF to
                           STATIC_ROOT/lease_agreements.
- serve_lease            : Secure file-serving for lease PDFs (strict
                           filename format, no-cache headers).
- title_deeds_management : List properties + upload/delete title deeds
                           (mirrors the tenant_lease_agreement view).
- upload_title_deed      : Upload a property title-deed PDF to
                           STATIC_ROOT/title_deeds.

HK-5, 29 Oct 2026 - admin_clear is gone: no page linked to it, nothing
writes to STATIC_ROOT/reports any more, and it deleted files on a GET.

Auth tiers
----------
login only                -> my_profile
can_access_administration -> admin_apms
login only                -> personal_page (tile-level gating in template)
can_access_tenants        -> serve_lease
can_edit_tenants          -> upload_lease_agreement
can_access_properties     -> title_deeds_management
can_edit_properties       -> upload_title_deed
"""

import os
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import (
    login_required,
    permission_required,
)
from django.contrib.auth.models import User
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from ..models import (UserProfile, props, tenant,
                      delete_unheld, let_go_of_file)
# TB-1b - which tab a Back button asked this page to open on.
from ..services.landing_tabs import landing_tab

# The tabs each landing page has, and the one it arrives on when nothing
# asks. BESIDE THE VIEW THAT RENDERS THE PAGE, as a constant, so the
# template and the view can be checked against each other rather than
# both being trusted. test_landing_tab reads these.
ADMIN_TABS = ('functional', 'system')
ADMIN_TAB_DEFAULT = 'functional'
PERSONAL_TABS = ('personal',)  # RA68 - Compliance has its own page and menu item
PERSONAL_TAB_DEFAULT = 'personal'


@login_required
@permission_required('auth.can_access_administration', raise_exception=True)
def admin_apms(request):
    results = props.objects.all().order_by('prop_country', 'prop_name')
    tresults = tenant.objects.select_related('prop').all().order_by('tenant_name')
    return render(request, "admin_apms.html", {
        "props": results,
        "tenant": tresults,
        # TB-1b - the tab this page was asked for, painted on the first
        # frame rather than switched to after it.
        "tab": landing_tab(request, ADMIN_TABS, ADMIN_TAB_DEFAULT),
    })


@login_required
def personal_page(request):
    """Personal management page.

    Visible to any logged-in user; the four tiles (Passports/Documents,
    Recipes, Celebrations, CRS Reporting) are individually gated in the
    template based on the corresponding sub-module permission. If the
    user has none of the four, all tiles are hidden and the page shows
    empty — that's by design rather than a redirect, since it gives
    consistent UX even when a user is in transition between roles."""
    perms_map = {
        'passports':    request.user.has_perm('auth.can_access_passports'),
        'recipes':      request.user.has_perm('auth.can_access_recipes'),
        'celebrations': request.user.has_perm('auth.can_access_celebrations'),
        # RA68 - 'crs' no longer here: Compliance has its own page.
        # WL-1, 30 Oct 2026 - the fourth tile.
        'wellness':     request.user.has_perm('auth.can_access_wellness'),
        # TR-1, 15 Nov 2026 - the fifth tile.
        'travel':       request.user.has_perm('auth.can_access_travel'),
        # RA81, 19 Dec 2026 - the sixth tile, beside Wellness.
        'study':        request.user.has_perm('auth.can_access_study_planner'),
    }
    return render(request, "personal.html", {
        'perms_map': perms_map,
        # TB-1b - Compliance is where CRS Reporting lives, and its Back
        # button now says so.
        'tab': landing_tab(request, PERSONAL_TABS, PERSONAL_TAB_DEFAULT),
    })


@login_required
def compliance_page(request):
    """RA68, 9 Dec 2026 - Compliance, its own menu item after Personal: the
    CRS, FATCA, DAC6 and DAC8 tiles, behind the one Compliance right.

    RB06, 21 Dec 2026 - and an INVESTMENTS tab (the Share Tracker), behind
    its own right. Each tab shows only with its right; the page opens with
    either, and ?tab=investments opens on the second."""
    crs = request.user.has_perm('auth.can_access_crs')
    inv = request.user.has_perm('auth.can_access_investments')
    if not (crs or inv):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    tab = 'investments' if (inv and (request.GET.get('tab') == 'investments' or not crs)) else 'compliance'
    return render(request, "compliance.html", {'show_compliance': crs, 'show_investments': inv, 'tab': tab})


@login_required
def my_profile(request):
    """My Profile page - user can update their own details"""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        menu_preference = request.POST.get('menu_preference', 'top')

        # Check email not taken by another user
        if email and User.objects.filter(email=email).exclude(id=request.user.id).exists():
            messages.error(request, 'That email address is already in use.')
            return redirect('my_profile')

        # Update user
        request.user.first_name = first_name
        request.user.last_name = last_name
        request.user.email = email
        request.user.save()

        # Update profile
        profile.menu_preference = menu_preference

        # Handle profile photo upload
        if 'profile_photo' in request.FILES:
            profile.profile_photo = request.FILES['profile_photo']

        # Handle photo removal
        if request.POST.get('remove_photo') == '1':
            if profile.profile_photo:
                profile.profile_photo.delete()
                profile.profile_photo = None

        profile.save()
        messages.success(request, 'Your profile has been updated successfully!')
        return redirect('my_profile')

    # PK-1, 30 Oct 2026 - this person's passkeys, and only theirs.
    from passkeys.models import Passkey
    context = {
        'profile': profile,
        'passkeys': Passkey.objects.filter(user=request.user),
    }
    return render(request, 'my_profile.html', context)


@login_required
@permission_required('auth.can_edit_tenants', raise_exception=True)
def upload_lease_agreement(request):
    if request.method == 'POST':
        tenant_id = request.POST.get('tenant')
        uploaded_file = request.FILES.get('lease_agreement')

        if not uploaded_file:
            messages.error(request, "No file was uploaded.")
            return redirect('admin_apms')

        try:
            # Validate file
            if not uploaded_file.name.lower().endswith('.pdf'):
                raise ValueError("Only PDF files are allowed")

            tenant_obj = tenant.objects.get(pk=tenant_id)
            if not hasattr(tenant_obj, 'prop') or not tenant_obj.prop:
                raise ValueError("No property assigned to tenant")

            property_name = tenant_obj.prop.prop_name
            lease_dir = os.path.join(settings.STATIC_ROOT, 'lease_agreements')
            os.makedirs(lease_dir, exist_ok=True)

            filename = f"{property_name} - Lease Agreement.pdf"
            file_path = os.path.join(lease_dir, filename)

            # Save file
            with open(file_path, 'wb+') as destination:
                for chunk in uploaded_file.chunks():
                    destination.write(chunk)

            messages.success(request, f"Lease agreement uploaded successfully!")
            return redirect('admin_apms')

        except Exception as e:
            messages.error(request, f"Error: {str(e)}")

        return redirect('admin_apms')
    return redirect('admin_apms')


@login_required
@permission_required('auth.can_access_tenants', raise_exception=True)
def serve_lease(request, filename):
    """Secure file serving for exact filename format"""
    try:
        # Verify filename format
        if not filename.endswith(' - Lease Agreement.pdf'):
            raise Http404("Invalid filename format")

        file_path = os.path.join(settings.STATIC_ROOT, 'lease_agreements', filename)

        if not os.path.exists(file_path):
            raise Http404("Lease agreement not found")

        # Serve with cache-control headers
        response = FileResponse(open(file_path, 'rb'), content_type='application/pdf')
        response['Cache-Control'] = 'no-store, must-revalidate'
        response['Pragma'] = 'no-cache'
        return response

    except Exception as e:
        messages.error(request, f"Error serving file: {str(e)}")
        return redirect('admin_apms')


@login_required
@permission_required('auth.can_access_properties', raise_exception=True)
def title_deeds_management(request):
    """
    List all properties with their title deed status.
    Supports POST actions: 'upload' (add/replace title deed) and 'delete'.

    Mirrors the pattern of tenant_lease_agreement view.
    """
    properties_qs = props.objects.all().order_by('prop_country', 'prop_name')

    if request.method == 'POST':
        # Edit-level permission required for upload/delete
        if not request.user.has_perm('auth.can_edit_properties'):
            messages.error(request, 'You do not have permission to modify title deeds.')
            return redirect('title_deeds_management')

        action = request.POST.get('action')
        prop_id = request.POST.get('prop_id')

        if not prop_id:
            messages.error(request, 'No property selected')
            return redirect('title_deeds_management')

        try:
            property_obj = get_object_or_404(props, pk=prop_id)

            if action == 'delete':
                if property_obj.prop_title_deed:
                    # Delete the file from storage
                    property_obj.prop_title_deed.delete()
                    property_obj.prop_title_deed_status = "No Title Deed"
                    property_obj.save()
                    messages.success(request, f'Title deed deleted for {property_obj.prop_name}!')
                else:
                    messages.warning(request, 'No title deed found to delete.')

            elif action == 'upload':
                if 'title_deed' in request.FILES:
                    uploaded_file = request.FILES['title_deed']

                    # Validate file size (10MB limit)
                    if uploaded_file.size > 10 * 1024 * 1024:
                        messages.error(request, 'File size exceeds 10MB limit')
                        return redirect('title_deeds_management')

                    # Validate file type
                    allowed_extensions = ['.pdf', '.jpg', '.jpeg', '.png']
                    file_extension = os.path.splitext(uploaded_file.name)[1].lower()

                    if file_extension not in allowed_extensions:
                        messages.error(request, 'Invalid file type. Please upload PDF or image files only.')
                        return redirect('title_deeds_management')

                    try:
                        # UO-1, 23 Oct 2026. RELEASED BEFORE THE SAVE,
                        # DELETED AFTER IT - SI-1's rule. The old order
                        # destroyed the title deed first and then saved,
                        # so a save that raised left the deed gone and
                        # the row still pointing at it.
                        released = [let_go_of_file(
                            property_obj, 'prop_title_deed')]

                        # Save new file via the FileField (uses title_deed_upload_path)
                        property_obj.prop_title_deed = uploaded_file
                        property_obj.prop_title_deed_status = "Available"
                        property_obj.save()

                        delete_unheld(props, released,
                                      ('prop_title_deed',))

                        messages.success(request, f'Title deed uploaded for {property_obj.prop_name}!')
                    except Exception as e:
                        messages.error(request, f'Error saving title deed: {str(e)}')
                else:
                    messages.error(request, 'No file selected for upload.')

            else:
                messages.error(request, 'Unknown action.')

        except Exception as e:
            messages.error(request, f'Error: {str(e)}')

        return redirect('title_deeds_management')

    context = {
        'properties': properties_qs,
    }
    return render(request, 'title_deeds_management.html', context)


@login_required
@permission_required('auth.can_edit_properties', raise_exception=True)
def upload_title_deed(request):
    if request.method == 'POST':
        # Get the selected property name
        property_name = request.POST.get('property')

        # Get the uploaded file
        uploaded_file = request.FILES.get('title_deed')

        if not uploaded_file:
            messages.error(request, "No file was uploaded.")
            return redirect('admin_apms')

        # Validate file extension
        if not uploaded_file.name.lower().endswith('.pdf'):
            messages.error(request, "Only PDF files are allowed.")
            return redirect('admin_apms')

        # Create the title_deeds directory if it doesn't exist
        title_deeds_dir = os.path.join(settings.STATIC_ROOT, 'title_deeds')
        os.makedirs(title_deeds_dir, exist_ok=True)

        # Create the filename
        filename = f'{property_name} - Title Deed.pdf'
        file_path = os.path.join(title_deeds_dir, filename)

        # Save the file
        try:
            # Delete existing file if it exists
            if os.path.exists(file_path):
                os.remove(file_path)

            with open(file_path, 'wb+') as destination:
                for chunk in uploaded_file.chunks():
                    destination.write(chunk)
            messages.success(request, f"Title deed for {property_name} uploaded successfully!")
        except Exception as e:
            messages.error(request, f"Error saving file: {str(e)}")

        return redirect('admin_apms')

    return redirect('admin_apms')

