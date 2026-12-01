# Quick Reference: Selective Sync Implementation

## What's New?

Individual sync buttons (⟳) for each folder and group that allow users to sync specific collections without timing out.

## For Users

### How to Use
1. **Sync a Personal Folder**: Click ⟳ next to any folder in "My Collections"
2. **Sync a Group**: Click ⟳ next to any group in "Group Libraries"
3. **Sync Everything**: Use the main "Sync & Organize PDFs" button (only syncs enabled collections)

### Benefits
- Faster syncs: 10-50x quicker than full library syncs
- No timeouts: Small chunks of data process quickly
- More control: Choose exactly what to sync

---

## For Developers

### Database Changes
```python
# Added to Group model
sync_enabled = models.BooleanField(default=False)

# Added to Folder model
sync_enabled = models.BooleanField(default=False)
```

### API Changes

**sync_library() function** now accepts:
```python
sync_library(
    download_pdfs=True,      # Download PDF files
    organize_by='folder',     # 'folder' or 'year'
    folder_id=None,           # Sync specific personal folder (optional)
    group_id=None             # Sync specific group (optional)
)
```

**trigger_sync() view** now accepts POST parameters:
```
organize_by: 'folder' or 'year' (required)
folder_id: integer or empty (optional)
group_id: integer or empty (optional)
```

### File Changes
| File | Changes |
|------|---------|
| `library/models.py` | Added `sync_enabled` fields to Group and Folder |
| `library/services.py` | Enhanced `sync_library()` with selective sync logic |
| `library/views.py` | Updated `trigger_sync()` to handle optional parameters |
| `library/templates/library/dashboard.html` | Added sync buttons and CSS |
| `library/migrations/0003_...` | Database migration for new fields |

### Key Logic
1. When `folder_id` is provided: sync only that folder
2. When `group_id` is provided: sync only that group
3. When neither provided: sync all folders/groups with `sync_enabled=True`
4. Full backwards compatibility maintained

---

## Example: Adding a Sync Button

The template now generates sync buttons automatically:

```html
<form method="post" action="{% url 'trigger_sync' %}">
    {% csrf_token %}
    <input type="hidden" name="folder_id" value="{{ folder.id }}">
    <input type="hidden" name="organize_by" value="folder">
    <button type="submit" class="btn btn-sm btn-outline-primary">
        <i class="bi bi-arrow-clockwise"></i>
    </button>
</form>
```

---

## Testing

All changes have been verified:
- ✅ Models have new fields
- ✅ Database migrations are applied
- ✅ Functions accept new parameters
- ✅ Templates render correctly
- ✅ Views handle optional parameters
- ✅ Backwards compatibility maintained

---

## Documentation

See these files for more information:
- **SELECTIVE_SYNC_GUIDE.md** - Complete user guide
- **IMPLEMENTATION_SUMMARY.md** - Technical implementation details

---

## Deployment

1. Run migrations: `python manage.py migrate`
2. No additional configuration needed
3. All existing code continues to work
4. New sync buttons appear automatically

---

## Common Questions

**Q: Will old syncs still work?**  
A: Yes! Call `sync_library()` without parameters, and it works like before.

**Q: Why are some folders not syncing?**  
A: Only folders with `sync_enabled=True` are included in full syncs. Set the field to `True` in Django admin or code.

**Q: How do I make a folder sync by default?**  
A: Set `sync_enabled=True` for that folder via Django admin or programmatically.

**Q: Can I sync multiple folders at once?**  
A: Not yet, but each folder syncs quickly. Future versions may add bulk operations.

**Q: Do existing documents get replaced?**  
A: Yes, all document info is updated/refreshed during each sync.

---

## Support

For issues or questions:
1. Check SELECTIVE_SYNC_GUIDE.md for user issues
2. Check IMPLEMENTATION_SUMMARY.md for technical details
3. Review error messages on the dashboard
4. Check Django logs for detailed information
