import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Priority(models.TextChoices):
    CRITICAL = "CRITICAL", "Critique"
    HIGH = "HIGH", "Haute"
    MEDIUM = "MEDIUM", "Moyenne"
    LOW = "LOW", "Basse"




# Délais par défaut (heures) si aucune politique SLA n'est configurée en base.
DEFAULT_SLA_HOURS = {
    Priority.CRITICAL: (1, 4),
    Priority.HIGH: (4, 24),
    Priority.MEDIUM: (8, 72),
    Priority.LOW: (24, 120),
}





class Category(models.Model):
    name = models.CharField("libellé", max_length=100, unique=True)
    description = models.TextField(blank=True)
    agents = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="categories",
        limit_choices_to={"role": "AGENT"},
        help_text="Agents compétents pour cette catégorie (attribution automatique).",
    )

        # NOUVEAU : une catégorie désactivée n'est plus proposée aux clients,
    # mais ses anciens tickets la gardent (on ne perd aucun historique).
    is_active = models.BooleanField("active", default=True)

    class Meta:
        verbose_name = "catégorie"
        ordering = ["name"]

    def __str__(self):
        return self.name


class SLAPolicy(models.Model):
    """Délais contractuels associés à une priorité."""
    priority = models.CharField(max_length=10, choices=Priority.choices, unique=True)
    response_hours = models.PositiveIntegerField("délai de 1re réponse (h)")
    resolution_hours = models.PositiveIntegerField("délai de résolution (h)")

    class Meta:
        verbose_name = "politique SLA"
        verbose_name_plural = "politiques SLA"

    def __str__(self):
        return f"{self.get_priority_display()} : {self.response_hours} h / {self.resolution_hours} h"

    @classmethod
    def hours_for(cls, priority):
        policy = cls.objects.filter(priority=priority).first()
        if policy:
            return policy.response_hours, policy.resolution_hours
        return DEFAULT_SLA_HOURS[priority]


class Ticket(models.Model):
    class Status(models.TextChoices):
        NEW = "NEW", "Nouveau"
        ASSIGNED = "ASSIGNED", "Assigné"
        IN_PROGRESS = "IN_PROGRESS", "En cours"
        WAITING = "WAITING", "En attente client"
        RESOLVED = "RESOLVED", "Résolu"
        CLOSED = "CLOSED", "Fermé"

    OPEN_STATUSES = [Status.NEW, Status.ASSIGNED, Status.IN_PROGRESS, Status.WAITING]

    reference = models.CharField("référence", max_length=20, unique=True, editable=False)
    title = models.CharField("titre", max_length=200)
    description = models.TextField()
    category = models.ForeignKey(Category, on_delete=models.PROTECT, verbose_name="catégorie")
    priority = models.CharField("priorité", max_length=10, choices=Priority.choices,
                                default=Priority.MEDIUM)
    status = models.CharField("statut", max_length=15, choices=Status.choices, default=Status.NEW)

    client = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="tickets_created"
    )
    agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tickets_assigned",
    )

    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    first_response_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    # --- SLA ---
    response_due = models.DateTimeField("échéance de réponse")
    resolution_due = models.DateTimeField("échéance de résolution")
    paused_at = models.DateTimeField(null=True, blank=True)
    total_paused = models.DurationField(default=timedelta)
    sla_at_risk_notified = models.BooleanField(default=False)
    sla_breach_notified = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["priority"]),
            models.Index(fields=["resolution_due"]),
        ]

    def __str__(self):
        return f"{self.reference} – {self.title}"

    # ------------------------------------------------------------------
    def save(self, *args, **kwargs):
        if not self.response_due or not self.resolution_due:
            self.apply_sla()
        is_new = not self.reference
        if is_new:
            # Valeur provisoire unique : la référence définitive dépend de l'id.
            self.reference = f"TMP-{uuid.uuid4().hex[:16]}"
        super().save(*args, **kwargs)
        if is_new:
            self.reference = f"TCK-{self.created_at:%Y}-{self.pk:05d}"
            super().save(update_fields=["reference"])

    def apply_sla(self):
        """Calcule les échéances depuis la création (+ temps passé en pause)."""
        response_h, resolution_h = SLAPolicy.hours_for(self.priority)
        start = self.created_at + self.total_paused
        self.response_due = start + timedelta(hours=response_h)
        self.resolution_due = start + timedelta(hours=resolution_h)

    # --- Indicateurs SLA ------------------------------------------------
    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES

    @property
    def is_paused(self):
        return self.paused_at is not None

    def _effective_now(self):
        if self.resolved_at:
            return self.resolved_at
        return self.paused_at or timezone.now()

    @property
    def sla_consumed(self):
        """Part du délai de résolution déjà consommée (0.0 à 1.0+)."""
        total = (self.resolution_due - self.created_at - self.total_paused).total_seconds()
        if total <= 0:
            return 1.0
        elapsed = (self._effective_now() - self.created_at - self.total_paused).total_seconds()
        return max(0.0, elapsed / total)

    @property
    def sla_state(self):
        """'met', 'breached', 'at_risk' ou 'ok'."""
        threshold = getattr(settings, "SLA_AT_RISK_THRESHOLD", 0.75)
        if self.resolved_at:
            return "met" if self.resolved_at <= self.resolution_due else "breached"
        consumed = self.sla_consumed
        if consumed >= 1:
            return "breached"
        if consumed >= threshold:
            return "at_risk"
        return "ok"

    @property
    def response_sla_met(self):
        if self.first_response_at is None:
            return None
        return self.first_response_at <= self.response_due

    @property
    def time_remaining(self):
        return self.resolution_due - self._effective_now()


