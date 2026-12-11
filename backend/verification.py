"""Confirmation de l'adresse e-mail par un code à 6 chiffres.

Déroulement :
1. à l'inscription (ou à la connexion d'un client non vérifié), un code est généré
   et envoyé par e-mail ;
2. le client saisit le code sur la page de vérification ;
3. si le code est correct, non expiré et que le nombre d'essais n'est pas dépassé,
   le compte est marqué « e-mail vérifié » et le client est connecté.
"""
import logging
import secrets

from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils import timezone

from .models import EmailVerificationCode

logger = logging.getLogger(__name__)

SESSION_KEY = "verify_user_id"


def generate_code():
    """Code aléatoire à 6 chiffres, tiré avec un générateur cryptographique."""
    return f"{secrets.randbelow(1_000_000):06d}"


def send_verification_code(user):
    """Crée (ou remplace) le code de l'utilisateur et l'envoie par e-mail.

    Renvoie True si l'e-mail est parti, False si l'envoi a échoué.
    """
    code = generate_code()
    EmailVerificationCode.objects.update_or_create(
        user=user,
        defaults={"code_hash": make_password(code), "created_at": timezone.now(), "attempts": 0},
    )
    context = {"user": user, "code": code,
               "minutes": int(EmailVerificationCode.VALIDITY.total_seconds() // 60)}
    try:
        send_mail(
            subject="Votre code de confirmation HelpDesk",
            message=render_to_string("accounts/verification_email.txt", context),
            from_email=None,  # DEFAULT_FROM_EMAIL
            recipient_list=[user.email],
        )
    except Exception:  # serveur SMTP injoignable, identifiants erronés...
        logger.exception("Échec de l'envoi du code de confirmation à %s", user.email)
        return False
    return True


def can_resend(user):
    entry = EmailVerificationCode.objects.filter(user=user).first()
    return entry is None or entry.can_resend()


def check_code(user, code):
    """Vérifie le code saisi. Renvoie (True, "") ou (False, message d'erreur)."""
    entry = EmailVerificationCode.objects.filter(user=user).first()
    if entry is None:
        return False, "Aucun code en attente. Demandez un nouveau code."
    if entry.is_expired():
        return False, "Ce code a expiré. Demandez un nouveau code."
    if entry.attempts >= EmailVerificationCode.MAX_ATTEMPTS:
        return False, "Trop d'essais incorrects. Demandez un nouveau code."
    if not check_password(code, entry.code_hash):
        entry.attempts += 1
        entry.save(update_fields=["attempts"])
        remaining = EmailVerificationCode.MAX_ATTEMPTS - entry.attempts
        if remaining <= 0:
            return False, "Trop d'essais incorrects. Demandez un nouveau code."
        return False, f"Code incorrect. Il vous reste {remaining} essai(s)."
    user.email_verified = True
    user.save(update_fields=["email_verified"])
    entry.delete()
    return True, ""


def mask_email(email):
    """essi@exemple.tg -> e***@exemple.tg (affiché sur la page de vérification)."""
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}" if domain else email