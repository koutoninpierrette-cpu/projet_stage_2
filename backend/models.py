from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Utilisateur de l'application, avec un rôle métier."""

    class Role(models.TextChoices):
        CLIENT = "CLIENT", "Client"
        AGENT = "AGENT", "Agent de support"
        SUPERVISOR = "SUPERVISOR", "Superviseur"
        ADMIN = "ADMIN", "Administrateur" 

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CLIENT)
    phone = models.CharField("téléphone", max_length=30, blank=True)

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