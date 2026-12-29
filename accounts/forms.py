from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import User


class RegistrationForm(UserCreationForm):
    """Create a learner account with a required, case-insensitively unique email."""

    email = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(
            attrs={
                "autocomplete": "email",
                "placeholder": "you@example.com",
                "class": "form-input",
            }
        ),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")
        widgets = {
            "username": forms.TextInput(
                attrs={
                    "autocomplete": "username",
                    "autofocus": True,
                    "placeholder": "Choose a username",
                    "class": "form-input",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].help_text = (
            "You will use this to sign in. Letters, digits, and @/./+/-/_ only."
        )
        self.fields["password1"].label = "Password"
        self.fields["password1"].help_text = (
            "At least 8 characters. Avoid common or entirely numeric passwords."
        )
        self.fields["password1"].widget.attrs.update(
            {
                "autocomplete": "new-password",
                "placeholder": "Create a password",
                "class": "form-input",
            }
        )
        self.fields["password2"].label = "Confirm password"
        self.fields["password2"].help_text = ""
        self.fields["password2"].widget.attrs.update(
            {
                "autocomplete": "new-password",
                "placeholder": "Type your password again",
                "class": "form-input",
            }
        )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email address already exists."
            )
        return email

    def validate_password_for_user(self, user, **kwargs):
        """Attach password-strength errors to the password field, not its confirmation."""
        kwargs.setdefault("password_field_name", "password1")
        super().validate_password_for_user(user, **kwargs)


class LoginForm(AuthenticationForm):
    """Sign in with a username and password, using the site's field styles."""

    error_messages = {
        "invalid_login": "That username and password did not match. Please try again.",
        "inactive": "This account is inactive. Please contact support.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Username"
        self.fields["username"].widget.attrs.update(
            {
                "autocomplete": "username",
                "autofocus": True,
                "placeholder": "Your username",
                "class": "form-input",
            }
        )
        self.fields["password"].label = "Password"
        self.fields["password"].widget.attrs.update(
            {
                "autocomplete": "current-password",
                "placeholder": "Your password",
                "class": "form-input",
            }
        )
