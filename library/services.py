import os
import re
import requests
from urllib.parse import urlencode, urlparse
from datetime import datetime, timedelta
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone
from .models import MendeleyToken, Group, Folder, Document


MENDELEY_API_BASE_URL = 'https://api.mendeley.com'
MENDELEY_AUTHORIZE_URL = f'{MENDELEY_API_BASE_URL}/oauth/authorize'
MENDELEY_TOKEN_URL = f'{MENDELEY_API_BASE_URL}/oauth/token'


def get_authorization_url():
    """
    Build the Mendeley OAuth 2.0 login URL.
    
    Returns:
        str: The authorization URL for user login.
    """
    params = {
        'client_id': settings.MENDELEY_CLIENT_ID,
        'redirect_uri': settings.MENDELEY_REDIRECT_URI,
        'scope': 'all',
        'response_type': 'code',
    }
    return f"{MENDELEY_AUTHORIZE_URL}?{urlencode(params)}"


def exchange_code_for_token(code):
    """
    Exchange the OAuth 2.0 callback code for access and refresh tokens.
    
    Args:
        code (str): The authorization code from the callback.
        
    Returns:
        MendeleyToken: The created or updated token record.
        
    Raises:
        requests.RequestException: If the token exchange fails.
    """
    data = {
        'grant_type': 'authorization_code',
        'code': code,
        'client_id': settings.MENDELEY_CLIENT_ID,
        'client_secret': settings.MENDELEY_CLIENT_SECRET,
        'redirect_uri': settings.MENDELEY_REDIRECT_URI,
    }
    
    response = requests.post(MENDELEY_TOKEN_URL, data=data, timeout=30)
    response.raise_for_status()
    
    token_data = response.json()
    expires_at = timezone.now() + timedelta(seconds=token_data['expires_in'])
    
    # Save or update the singleton token record
    token, _ = MendeleyToken.objects.update_or_create(
        pk=1,
        defaults={
            'access_token': token_data['access_token'],
            'refresh_token': token_data['refresh_token'],
            'expires_at': expires_at,
        }
    )
    return token


def refresh_access_token():
    """
    Refresh the access token using the refresh token.
    
    Returns:
        MendeleyToken: The updated token record.
        
    Raises:
        requests.RequestException: If the token refresh fails.
        MendeleyToken.DoesNotExist: If no token exists in the database.
    """
    token = MendeleyToken.objects.get(pk=1)
    
    data = {
        'grant_type': 'refresh_token',
        'refresh_token': token.refresh_token,
        'client_id': settings.MENDELEY_CLIENT_ID,
        'client_secret': settings.MENDELEY_CLIENT_SECRET,
    }
    
    response = requests.post(MENDELEY_TOKEN_URL, data=data, timeout=30)
    response.raise_for_status()
    
    token_data = response.json()
    expires_at = timezone.now() + timedelta(seconds=token_data['expires_in'])
    
    token.access_token = token_data['access_token']
    token.refresh_token = token_data.get('refresh_token', token.refresh_token)
    token.expires_at = expires_at
    token.save()
    
    return token


def get_valid_access_token():
    """
    Get a valid access token, refreshing if necessary.
    
    Returns:
        str: A valid access token.
        
    Raises:
        MendeleyToken.DoesNotExist: If no token exists in the database.
        requests.RequestException: If token refresh fails.
    """
    token = MendeleyToken.objects.get(pk=1)
    
    if token.is_expired():
        token = refresh_access_token()
    
    return token.access_token


DOCUMENT_ACCEPT = 'application/vnd.mendeley-document.1+json'
# Marks the placeholder Folder that stands for a whole group's document list.
GROUP_FOLDER_PREFIX = 'group-'


def _fetch_all_pages(url, access_token, accept=None):
    """
    Fetch all pages from a paginated API endpoint following Link headers.
    
    Args:
        url (str): The initial API endpoint URL.
        access_token (str): The OAuth access token.
        accept (str or None): Optional Accept header (Mendeley content type).
        
    Yields:
        dict: Each item from the paginated results.
    """
    headers = {'Authorization': f'Bearer {access_token}'}
    if accept:
        headers['Accept'] = accept
    
    while url:
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        
        data = response.json()
        items = data if isinstance(data, list) else data.get('items', [])
        
        for item in items:
            yield item
        
        # Check for next page in Link header
        url = None
        link_header = response.headers.get('Link', '')
        if link_header:
            for link in link_header.split(','):
                if 'rel="next"' in link:
                    # Extract URL from <url>
                    match = re.search(r'<([^>]+)>', link)
                    if match:
                        url = match.group(1)
                    break


