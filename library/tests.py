import os
import subprocess
import sys

from django.conf import settings
from django.test import SimpleTestCase


class ProjectSettingsTests(SimpleTestCase):
    def test_library_database_and_media_settings(self):
        self.assertIn('library', settings.INSTALLED_APPS)
        self.assertEqual(settings.DATABASES['default']['ENGINE'], 'django.db.backends.sqlite3')
        self.assertEqual(settings.DATABASES['default']['NAME'], settings.BASE_DIR / 'db.sqlite3')
        self.assertEqual(settings.MEDIA_URL, '/media/')
        self.assertEqual(settings.MEDIA_ROOT, settings.BASE_DIR / 'media')

    def test_environment_settings(self):
        env = os.environ.copy()
        env.update({
            'DJANGO_SECRET_KEY': 'test-only-key',
            'DJANGO_DEBUG': 'False',
            'MENDELEY_CLIENT_ID': 'client-id',
            'MENDELEY_CLIENT_SECRET': 'client-secret',
            'MENDELEY_REDIRECT_URI': 'http://127.0.0.1:8000/oauth/callback/',
        })
        code = (
            "from config import settings; "
            "assert settings.SECRET_KEY == 'test-only-key'; "
            "assert settings.DEBUG is False; "
            "assert settings.MENDELEY_CLIENT_ID == 'client-id'; "
            "assert settings.MENDELEY_CLIENT_SECRET == 'client-secret'; "
            "assert settings.MENDELEY_REDIRECT_URI == 'http://127.0.0.1:8000/oauth/callback/'"
        )
        subprocess.run([sys.executable, '-c', code], cwd=settings.BASE_DIR, env=env, check=True)
