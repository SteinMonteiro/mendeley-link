from django.contrib import admin
from .models import MendeleyToken, Group, Folder, Document


@admin.register(MendeleyToken)
class MendeleyTokenAdmin(admin.ModelAdmin):
    list_display = ('expires_at', 'is_expired', 'updated_at')
    readonly_fields = ('updated_at',)
    
    def is_expired(self, obj):
        return obj.is_expired()
    is_expired.boolean = True
    is_expired.short_description = 'Expired'


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner_name', 'mendeley_id', 'synced_at')
    search_fields = ('name', 'owner_name', 'mendeley_id')
    list_filter = ('synced_at',)
    readonly_fields = ('synced_at',)


@admin.register(Folder)
class FolderAdmin(admin.ModelAdmin):
    list_display = ('name', 'group', 'parent', 'mendeley_id', 'synced_at')
    search_fields = ('name', 'mendeley_id')
    list_filter = ('group', 'parent', 'synced_at')
    readonly_fields = ('synced_at',)


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ('title', 'mendeley_id', 'year', 'synced_at')
    search_fields = ('title', 'mendeley_id', 'authors')
    list_filter = ('year', 'synced_at', 'folders')
    filter_horizontal = ('folders',)
    readonly_fields = ('synced_at',)
