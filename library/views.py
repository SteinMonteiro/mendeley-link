import os
import tempfile
import zipfile

from django.http import FileResponse, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.utils.http import url_has_allowed_host_and_scheme
from django.core.paginator import Paginator
from django.db.models import Q, Count
from django.views.decorators.http import require_http_methods
from django.contrib.auth.decorators import login_required
from library.models import MendeleyToken, Group, Folder, Document
from library.services import (
    get_authorization_url,
    exchange_code_for_token,
    sync_structure,
    sync_folder_documents,
    sync_document_pdf,
    sync_folder_pdfs,
    get_group_folder,
    GROUP_FOLDER_PREFIX,
    _sanitize_filename,
)


def _real_folders():
    """Folders that exist in Mendeley (excludes the placeholder that represents a whole group)."""
    return Folder.objects.exclude(mendeley_id__startswith=GROUP_FOLDER_PREFIX)


def _flatten_tree(folders):
    """Order folders depth-first (parents before children) and set `.depth` on each."""
    children = {}
    for folder in folders:
        children.setdefault(folder.parent_id, []).append(folder)
    
    ordered = []
    
    def walk(parent_id, depth):
        for folder in children.get(parent_id, []):
            folder.depth = depth
            ordered.append(folder)
            walk(folder.id, depth + 1)
    
    walk(None, 0)
    return ordered


def _resolve_scope(folder_id, group_id):
    """Return (documents, name) for the selected collection or group, or (None, None)."""
    if group_id:
        group = Group.objects.filter(id=group_id).first()
        if group:
            return Document.objects.filter(folders__group=group).distinct(), group.name
    elif folder_id:
        folder = _real_folders().filter(id=folder_id).first()
        if folder:
            return Document.objects.filter(folders=folder).distinct(), folder.name
    return None, None


def _load_documents(request, folder_id, group_id, force):
    """Fetch document metadata for the selected collection/group if not stored yet (or if forced)."""
    if group_id:
        group = Group.objects.filter(id=group_id).first()
        folder = get_group_folder(group) if group else None
    else:
        folder = _real_folders().filter(id=folder_id).first()
    
    if folder is None or not (force or not folder.documents.exists()):
        return
    
    try:
        sync_folder_documents(folder)
    except Exception as e:
        messages.error(request, f"Could not load documents for '{folder.name}': {e}")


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
    sort_by = request.GET.get('sort', '-synced_at')
    
    if folder_id and not folder_id.isdigit():
        folder_id = None
    if group_id and not group_id.isdigit():
        group_id = None
    
    if has_token and (folder_id or group_id):
        _load_documents(request, folder_id, group_id, force=request.GET.get('refresh') == '1')
    
    _, scope_name = _resolve_scope(folder_id, group_id)
    
    # Build queryset
    documents = Document.objects.all().select_related().prefetch_related('folders')
    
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
    
    # Apply sorting with validation
    valid_sorts = ['title', '-title', 'authors', '-authors', 'year', '-year', 'journal', '-journal', 'synced_at', '-synced_at']
    if sort_by not in valid_sorts:
        sort_by = '-synced_at'
    documents = documents.order_by(sort_by)
    
    # Get unique years for year filter
    years = sorted(
        Document.objects.exclude(year__isnull=True)
        .values_list('year', flat=True)
        .distinct()
    )
    
    # Collections (with sub-collections) and groups, with document counts
    folder_counts = _real_folders().annotate(doc_count=Count('documents', distinct=True)).order_by('name')
    personal_folders = _flatten_tree([f for f in folder_counts if f.group_id is None])
    
    group_folders = {}
    for f in folder_counts:
        if f.group_id is not None:
            group_folders.setdefault(f.group_id, []).append(f)
    
    groups = list(Group.objects.annotate(
        doc_count=Count('folders__documents', distinct=True)
    ).order_by('name'))
    for group in groups:
        group.tree = _flatten_tree(group_folders.get(group.id, []))
    
    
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
        'selected_name': scope_name,
        'sort_by': sort_by,
    }
    
    return render(request, 'library/dashboard.html', context)


