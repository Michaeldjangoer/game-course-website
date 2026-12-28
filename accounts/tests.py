from django.contrib.auth import get_user_model
from django.test import TestCase


class CustomUserModelTests(TestCase):
    def test_custom_user_model_is_active(self):
        user_model = get_user_model()

        self.assertEqual(user_model._meta.label, "accounts.User")

    def test_user_can_be_created_with_a_hashed_password(self):
        user_model = get_user_model()

        user = user_model.objects.create_user(
            username="learner",
            email="learner@example.com",
            password="a-strong-test-password",
        )

        self.assertEqual(user.username, "learner")
        self.assertTrue(user.check_password("a-strong-test-password"))
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