def _sanitize_filename(title):
    """
    Sanitize a document title for use as a filename.
    
    Args:
        title (str): The document title.
        
    Returns:
        str: A safe filename.
    """
    # Remove invalid filename characters
    filename = re.sub(r'[<>:"/\\|?*]', '', title)
    # Replace spaces with underscores
    filename = re.sub(r'\s+', '_', filename)
    # Limit length
    filename = filename[:200]
    return filename or 'document'


def _get_organize_path(folder_name, year, organize_by):
    """
    Build the subdirectory path for PDF organization.
    
    Args:
        folder_name (str or None): The Mendeley folder name.
        year (int or None): The document year.
        organize_by (str): Either 'folder' or 'year'.
        
    Returns:
        str: The subdirectory path (or empty string for root).
    """
    if organize_by == 'year':
        return f"{year}/" if year else "Unfiled/"
    else:  # organize_by == 'folder'
        return f"{folder_name}/" if folder_name else "Unfiled/"


def _save_document(doc_data):
    """Create or update a Document from Mendeley document JSON."""
    document, _ = Document.objects.update_or_create(
        mendeley_id=doc_data['id'],
        defaults={
            'title': (doc_data.get('title') or '')[:500],
            'authors': ', '.join(
                f"{a.get('first_name', '')} {a.get('last_name', '')}".strip()
                for a in doc_data.get('authors') or []
            ),
            'year': doc_data.get('year'),
            'journal': (doc_data.get('source') or '')[:500],
            'abstract': doc_data.get('abstract') or '',
        }
    )
    return document


def _download_pdf(document, access_token, container_name, organize_by, summary):
    """Download the first PDF attached to a document, skipping if already stored."""
    if document.pdf_file:
        return
    headers = {'Authorization': f'Bearer {access_token}'}
    try:
        files_url = f'{MENDELEY_API_BASE_URL}/files?document_id={document.mendeley_id}&limit=100'
        for file_data in _fetch_all_pages(files_url, access_token):
            if file_data.get('mime_type') != 'application/pdf':
                continue
            pdf_response = requests.get(
                f'{MENDELEY_API_BASE_URL}/files/{file_data["id"]}',
                headers=headers, timeout=60,
            )
            pdf_response.raise_for_status()
            
            subdir = _get_organize_path(container_name, document.year, organize_by)
            filename = f"{_sanitize_filename(document.title)}.pdf"
            document.pdf_file.save(f"{subdir}{filename}", ContentFile(pdf_response.content), save=True)
            summary['downloaded_count'] += 1
            break
    except Exception as e:
        summary['errors'].append(f"Failed to download PDF for '{document.title}': {str(e)}")


def sync_structure():
    """
    Fetch the list of groups and personal collections (no documents, no PDFs).
    
    Returns:
        dict: group_count, personal_folder_count, errors.
    """
    summary = {'group_count': 0, 'personal_folder_count': 0, 'group_folder_count': 0, 'errors': []}
    
    try:
        access_token = get_valid_access_token()
    except Exception as e:
        summary['errors'].append(f"Failed to get access token: {str(e)}")
        return summary
    
    try:
        for group_data in _fetch_all_pages(f'{MENDELEY_API_BASE_URL}/groups?limit=100', access_token):
            Group.objects.update_or_create(
                mendeley_id=group_data['id'],
                defaults={
                    'name': group_data.get('name', ''),
                    'owner_name': (group_data.get('owner') or {}).get('name', ''),
                    'description': group_data.get('description', ''),
                }
            )
            summary['group_count'] += 1
    except Exception as e:
        summary['errors'].append(f"Failed to sync groups: {str(e)}")
    
    try:
        summary['personal_folder_count'] += _sync_folder_tree(
            f'{MENDELEY_API_BASE_URL}/folders?limit=100', access_token, None
        )
    except Exception as e:
        summary['errors'].append(f"Failed to sync personal folders: {str(e)}")
    
    # Collections (and sub-collections) that live inside each group
    for group in Group.objects.all():
        try:
            summary['group_folder_count'] += _sync_folder_tree(
                f'{MENDELEY_API_BASE_URL}/folders?group_id={group.mendeley_id}&limit=100', access_token, group
            )
        except Exception as e:
            summary['errors'].append(f"Failed to sync folders for group '{group.name}': {str(e)}")
    
    return summary