@require_http_methods(['GET'])
def download_zip(request):
    """
    Zip the already-downloaded PDFs of a collection or group and send them to the browser.
    
    GET parameters:
        - folder or group: the id of the collection or group
    """
    folder_id = request.GET.get('folder', '')
    group_id = request.GET.get('group', '')
    documents, name = _resolve_scope(
        folder_id if folder_id.isdigit() else None,
        group_id if group_id.isdigit() else None,
    )
    if documents is None:
        return HttpResponse("Collection or group not found.", status=404, content_type='text/plain')
    
    zip_name = _sanitize_filename(name)
    archive = tempfile.TemporaryFile()
    used_names = set()
    added = 0
    
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_STORED) as zf:
        for doc in documents.exclude(pdf_file='').exclude(pdf_file__isnull=True):
            try:
                path = doc.pdf_file.path
            except (ValueError, NotImplementedError):
                continue
            if not os.path.isfile(path):
                continue
            
            base = _sanitize_filename(doc.title)
            entry, n = f"{base}.pdf", 1
            while entry in used_names:
                n += 1
                entry = f"{base}_{n}.pdf"
            used_names.add(entry)
            
            zf.write(path, arcname=f"{zip_name}/{entry}")
            added += 1
    
    if not added:
        archive.close()
        return HttpResponse(
            "No PDFs have been downloaded for this list yet. Use \"Sync PDF\" on the documents first.",
            status=404, content_type='text/plain',
        )
    
    archive.seek(0)
    return FileResponse(archive, as_attachment=True, filename=f"{zip_name}.zip", content_type='application/zip')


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
    Refresh the list of collections and groups (no documents or PDFs).
    """
    summary = sync_structure()
    
    if summary['errors']:
        messages.warning(request, "Refresh completed with issues: " + '; '.join(summary['errors'][:3]))
    else:
        messages.success(
            request,
            f"Refreshed {summary['personal_folder_count']} collections, {summary['group_count']} groups "
            f"and {summary['group_folder_count']} group collections."
        )
    return redirect('dashboard')


@require_http_methods(['POST'])
def sync_document(request, document_id):
    """
    Download the PDF for a single document.
    
    POST parameters:
        - organize_by: 'folder' or 'year' for PDF organization
        - next: URL to return to
    """
    document = get_object_or_404(Document, id=document_id)
    organize_by = request.POST.get('organize_by', 'folder')
    if organize_by not in ['folder', 'year']:
        organize_by = 'folder'
    
    summary = sync_document_pdf(document, organize_by=organize_by)
    
    if summary['errors']:
        messages.error(request, summary['errors'][0])
    elif summary['downloaded_count']:
        messages.success(request, f"Downloaded PDF for '{document.title}'.")
    else:
        messages.info(request, f"No PDF available in Mendeley for '{document.title}'.")
    
    next_url = request.POST.get('next', '')
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('dashboard')


@require_http_methods(['POST'])
def sync_folder_all(request):
    """
    Download PDFs for all documents in a folder or group.
    
    POST parameters:
        - folder: the id of the folder
        - group: the id of the group
    """
    folder_id = request.POST.get('folder', '')
    group_id = request.POST.get('group', '')
    
    folder = None
    if folder_id.isdigit():
        folder = Folder.objects.filter(id=folder_id).first()
    elif group_id.isdigit():
        group = Group.objects.filter(id=group_id).first()
        if group:
            folder = get_group_folder(group)
    
    if not folder:
        messages.error(request, "Folder or group not found.")
        return redirect('dashboard')
    
    summary = sync_folder_pdfs(folder, organize_by='folder')
    
    if summary['errors']:
        messages.warning(request, f"Synced {summary['downloaded_count']} PDFs with {len(summary['errors'])} errors: " + '; '.join(summary['errors'][:3]))
    else:
        messages.success(request, f"Downloaded {summary['downloaded_count']} PDFs ({summary['skipped_count']} already downloaded out of {summary['total_count']} total).")
    
    return redirect('dashboard')