class Intervention(models.Model):
    """Historique des interventions : journal immuable de chaque action."""

    class Action(models.TextChoices):
        CREATED = "CREATED", "Création"
        ASSIGNED = "ASSIGNED", "Attribution"
        STATUS = "STATUS", "Changement de statut"
        PRIORITY = "PRIORITY", "Changement de priorité"
        COMMENT = "COMMENT", "Commentaire"
        MERGED = "MERGED", "Fusion"
        SLA_AT_RISK = "SLA_AT_RISK", "SLA à risque"
        SLA_BREACH = "SLA_BREACH", "SLA dépassé"

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="interventions")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    action = models.CharField(max_length=15, choices=Action.choices)
    old_value = models.CharField(max_length=100, blank=True)
    new_value = models.CharField(max_length=100, blank=True)
    comment = models.TextField(blank=True)
    is_internal = models.BooleanField(
        "note interne", default=False, help_text="Visible uniquement par les agents."
    )
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "intervention"

    def __str__(self):
        return f"{self.ticket.reference} – {self.get_action_display()}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("L'historique ne peut pas être modifié.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("L'historique ne peut pas être supprimé.")


class Notification(models.Model):
    """Message destiné à un utilisateur, par exemple « le client a répondu »."""
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                  related_name="notifications", verbose_name="destinataire")
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="notifications")
    text = models.CharField("texte", max_length=200)
    is_read = models.BooleanField("lue", default=False)
    created_at = models.DateTimeField("date", default=timezone.now, editable=False)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient", "is_read"])]

    def __str__(self):
        return self.text

    
class DeletionLog(models.Model):
    """NOUVEAU : journal des suppressions faites par l'administrateur.

    Supprimer un ticket efface aussi son historique : ce journal garde une trace
    (quoi, qui, quand) qui ne peut être ni modifiée ni supprimée.
    """

    class Kind(models.TextChoices):
        TICKET = "TICKET", "Ticket"
        USER = "USER", "Utilisateur"

    kind = models.CharField("type", max_length=10, choices=Kind.choices)
    label = models.CharField("élément supprimé", max_length=200)
    details = models.TextField("détails", blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, blank=True, verbose_name="supprimé par")
    deleted_by_name = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField("date", default=timezone.now, editable=False)

        # Doublon : ticket principal dans lequel celui-ci a été fusionné.
    merged_into = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, editable=False,
        related_name="merged_tickets", verbose_name="fusionné dans"
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "suppression"
        verbose_name_plural = "journal des suppressions"

    def __str__(self):
        return f"{self.get_kind_display()} {self.label}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Le journal des suppressions ne peut pas être modifié.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Le journal des suppressions ne peut pas être supprimé.")