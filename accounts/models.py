from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """Custom user model for the platform.

    Defined from the start so profile fields and authentication choices can be
    added later without swapping the user model on an existing database.
    """
