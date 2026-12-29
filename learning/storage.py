import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateMediaStorage(FileSystemStorage):
    """Store lesson videos outside the publicly served media directory.

    Files are written under ``PRIVATE_MEDIA_ROOT`` and have no public URL; the
    only way to read them is through the enrollment-checked streaming view.
    The root is resolved on every access so settings overrides (for example in
    tests) take effect immediately.
    """

    @property
    def base_location(self):
        return os.fspath(settings.PRIVATE_MEDIA_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    @property
    def base_url(self):
        return None


private_media_storage = PrivateMediaStorage()
