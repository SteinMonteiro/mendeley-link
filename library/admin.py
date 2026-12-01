from django.contrib import admin
from .models import MendeleyToken, Folder, Document


@admin.register(MendeleyToken)
class MendeleyTokenAdmin(admin.ModelAdmin):
    list_display = ('expires_at', 'is_expired', 'updated_at')
    readonly_fields = ('updated_at',)
    
    def is_expired(self, obj):
        return obj.is_expired()
    is_expired.boolean = True
    is_expired.short_description = 'Expired'


@admin.register(Folder)
class FolderAdmin(admin.ModelAdmin):
    list_display = ('name', 'mendeley_id', 'parent')
    search_fields = ('name', 'mendeley_id')
    list_filter = ('parent',)


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ('title', 'mendeley_id', 'year', 'synced_at')
    search_fields = ('title', 'mendeley_id', 'authors')
    list_filter = ('year', 'synced_at', 'folders')
    filter_horizontal = ('folders',)
    readonly_fields = ('synced_at',)
