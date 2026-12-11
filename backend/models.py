from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

class User(AbstractUser):
    """Utilisateur de l'application, avec un rôle métier."""

    class Role(models.TextChoices):
        CLIENT = "CLIENT", "Client"
        AGENT = "AGENT", "Agent de support"
        SUPERVISOR = "SUPERVISOR", "Superviseur"
        ADMIN = "ADMIN", "Administrateur" 

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CLIENT)
    phone = models.CharField("téléphone", max_length=30, blank=True)
        # NOUVEAU : un client inscrit en ligne doit confirmer son e-mail avec un code
    # avant de pouvoir se connecter. Les comptes créés par un administrateur
    # (agents, superviseurs, createsuperuser) sont considérés comme vérifiés.
    email_verified = models.BooleanField("e-mail vérifié", default=True)
    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"

    def __str__(self):
        return self.get_full_name() or self.username

    def save(self, *args, **kwargs):
        # MODIFIÉ : un compte créé par `createsuperuser` devient Administrateur.
        if self.is_superuser and self.role == self.Role.CLIENT:
            self.role = self.Role.ADMIN
        # NOUVEAU : l'Administrateur a toujours accès à l'interface /admin.
        if self.role == self.Role.ADMIN:
            self.is_staff = True
            self.is_superuser = True
        super().save(*args, **kwargs)

    @property
    def is_client(self):
        return self.role == self.Role.CLIENT and not self.is_superuser

    @property
    def is_agent(self):
        return self.role == self.Role.AGENT

    @property
    def is_supervisor(self):
        """MODIFIÉ : superviseur ou administrateur (qui hérite de ses droits)."""
        return self.role in (self.Role.SUPERVISOR, self.Role.ADMIN) or self.is_superuser

    @property
    def is_admin(self):
        """NOUVEAU : administrateur (gestion des utilisateurs, catégories et SLA)."""
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_staff_member(self):
        """Agent, superviseur ou administrateur : personne qui traite les tickets."""
        return self.is_agent or self.is_supervisor


class EmailVerificationCode(models.Model):
    """Code de confirmation à 6 chiffres envoyé par e-mail (un seul actif par utilisateur).

    Le code n'est jamais stocké en clair : seule son empreinte (hachage) est enregistrée,
    comme pour un mot de passe.
    """

    VALIDITY = timedelta(minutes=15)       # durée de validité du code
    MAX_ATTEMPTS = 5                       # essais autorisés avant de devoir redemander un code
    RESEND_DELAY = timedelta(seconds=60)   # délai minimum entre deux envois

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="verification_code")
    code_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(default=timezone.now)
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "code de confirmation"
        verbose_name_plural = "codes de confirmation"

    def is_expired(self, now=None):
        return (now or timezone.now()) > self.created_at + self.VALIDITY

    def can_resend(self, now=None):
        return (now or timezone.now()) >= self.created_at + self.RESEND_DELAY