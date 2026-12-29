from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()

STRONG_PASSWORD = "TowerLamp-Build-42"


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


class RegistrationViewTests(TestCase):
    url = reverse("accounts:register")

    def valid_payload(self, **overrides):
        payload = {
            "username": "newbuilder",
            "email": "NewBuilder@Example.com",
            "password1": STRONG_PASSWORD,
            "password2": STRONG_PASSWORD,
        }
        payload.update(overrides)
        return payload

    def test_register_page_renders(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/register.html")
        self.assertContains(response, "Create your account")
        self.assertContains(response, 'href="/accounts/login/"')

    def test_register_creates_account_and_signs_learner_in(self):
        response = self.client.post(self.url, self.valid_payload())

        self.assertRedirects(response, reverse("learning:my_courses"))
        user = User.objects.get(username="newbuilder")
        self.assertEqual(user.email, "newbuilder@example.com")
        self.assertTrue(user.check_password(STRONG_PASSWORD))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_register_shows_welcome_and_enrollment_copy_after_signup(self):
        response = self.client.post(self.url, self.valid_payload(), follow=True)

        self.assertContains(response, "Welcome to Levelcraft, newbuilder.")
        self.assertContains(response, "Your library is empty for now")

    def test_register_respects_local_next_url(self):
        course_url = "/courses/unreal-engine-5-fundamentals/"

        response = self.client.post(
            self.url,
            self.valid_payload(next=course_url),
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, course_url)

    def test_register_token_carries_next_into_form(self):
        course_url = "/courses/unreal-engine-5-fundamentals/"

        response = self.client.get(self.url, {"next": course_url})

        self.assertContains(
            response,
            f'<input type="hidden" name="next" value="{course_url}">',
        )

    def test_register_ignores_external_next_url(self):
        response = self.client.post(
            self.url,
            self.valid_payload(next="https://evil.example/collect"),
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("learning:my_courses"))

    def test_register_rejects_duplicate_username(self):
        User.objects.create_user(
            username="newbuilder",
            email="someone@example.com",
            password=STRONG_PASSWORD,
        )

        response = self.client.post(self.url, self.valid_payload())

        self.assertEqual(response.status_code, 200)
        self.assertIn("username", response.context["form"].errors)
        self.assertEqual(User.objects.filter(username="newbuilder").count(), 1)

    def test_register_rejects_duplicate_email_regardless_of_case(self):
        User.objects.create_user(
            username="earlierlearner",
            email="NewBuilder@Example.com",
            password=STRONG_PASSWORD,
        )

        response = self.client.post(self.url, self.valid_payload())

        self.assertEqual(response.status_code, 200)
        self.assertIn("email", response.context["form"].errors)
        self.assertContains(response, "An account with this email address already exists.")
        self.assertFalse(User.objects.filter(username="newbuilder").exists())

    def test_register_rejects_mismatched_passwords(self):
        response = self.client.post(
            self.url,
            self.valid_payload(password2="Different-Password-99"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("password2", response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="newbuilder").exists())

    def test_register_rejects_weak_password(self):
        response = self.client.post(
            self.url,
            self.valid_payload(password1="12345678", password2="12345678"),
        )

        self.assertEqual(response.status_code, 200)
        errors = response.context["form"].errors
        self.assertIn("password1", errors)
        self.assertNotIn("password2", errors)
        self.assertContains(response, "This password is entirely numeric.")
        self.assertFalse(User.objects.filter(username="newbuilder").exists())

    def test_signed_in_user_is_redirected_away_from_register(self):
        user = User.objects.create_user(
            username="returning",
            password=STRONG_PASSWORD,
        )
        self.client.force_login(user)

        response = self.client.get(self.url)

        self.assertRedirects(response, reverse("learning:my_courses"))


class LoginAndLogoutViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="maya",
            email="maya@example.com",
            password=STRONG_PASSWORD,
        )

    def test_login_page_renders(self):
        response = self.client.get(reverse("accounts:login"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/login.html")
        self.assertContains(response, "Sign in")
        self.assertContains(response, reverse("accounts:register"))

    def test_login_redirects_to_my_courses(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "maya", "password": STRONG_PASSWORD},
        )

        self.assertRedirects(response, reverse("learning:my_courses"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_login_returns_to_next_url(self):
        course_url = "/courses/unreal-engine-5-fundamentals/"

        response = self.client.post(
            reverse("accounts:login"),
            {"username": "maya", "password": STRONG_PASSWORD, "next": course_url},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, course_url)

    def test_login_ignores_external_next_url(self):
        response = self.client.post(
            reverse("accounts:login"),
            {
                "username": "maya",
                "password": STRONG_PASSWORD,
                "next": "https://evil.example/",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("learning:my_courses"))

    def test_login_shows_error_for_wrong_password(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "maya", "password": "Not-The-Password-1"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "That username and password did not match.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_rejects_inactive_account(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        response = self.client.post(
            reverse("accounts:login"),
            {"username": "maya", "password": STRONG_PASSWORD},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "That username and password did not match.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_signed_in_user_is_redirected_away_from_login(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("accounts:login"))

        self.assertRedirects(response, reverse("learning:my_courses"))

    def test_logout_rejects_get_requests(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("accounts:logout"))

        self.assertEqual(response.status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)

    def test_logout_signs_learner_out_and_returns_home(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse("accounts:logout"))

        self.assertRedirects(response, reverse("core:home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_next_url_is_carried_to_register_link(self):
        course_url = "/courses/unreal-engine-5-fundamentals/"

        response = self.client.get(reverse("accounts:login"), {"next": course_url})

        self.assertContains(response, 'name="next"')
        self.assertContains(
            response,
            f'href="{reverse("accounts:register")}?next={course_url}"',
        )


class HeaderAccountStateTests(TestCase):
    def test_anonymous_header_shows_sign_in_and_register(self):
        response = self.client.get(reverse("core:home"))

        self.assertContains(response, f'href="{reverse("accounts:login")}"')
        self.assertContains(response, f'href="{reverse("accounts:register")}"')
        self.assertContains(response, "Sign in")
        self.assertContains(response, "Create account")
        self.assertNotContains(response, reverse("learning:my_courses"))

    def test_signed_in_header_shows_library_and_sign_out_form(self):
        user = User.objects.create_user(username="maya", password=STRONG_PASSWORD)
        self.client.force_login(user)

        response = self.client.get(reverse("core:home"))

        self.assertContains(response, reverse("learning:my_courses"))
        self.assertContains(response, "My Courses")
        self.assertContains(response, "Sign out")
        self.assertContains(
            response,
            f'<form class="site-actions__form" method="post" action="{reverse("accounts:logout")}">',
        )
        self.assertNotContains(response, f'href="{reverse("accounts:login")}"')
        self.assertNotContains(response, f'href="{reverse("accounts:register")}"')

    def test_my_courses_requires_login(self):
        response = self.client.get(reverse("learning:my_courses"))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("accounts:login")))
        self.assertIn("next=", response.url)
