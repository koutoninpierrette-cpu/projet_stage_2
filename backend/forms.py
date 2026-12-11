from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User


class SignUpForm(UserCreationForm):
    """Inscription d'un client (les agents sont créés par un superviseur)."""

    first_name = forms.CharField(label="Prénom", max_length=150)
    last_name = forms.CharField(label="Nom", max_length=150)
    email = forms.EmailField(label="E-mail")

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone")

    def clean_email(self):
        # E-mail unique : il sert à réinitialiser le mot de passe.
        email = self.cleaned_data["email"].strip().lower() 
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Un compte utilise déjà cette adresse e-mail.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.CLIENT
        user.role = User.Role.CLIENT
        user.email_verified = False  # NOUVEAU : à confirmer par le code envoyé par e-mail
        if commit:
            user.save()
        return user


class VerificationCodeForm(forms.Form):
    """Saisie du code de confirmation reçu par e-mail."""

    code = forms.RegexField(
        label="Code de confirmation", regex=r"^\d{6}$", max_length=6,
        error_messages={"invalid": "Le code contient exactement 6 chiffres."},
        widget=forms.TextInput(attrs={
            "inputmode": "numeric", "autocomplete": "one-time-code",
            "pattern": "[0-9]{6}", "placeholder": "123456", "autofocus": True,
        }),
    )

    def clean_code(self):
        return self.cleaned_data["code"].strip()