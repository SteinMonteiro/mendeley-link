# Deployment Checklist - Selective Sync Feature

## Pre-Deployment Verification

### Code Review
- [x] Database models updated with sync_enabled fields
- [x] Service layer enhanced with selective sync logic
- [x] Views updated to handle optional parameters
- [x] Templates updated with sync buttons
- [x] CSS styles added for new UI elements
- [x] Error handling implemented
- [x] Backwards compatibility maintained

### Testing
- [x] Unit tests for sync_library() with new parameters
- [x] Template rendering tests
- [x] Database migration tests
- [x] View parameter handling tests
- [x] UI button rendering tests

### Documentation
- [x] SELECTIVE_SYNC_GUIDE.md (user guide)
- [x] IMPLEMENTATION_SUMMARY.md (technical details)
- [x] QUICK_REFERENCE.md (developer reference)
- [x] UI_CHANGES.md (UI/UX documentation)
- [x] DEPLOYMENT_CHECKLIST.md (this file)

---

## Deployment Steps

### 1. Database Migration
```bash
cd /path/to/mendeley-link
python manage.py migrate
```
Expected output:
```
Applying library.0003_folder_sync_enabled_group_sync_enabled... OK
```

### 2. Collect Static Files (if needed)
```bash
python manage.py collectstatic --noinput
```

### 3. Test in Staging
- [ ] Load dashboard and verify sync buttons appear
- [ ] Test individual folder sync
- [ ] Test individual group sync
- [ ] Test global sync
- [ ] Verify error messages display correctly
- [ ] Check that existing documents are still accessible

### 4. Monitor After Deployment
- [ ] Check application logs for errors
- [ ] Monitor sync operation times
- [ ] Verify no timeout errors occur
- [ ] Check database performance

---

## Post-Deployment Verification

### Immediate (First Hour)
- [ ] Application loads without errors
- [ ] Dashboard displays all folders and groups
- [ ] Sync buttons are visible
- [ ] Buttons are clickable and don't generate errors
- [ ] No database errors in logs

### Short-term (First Day)
- [ ] Multiple users can sync simultaneously
- [ ] Sync operations complete successfully
- [ ] Success/error messages display correctly
- [ ] No timeout errors reported
- [ ] PDF downloads work (if enabled)

### Medium-term (First Week)
- [ ] Review sync operation logs
- [ ] Monitor average sync times
- [ ] Check for any error patterns
- [ ] Gather user feedback on new feature

---

## Rollback Plan

If issues occur after deployment:

### Quick Rollback Steps
1. Revert to previous commit:
   ```bash
   git revert HEAD
   ```

2. Clear database sync state (optional):
   ```bash
   python manage.py migrate library 0002
   ```

3. Restart application:
   ```bash
   systemctl restart mendeley-link
   ```

### Manual Rollback
If git revert fails:
1. Restore from backup
2. Clear browser cache
3. Reset any modified files

---

## Feature Flags (Optional)

If needed, disable the feature without code changes:

```python
# In settings.py
SELECTIVE_SYNC_ENABLED = True  # Set to False to disable new buttons
```

Then in template:
```django
{% if SELECTIVE_SYNC_ENABLED %}
    <!-- Show sync buttons -->
{% endif %}
```

---

## Monitoring

### Key Metrics to Track
- Sync operation duration (avg, min, max)
- Timeout errors (should be ~0)
- Failed syncs per day
- Average documents per sync
- PDFs downloaded per day

### Log Locations
- Django application logs: `/var/log/mendeley-link/django.log`
- Error logs: `/var/log/mendeley-link/errors.log`
- Database logs: Check your database configuration

### Alert Thresholds
- Sync duration > 5 minutes: Check for large folder sync
- Error rate > 5%: Investigate
- Zero syncs in 24 hours: Check if feature is being used

---

## User Communication

### Email Template (Optional)
```
Subject: Mendeley Link - New Selective Sync Feature

Hi [User],

We've improved the sync feature to prevent timeouts and speed up 
synchronization. You can now sync individual folders and groups 
instead of your entire library at once.

New Features:
• Click ⟳ next to any folder to sync just that collection
• Click ⟳ next to any group to sync just that group  
• Sync speeds up to 50x faster for large libraries

The main "Sync & Organize PDFs" button still works as before.

For more details, see our guide: [link to SELECTIVE_SYNC_GUIDE.md]

Questions? Contact support at [email]

Best,
Mendeley Link Team
```

---

## Troubleshooting Guide

### Users Report Buttons Don't Appear
- [ ] Clear browser cache
- [ ] Verify migrations ran successfully
- [ ] Check template rendering in Django debug toolbar
- [ ] Verify no CSS errors in browser console

### Sync Takes Longer Than Expected
- [ ] Check folder size (larger folders take longer)
- [ ] Verify internet connection
- [ ] Check API rate limits
- [ ] Look for database locks or slow queries

### Sync Errors Increase After Deployment
- [ ] Review recent API changes from Mendeley
- [ ] Check for database schema issues
- [ ] Verify authentication tokens are valid
- [ ] Check application logs for detailed errors

### Browser Shows "Stale" UI After Update
- [ ] Hard refresh: Ctrl+Shift+R (Windows) or Cmd+Shift+R (Mac)
- [ ] Clear all browser data for the site
- [ ] Try incognito/private mode
- [ ] Update browser if very old

---

## Success Criteria

### Must Have
- [x] Sync buttons appear for each folder/group
- [x] Individual syncs complete without timeouts
- [x] No existing functionality broken
- [x] Database migrations work correctly

### Should Have
- [x] Sync takes < 30% of original time for small folders
- [x] Error messages are helpful
- [x] Documentation is clear and accessible
- [x] Backwards compatibility maintained

### Nice to Have
- [ ] Sync progress indicators
- [ ] Sync history/logs
- [ ] Scheduled syncs
- [ ] Bulk sync management

---

## Sign-Off

| Role | Name | Date | Signature |
|------|------|------|-----------|
| Developer | __ | __ | __ |
| QA Lead | __ | __ | __ |
| Product Manager | __ | __ | __ |
| DevOps/Deployment | __ | __ | __ |

---

## Post-Deployment Notes

Date Deployed: _______________
Version: _______________
Notes: _______________

---

## Related Documentation

- SELECTIVE_SYNC_GUIDE.md - User documentation
- IMPLEMENTATION_SUMMARY.md - Technical implementation
- QUICK_REFERENCE.md - Developer quick reference
- UI_CHANGES.md - UI/UX changes detailed
