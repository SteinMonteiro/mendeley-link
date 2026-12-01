# Selective Sync Guide

## Overview

This guide explains the new selective sync feature that prevents timeouts when syncing large Mendeley libraries. Instead of syncing your entire library at once (which can timeout with many documents), you can now sync specific folders and groups individually.

## Key Features

### 1. Individual Sync Buttons for Folders and Groups

Each folder and group now has its own sync button (⟳ icon) next to it in the sidebar.

- **Personal Folders**: Sync individual collections from your personal library
- **Group Libraries**: Sync specific group libraries one at a time

### 2. Sync Selection Options

The dashboard now supports three syncing approaches:

#### Option A: Sync Everything (Default)
- Use the main "Sync & Organize PDFs" button at the top of the page
- Syncs all enabled folders and groups
- Use this when you've enabled selective folders/groups

#### Option B: Sync Individual Folder
- Click the ⟳ button next to a personal folder
- Syncs only that folder's documents
- Faster than full sync for large libraries

#### Option C: Sync Individual Group
- Click the ⟳ button next to a group
- Syncs only that group's documents
- Useful when working with specific group libraries

## How to Use

### Syncing a Personal Folder

1. Navigate to the dashboard
2. Look for your collection in the "My Collections" sidebar
3. Click the small ⟳ sync button next to the folder name
4. Wait for the sync to complete
5. You'll see a success message when done

### Syncing a Group

1. Navigate to the dashboard
2. Find the group in the "Group Libraries" sidebar
3. Click the ⟳ sync button next to the group name
4. Wait for the sync to complete
5. You'll see a success message when done

### Syncing Everything

1. Click the main "Sync & Organize PDFs" button at the top of the dashboard
2. Choose how to organize PDFs:
   - 📁 Mendeley Folder (default)
   - 📅 Publication Year
3. Click sync
4. The system will sync all enabled collections

## Performance Tips

### Avoiding Timeouts

1. **Start with smaller collections**: Sync individual folders first to understand their size
2. **Enable selective sync**: Only enable sync for collections you actively use
3. **Use the organize_by option**: Choose the organization method that works best for your workflow
4. **Monitor sync progress**: Check the success/warning messages after each sync

### Sync Timing

- **Small collections** (< 50 documents): Usually complete in seconds
- **Medium collections** (50-500 documents): Usually complete in 1-5 minutes
- **Large collections** (> 500 documents): May take 5-15+ minutes

If a sync takes longer than expected, it may still be processing. Don't interrupt the sync.

## Database Schema Changes

The following fields were added to track sync preferences:

### Group Model
- `sync_enabled` (BooleanField, default=False): Controls whether this group is included in full syncs

### Folder Model
- `sync_enabled` (BooleanField, default=False): Controls whether this folder is included in full syncs

## Technical Details

### sync_library() Function

The core sync function now supports targeted syncing:

```python
def sync_library(
    download_pdfs=True,
    organize_by='folder',
    folder_id=None,      # Optional: sync specific personal folder
    group_id=None        # Optional: sync specific group
):
    """
    Synchronize Mendeley library with the database.
    
    Returns:
        dict: Summary with keys:
            - synced_count: Number of documents synced
            - downloaded_count: Number of PDFs downloaded
            - group_count: Number of groups synced
            - personal_folder_count: Number of personal folders synced
            - errors: List of error messages
    """
```

### trigger_sync() View

The sync endpoint now accepts optional parameters:

```
POST /sync/

Parameters:
  - organize_by: 'folder' or 'year' (required)
  - folder_id: specific personal folder to sync (optional)
  - group_id: specific group to sync (optional)
```

## Troubleshooting

### Sync Still Timing Out?

1. Try syncing smaller folders first
2. Check your internet connection
3. Ensure the Mendeley API is accessible
4. Consider syncing without PDF downloads (`download_pdfs=False`)

### Missing Documents After Sync?

1. The sync only processes enabled folders/groups
2. Check that the folder/group has `sync_enabled=True`
3. Try a full sync to verify all collections are synced

### Sync Shows Errors

1. Check the error message details
2. Verify your Mendeley authentication is still valid
3. Try syncing the folder/group again
4. Contact support if errors persist

## Migration Guide

If you're upgrading from the old "sync everything" approach:

1. The old `sync_library()` function still works without parameters
2. All new syncs use the improved selective sync system
3. No action needed - backwards compatibility is maintained

## Future Enhancements

Possible future improvements to the selective sync system:

- [ ] Scheduled selective sync for specific folders
- [ ] Bulk enable/disable sync for multiple folders at once
- [ ] Sync progress indicator showing documents processed
- [ ] Resume failed syncs without re-syncing completed documents
- [ ] Selective PDF download (download only for specific folder/group)

## Questions or Issues?

If you encounter any issues with the selective sync feature:

1. Check the error messages displayed on the dashboard
2. Try syncing a smaller folder first to test functionality
3. Clear browser cache if buttons don't appear
4. Review the logs for detailed error information