def _sync_folder_tree(url, access_token, group):
    """Fetch folders from `url` and store them (with parent links) under `group` (None for personal)."""
    folders_data = list(_fetch_all_pages(url, access_token))
    folders_map = {}
    for folder_data in folders_data:
        folder, _ = Folder.objects.update_or_create(
            mendeley_id=folder_data['id'],
            defaults={'name': folder_data.get('name', ''), 'group': group},
        )
        folders_map[folder_data['id']] = folder
    
    for folder_data in folders_data:
        parent = folders_map.get(folder_data.get('parent_id'))
        folder = folders_map[folder_data['id']]
        if folder.parent_id != (parent.id if parent else None):
            folder.parent = parent
            folder.save()
    
    return len(folders_data)


def sync_folder_documents(folder):
    """
    Fetch document metadata (titles, authors, ...) for a collection or group folder.
    PDFs are not downloaded.
    
    Args:
        folder (Folder): A personal folder or a group's virtual folder.
        
    Returns:
        int: Number of documents synced.
        
    Raises:
        requests.RequestException: If the API call fails.
    """
    access_token = get_valid_access_token()
    
    if folder.group_id and folder.mendeley_id.startswith(GROUP_FOLDER_PREFIX):
        scope = f'group_id={folder.group.mendeley_id}'
    elif folder.group_id:
        scope = f'group_id={folder.group.mendeley_id}&folder_id={folder.mendeley_id}'
    else:
        scope = f'folder_id={folder.mendeley_id}'
    url = f'{MENDELEY_API_BASE_URL}/documents?{scope}&view=all&limit=100'
    
    count = 0
    for doc_data in _fetch_all_pages(url, access_token, DOCUMENT_ACCEPT):
        document = _save_document(doc_data)
        document.folders.add(folder)
        count += 1
    return count


def get_group_folder(group):
    """Get or create the virtual folder that holds a group's documents."""
    folder, _ = Folder.objects.update_or_create(
        mendeley_id=f'{GROUP_FOLDER_PREFIX}{group.mendeley_id}',
        defaults={'name': group.name, 'group': group, 'parent': None},
    )
    return folder


def sync_document_pdf(document, organize_by='folder'):
    """
    Download the PDF for a single document.
    
    Returns:
        dict: downloaded_count and errors.
    """
    summary = {'downloaded_count': 0, 'errors': []}
    try:
        access_token = get_valid_access_token()
    except Exception as e:
        summary['errors'].append(f"Failed to get access token: {str(e)}")
        return summary
    
    folder = (
        document.folders.exclude(mendeley_id__startswith=GROUP_FOLDER_PREFIX).first()
        or document.folders.first()
    )
    _download_pdf(document, access_token, folder.name if folder else None, organize_by, summary)
    return summary


def sync_folder_pdfs(folder, organize_by='folder'):
    """
    Download PDFs for all documents in a folder.
    
    Args:
        folder (Folder): The folder to sync PDFs for.
        organize_by (str): Either 'folder' or 'year' for PDF organization.
        
    Returns:
        dict: downloaded_count, skipped_count, errors, and total_count.
    """
    summary = {'downloaded_count': 0, 'skipped_count': 0, 'errors': [], 'total_count': 0}
    try:
        access_token = get_valid_access_token()
    except Exception as e:
        summary['errors'].append(f"Failed to get access token: {str(e)}")
        return summary
    
    documents = Document.objects.filter(folders=folder)
    summary['total_count'] = documents.count()
    
    for document in documents:
        if document.pdf_file:
            summary['skipped_count'] += 1
        else:
            _download_pdf(document, access_token, folder.name, organize_by, summary)
    
    return summary
