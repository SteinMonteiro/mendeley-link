from django.shortcuts import render, redirect
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Count
from django.views.decorators.http import require_http_methods
from django.contrib.auth.decorators import login_required
from library.models import MendeleyToken, Group, Folder, Document
from library.services import (
    get_authorization_url,
    exchange_code_for_token,
    sync_library,
)


@require_http_methods(['GET'])
def dashboard(request):
    """
    Display the dashboard with connection status, search, filters, and documents.
    Shows personal folders and groups separately.
    """
    # Check connection status
    has_token = MendeleyToken.objects.filter(pk=1).exists()
    
    # Get search query
    search_query = request.GET.get('search', '').strip()
    
    # Get filter parameters
    folder_id = request.GET.get('folder')
    group_id = request.GET.get('group')
    year = request.GET.get('year')
    
    # Build queryset
    documents = Document.objects.all().select_related().prefetch_related('folders').order_by('-synced_at')
    
    # Apply search filter
    if search_query:
        documents = documents.filter(
            Q(title__icontains=search_query) |
            Q(authors__icontains=search_query)
        )
    
    # Apply folder filter
    if folder_id:
        documents = documents.filter(folders__id=folder_id)
    
    # Apply group filter (documents linked to folders in a group)
    if group_id:
        documents = documents.filter(folders__group__id=group_id)
    
    # Apply year filter
    if year:
        documents = documents.filter(year=year)
    
    # Remove duplicates if multiple filters are applied
    documents = documents.distinct()
    
    # Get unique years for year filter
    years = sorted(
        Document.objects.exclude(year__isnull=True)
        .values_list('year', flat=True)
        .distinct()
    )
    
    # Get personal folders and groups with document counts
    personal_folders = Folder.objects.filter(group__isnull=True).annotate(
        doc_count=Count('documents', distinct=True)
    ).order_by('name')
    
    groups = Group.objects.annotate(
        doc_count=Count('folders__documents', distinct=True)
    ).order_by('name')
    
    # Paginate results
    paginator = Paginator(documents, 20)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    
    context = {
        'has_token': has_token,
        'search_query': search_query,
        'page_obj': page_obj,
        'personal_folders': personal_folders,
        'groups': groups,
        'years': years,
        'selected_folder': folder_id,
        'selected_group': group_id,
        'selected_year': year,
    }
    
    return render(request, 'library/dashboard.html', context)


@require_http_methods(['GET'])
def mendeley_login(request):
    """
    Redirect user to Mendeley OAuth login.
    """
    authorization_url = get_authorization_url()
    return redirect(authorization_url)


@require_http_methods(['GET'])
def logout_mendeley(request):
    """
    Logout by deleting the Mendeley token.
    """
    try:
        MendeleyToken.objects.filter(pk=1).delete()
        messages.success(request, "Successfully disconnected from Mendeley.")
    except Exception as e:
        messages.error(request, f"Failed to disconnect: {str(e)}")
    
    return redirect('dashboard')


@require_http_methods(['GET'])
def mendeley_callback(request):
    """
    Handle OAuth callback from Mendeley.
    """
    code = request.GET.get('code')
    error = request.GET.get('error')
    
    if error:
        messages.error(request, f"Mendeley login failed: {error}")
        return redirect('dashboard')
    
    if not code:
        messages.error(request, "No authorization code received from Mendeley.")
        return redirect('dashboard')
    
    try:
        exchange_code_for_token(code)
        messages.success(request, "Successfully connected to Mendeley! Your library is ready to sync.")
    except Exception as e:
        messages.error(request, f"Failed to exchange code for token: {str(e)}")
    
    return redirect('dashboard')


@require_http_methods(['POST'])
def trigger_sync(request):
    """
    Trigger library sync and PDF organization.
    
    Can sync the entire library or specific folders/groups based on parameters.
    Handles timeouts gracefully and provides user feedback.
    
    POST parameters:
        - organize_by: 'folder' or 'year' for PDF organization
        - folder_id: (optional) specific personal folder to sync
        - group_id: (optional) specific group to sync
    """
    import requests
    
    organize_by = request.POST.get('organize_by', 'folder')
    folder_id = request.POST.get('folder_id')
    group_id = request.POST.get('group_id')
    
    if organize_by not in ['folder', 'year']:
        messages.error(request, "Invalid organize_by value.")
        return redirect('dashboard')
    
    # Convert to int if provided
    folder_id = int(folder_id) if folder_id else None
    group_id = int(group_id) if group_id else None
    
    try:
        summary = sync_library(download_pdfs=True, organize_by=organize_by, folder_id=folder_id, group_id=group_id)
        
        sync_target = "entire library"
        if folder_id:
            try:
                folder = Folder.objects.get(id=folder_id)
                sync_target = f"folder '{folder.name}'"
            except Folder.DoesNotExist:
                pass
        elif group_id:
            try:
                group = Group.objects.get(id=group_id)
                sync_target = f"group '{group.name}'"
            except Group.DoesNotExist:
                pass
        
        if summary['errors']:
            error_msg = '; '.join(summary['errors'][:3])
            messages.warning(
                request,
                f"Sync completed with issues for {sync_target}. Synced {summary['synced_count']} documents, "
                f"downloaded {summary['downloaded_count']} PDFs. Errors: {error_msg}"
            )
        else:
            messages.success(
                request,
                f"✓ Sync complete for {sync_target}! Synced {summary['synced_count']} documents, "
                f"downloaded {summary['downloaded_count']} PDFs."
            )
    except (requests.Timeout, requests.ConnectTimeout):
        messages.warning(
            request,
            "⏱️ Sync operation took too long. Try syncing a specific folder or group instead of the entire library. "
            "Alternatively, disable PDF downloads to speed up the process."
        )
    except Exception as e:
        error_str = str(e)
        if 'timeout' in error_str.lower():
            messages.error(
                request,
                "⏱️ Sync timed out. This usually means:\n"
                "1. Your library is very large - try syncing a specific folder\n"
                "2. The Mendeley API is slow - try again in a few moments\n"
                "3. Your internet connection is unstable\n"
                f"Error details: {error_str[:100]}"
            )
        else:
            messages.error(request, f"Sync failed: {error_str}")
    
    return redirect('dashboard')
