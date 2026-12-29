from django import forms


class PrivateVideoInput(forms.ClearableFileInput):
    """File input for private uploads that have no public URL to preview."""

    template_name = "learning/widgets/private_file_input.html"

    def is_initial(self, value):
        return bool(value and getattr(value, "name", False))
