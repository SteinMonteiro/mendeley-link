import os
import re
import requests
from urllib.parse import urlencode, urlparse
from datetime import datetime, timedelta
from django.conf import settings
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


def _fetch_all_pages(url, access_token):
    """
    Fetch all pages from a paginated API endpoint following Link headers.
    
    Args:
        url (str): The initial API endpoint URL.
        access_token (str): The OAuth access token.
        
    Yields:
        dict: Each item from the paginated results.
    """
    headers = {'Authorization': f'Bearer {access_token}'}
    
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


def sync_library(download_pdfs=True, organize_by='folder', folder_id=None, group_id=None):
    """
    Synchronize Mendeley library with the database.
    
    Can sync the entire library or specific folders/groups to avoid timeouts.
    
    Args:
        download_pdfs (bool): Whether to download PDF files. Defaults to True.
        organize_by (str): How to organize PDFs: 'folder' or 'year'. Defaults to 'folder'.
        folder_id (int or None): If set, only sync this personal folder. If None, syncs all enabled personal folders.
        group_id (int or None): If set, only sync this group and its folders. If None, syncs all enabled groups.
        
    Returns:
        dict: Summary with keys:
            - synced_count: Number of documents synced
            - downloaded_count: Number of PDFs downloaded
            - group_count: Number of groups synced
            - personal_folder_count: Number of personal folders synced
            - errors: List of error messages
    """
    summary = {
        'synced_count': 0,
        'downloaded_count': 0,
        'group_count': 0,
        'personal_folder_count': 0,
        'errors': [],
    }
    
    try:
        access_token = get_valid_access_token()
    except Exception as e:
        summary['errors'].append(f"Failed to get access token: {str(e)}")
        return summary
    
    # ============ SYNC GROUPS ============
    try:
        # If syncing a specific group, only fetch that one; otherwise fetch all enabled groups
        if group_id:
            # Sync specific group
            try:
                group = Group.objects.get(id=group_id)
                groups_url = f'{MENDELEY_API_BASE_URL}/groups?limit=100'
                
                for group_data in _fetch_all_pages(groups_url, access_token):
                    if group_data['id'] == group.mendeley_id:
                        group.name = group_data.get('name', '')
                        group.owner_name = group_data.get('ownerName', '')
                        group.description = group_data.get('description', '')
                        group.save()
                        summary['group_count'] += 1
                        
                        # Note: Groups don't have a folder structure like personal folders
                        # Instead, we'll create a virtual folder representation for the group
                        # and fetch documents directly from the group
                        # This is handled in the SYNC DOCUMENTS section below
                        break
            except Group.DoesNotExist:
                summary['errors'].append(f"Group with id {group_id} not found.")
        else:
            # Sync all enabled groups
            groups_url = f'{MENDELEY_API_BASE_URL}/groups?limit=100'
            
            for group_data in _fetch_all_pages(groups_url, access_token):
                group, _ = Group.objects.update_or_create(
                    mendeley_id=group_data['id'],
                    defaults={
                        'name': group_data.get('name', ''),
                        'owner_name': group_data.get('ownerName', ''),
                        'description': group_data.get('description', ''),
                    }
                )
                
                # Only sync this group's documents if sync_enabled is True, unless we're syncing everything
                if group.sync_enabled or (folder_id is None and group_id is None):
                    summary['group_count'] += 1
                    
                    # Note: Groups don't have a folder structure like personal folders
                    # We'll handle documents syncing in the SYNC DOCUMENTS section below
    
    except Exception as e:
        summary['errors'].append(f"Failed to sync groups: {str(e)}")
    
    # ============ SYNC PERSONAL FOLDERS ============
    try:
        personal_folders_map = {}
        folders_url = f'{MENDELEY_API_BASE_URL}/folders?limit=100'
        
        for folder_data in _fetch_all_pages(folders_url, access_token):
            folder, _ = Folder.objects.update_or_create(
                mendeley_id=folder_data['id'],
                defaults={
                    'name': folder_data.get('name', ''),
                    'group': None,
                    'parent_id': None,
                }
            )
            personal_folders_map[folder_data['id']] = folder
            summary['personal_folder_count'] += 1
        
        # Update parent relationships for personal folders
        folders_url = f'{MENDELEY_API_BASE_URL}/folders?limit=100'
        for folder_data in _fetch_all_pages(folders_url, access_token):
            if 'parent_id' in folder_data and folder_data['parent_id']:
                folder = personal_folders_map[folder_data['id']]
                parent_folder_id = personal_folders_map.get(folder_data['parent_id'])
                if parent_folder_id:
                    folder.parent_id = parent_folder_id.id
                    folder.save()
    
    except Exception as e:
        summary['errors'].append(f"Failed to sync personal folders: {str(e)}")
    
    # ============ SYNC DOCUMENTS ============
    try:
        # Determine what to sync: folders or groups
        folders_to_sync = set()
        groups_to_sync = set()
        
        if folder_id:
            # Sync documents only for a specific personal folder
            try:
                folder = Folder.objects.get(id=folder_id, group__isnull=True)
                folders_to_sync.add(folder.mendeley_id)
            except Folder.DoesNotExist:
                summary['errors'].append(f"Personal folder with id {folder_id} not found.")
                folders_to_sync = set()
        elif group_id:
            # Sync documents only for a specific group
            try:
                group_object = Group.objects.get(id=group_id)
                groups_to_sync.add(group_object.mendeley_id)
            except Group.DoesNotExist:
                summary['errors'].append(f"Group with id {group_id} not found.")
                groups_to_sync = set()
        else:
            # Sync documents for all enabled folders and groups
            # Include personal folders with sync_enabled = True
            folders_to_sync.update(
                Folder.objects.filter(sync_enabled=True, group__isnull=True).values_list('mendeley_id', flat=True)
            )
            # Include groups with sync_enabled = True
            groups_to_sync.update(
                Group.objects.filter(sync_enabled=True).values_list('mendeley_id', flat=True)
            )
        
        # Fetch documents from personal folders
        if folders_to_sync:
            # Fetch documents folder by folder to avoid massive pagination
            for folder_mendeley_id in folders_to_sync:
                try:
                    # Use folder-specific endpoint to fetch only documents in this folder
                    documents_url = f'{MENDELEY_API_BASE_URL}/folders/{folder_mendeley_id}/documents?limit=100'
                    
                    for doc_data in _fetch_all_pages(documents_url, access_token):
                        document, created = Document.objects.update_or_create(
                            mendeley_id=doc_data['id'],
                            defaults={
                                'title': doc_data.get('title', ''),
                                'authors': ', '.join([f"{a.get('firstName', '')} {a.get('lastName', '')}".strip() 
                                                     for a in doc_data.get('authors', [])]),
                                'year': doc_data.get('year'),
                                'abstract': doc_data.get('abstract', ''),
                            }
                        )
                        
                        # Link folder to document
                        folder_obj = Folder.objects.get(mendeley_id=folder_mendeley_id)
                        document.folders.add(folder_obj)
                        summary['synced_count'] += 1
                        
                        # Download PDF if requested
                        if download_pdfs:
                            try:
                                files_url = f'{MENDELEY_API_BASE_URL}/files?document_id={doc_data["id"]}&limit=100'
                                headers = {'Authorization': f'Bearer {access_token}'}
                                
                                for file_data in _fetch_all_pages(files_url, access_token):
                                    if file_data.get('file_format') == 'PDF':
                                        # Download PDF
                                        pdf_url = f'{MENDELEY_API_BASE_URL}/files/{file_data["id"]}/content'
                                        pdf_response = requests.get(pdf_url, headers=headers, timeout=60)
                                        pdf_response.raise_for_status()
                                        
                                        # Determine save path
                                        subdir = _get_organize_path(folder_obj.name, document.year, organize_by)
                                        filename = f"{_sanitize_filename(document.title)}.pdf"
                                        
                                        # Save file to Django FileField
                                        from django.core.files.base import ContentFile
                                        document.pdf_file.save(
                                            f"{subdir}{filename}",
                                            ContentFile(pdf_response.content),
                                            save=True
                                        )
                                        
                                        summary['downloaded_count'] += 1
                                        break
                            
                            except Exception as e:
                                summary['errors'].append(f"Failed to download PDF for '{document.title}': {str(e)}")
                except Exception as e:
                    summary['errors'].append(f"Failed to sync documents from folder {folder_mendeley_id}: {str(e)}")
        
        # Fetch documents from groups
        if groups_to_sync:
            # Fetch documents group by group
            for group_mendeley_id in groups_to_sync:
                try:
                    # Note: Mendeley API may not support direct /groups/{id}/documents endpoint
                    # Try the standard endpoint first
                    documents_url = f'{MENDELEY_API_BASE_URL}/groups/{group_mendeley_id}/documents?limit=100'
                    
                    documents_fetched = False
                    try:
                        for doc_data in _fetch_all_pages(documents_url, access_token):
                            documents_fetched = True
                            document, created = Document.objects.update_or_create(
                                mendeley_id=doc_data['id'],
                                defaults={
                                    'title': doc_data.get('title', ''),
                                    'authors': ', '.join([f"{a.get('firstName', '')} {a.get('lastName', '')}".strip() 
                                                         for a in doc_data.get('authors', [])]),
                                    'year': doc_data.get('year'),
                                    'abstract': doc_data.get('abstract', ''),
                                }
                            )
                            summary['synced_count'] += 1
                            
                            # Download PDF if requested
                            if download_pdfs:
                                try:
                                    files_url = f'{MENDELEY_API_BASE_URL}/files?document_id={doc_data["id"]}&limit=100'
                                    headers = {'Authorization': f'Bearer {access_token}'}
                                    
                                    for file_data in _fetch_all_pages(files_url, access_token):
                                        if file_data.get('file_format') == 'PDF':
                                            # Download PDF
                                            pdf_url = f'{MENDELEY_API_BASE_URL}/files/{file_data["id"]}/content'
                                            pdf_response = requests.get(pdf_url, headers=headers, timeout=60)
                                            pdf_response.raise_for_status()
                                            
                                            # Get group info for organization
                                            try:
                                                group = Group.objects.get(mendeley_id=group_mendeley_id)
                                                group_name = group.name
                                            except Group.DoesNotExist:
                                                group_name = None
                                            
                                            # Determine save path
                                            subdir = _get_organize_path(group_name, document.year, organize_by)
                                            filename = f"{_sanitize_filename(document.title)}.pdf"
                                            
                                            # Save file to Django FileField
                                            from django.core.files.base import ContentFile
                                            document.pdf_file.save(
                                                f"{subdir}{filename}",
                                                ContentFile(pdf_response.content),
                                                save=True
                                            )
                                            
                                            summary['downloaded_count'] += 1
                                            break
                                
                                except Exception as e:
                                    summary['errors'].append(f"Failed to download PDF for '{document.title}': {str(e)}")
                    except requests.exceptions.HTTPError as http_err:
                        if http_err.response.status_code == 404:
                            # Group documents endpoint not available - this is expected for some Mendeley API versions
                            summary['errors'].append(
                                f"Group documents endpoint not available. The Mendeley API may not support "
                                f"direct group document access. Try syncing personal folders instead."
                            )
                        else:
                            summary['errors'].append(f"HTTP error syncing group {group_mendeley_id}: {str(http_err)}")
                    
                except Exception as e:
                    summary['errors'].append(f"Failed to sync documents from group {group_mendeley_id}: {str(e)}")
    
    except Exception as e:
        summary['errors'].append(f"Failed to sync documents: {str(e)}")
    
    return summary
