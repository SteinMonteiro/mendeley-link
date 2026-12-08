from django.db import models
from django.utils import timezone


class MendeleyToken(models.Model):
    access_token = models.TextField()
    refresh_token = models.TextField()
    expires_at = models.DateTimeField()
    updated_at = models.DateTimeField(auto_now=True)

    def is_expired(self):
        return timezone.now() >= self.expires_at

    def __str__(self):
        return f"MendeleyToken (expires at {self.expires_at})"


class Group(models.Model):
    mendeley_id = models.CharField(max_length=255, unique=True)
    name = models.CharField(max_length=255)
    owner_name = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    synced_at = models.DateTimeField(auto_now=True)
    sync_enabled = models.BooleanField(default=False, help_text='Whether to include this group in sync operations')

    def __str__(self):
        return f"🤝 {self.name}"


class Folder(models.Model):
    mendeley_id = models.CharField(max_length=255, unique=True)
    name = models.CharField(max_length=255)
    group = models.ForeignKey(
        Group,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='folders',
        help_text='If set, this folder belongs to a group. If null, it is a personal folder.'
    )
    parent = models.ForeignKey(
        'self',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='children'
    )
    synced_at = models.DateTimeField(auto_now=True)
    sync_enabled = models.BooleanField(default=False, help_text='Whether to include this folder in sync operations')

    def __str__(self):
        prefix = "🤝" if self.group else "📁"
        return f"{prefix} {self.name}"


class Document(models.Model):
    mendeley_id = models.CharField(max_length=255, unique=True)
    title = models.CharField(max_length=500)
    authors = models.TextField(blank=True)
    year = models.IntegerField(null=True, blank=True)
    journal = models.CharField(max_length=500, blank=True)
    abstract = models.TextField(blank=True)
    folders = models.ManyToManyField(Folder, blank=True, related_name='documents')
    pdf_file = models.FileField(upload_to='pdfs/', null=True, blank=True)
    synced_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title
