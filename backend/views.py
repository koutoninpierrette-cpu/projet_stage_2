from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

from . import verification
from .forms import SignUpForm, VerificationCodeForm
from .models import User


class LoginView(auth_views.LoginView):
    redirect_authenticated_user = True  # déjà connecté -> tableau de bord

    def form_valid(self, form):
        """NOUVEAU : un client dont l'e-mail n'est pas confirmé ne peut pas se connecter.

        On lui envoie un code (si le dernier date de plus d'une minute) et on le
        redirige vers la page de vérification.
        """
        user = form.get_user()
        if not user.email_verified:
            if verification.can_resend(user):
                _send_code(self.request, user)
            self.request.session[verification.SESSION_KEY] = user.pk
            messages.info(self.request,
                          "Confirmez votre adresse e-mail avec le code reçu pour vous connecter.")
            return redirect("verify_email")
        return super().form_valid(form)


def _send_code(request, user):
    """Envoie un code et affiche un message selon le résultat."""
    if verification.send_verification_code(user):
        messages.success(request, f"Un code de confirmation a été envoyé à "
                                  f"{verification.mask_email(user.email)}.")
    else:
        messages.error(request, "L'e-mail n'a pas pu être envoyé. Réessayez dans quelques instants.")

class LogoutView(auth_views.LogoutView):
    """Déconnexion (POST uniquement) avec message de confirmation."""

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.info(request, "Vous êtes déconnecté.")
        return response


class PasswordResetView(auth_views.PasswordResetView):
    """Étape 1 : saisie de l'e-mail, envoi d'un lien de réinitialisation.

    Le message affiché est identique que l'adresse existe ou non, pour ne pas
    révéler quels e-mails sont inscrits.
    """
    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/password_reset_email.txt"
    subject_template_name = "accounts/password_reset_subject.txt"


class PasswordChangeView(auth_views.PasswordChangeView):
    """Changement de mot de passe : la session reste ouverte après la modification."""
    template_name = "accounts/password_change_form.html"
    success_url = reverse_lazy("tickets:dashboard")

    def form_valid(self, form):
        messages.success(self.request, "Votre mot de passe a été modifié.")
        return super().form_valid(form)


def signup(request):
    if request.user.is_authenticated:
        return redirect("tickets:dashboard")
    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
                        # MODIFIÉ : pas de connexion immédiate, l'e-mail doit d'abord être confirmé.
            request.session[verification.SESSION_KEY] = user.pk
            _send_code(request, user)
            return redirect("verify_email")
    else:
        form = SignUpForm()
    return render(request, "registration/signup.html", {"form": form})

def verify_email(request):
    """NOUVEAU : saisie du code de confirmation (ou demande d'un nouveau code)."""
    user_id = request.session.get(verification.SESSION_KEY)
    user = User.objects.filter(pk=user_id).first() if user_id else None
    if user is None:
        return redirect("login")
    if user.email_verified:  # déjà confirmé (double clic, retour arrière...)
        request.session.pop(verification.SESSION_KEY, None)
        return redirect("login")

    form = VerificationCodeForm()
    if request.method == "POST":
        if "resend" in request.POST:
            if verification.can_resend(user):
                _send_code(request, user)
            else:
                messages.error(request, "Patientez une minute avant de demander un nouveau code.")
            return redirect("verify_email")
        form = VerificationCodeForm(request.POST)
        if form.is_valid():
            ok, error = verification.check_code(user, form.cleaned_data["code"])
            if ok:
                request.session.pop(verification.SESSION_KEY, None)
                login(request, user)
                messages.success(request, "Adresse e-mail confirmée. Bienvenue !")
                return redirect("tickets:dashboard")
            form.add_error("code", error)
    return render(request, "registration/verify_email.html",
                  {"form": form, "masked_email": verification.mask_email(user.email)})