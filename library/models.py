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


class Folder(models.Model):
    mendeley_id = models.CharField(max_length=255, unique=True)
    name = models.CharField(max_length=255)
    parent = models.ForeignKey(
        'self',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='children'
    )

    def __str__(self):
        return self.name


class Document(models.Model):
    mendeley_id = models.CharField(max_length=255, unique=True)
    title = models.CharField(max_length=500)
    authors = models.TextField(blank=True)
    year = models.IntegerField(null=True, blank=True)
    abstract = models.TextField(blank=True)
    folders = models.ManyToManyField(Folder, blank=True, related_name='documents')
    pdf_file = models.FileField(upload_to='pdfs/', null=True, blank=True)
    synced_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title
