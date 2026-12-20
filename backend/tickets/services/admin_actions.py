"""NOUVEAU : actions réservées à l'administrateur (suppression de tickets et d'utilisateurs).

Chaque suppression est inscrite dans le journal des suppressions (DeletionLog).
"""
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from backend.tickets.models import DeletionLog, Intervention, Ticket

User = get_user_model()
S = Ticket.Status


def _check_admin(by):
    if by is None or not by.is_admin:
        raise PermissionDenied("Seul l'administrateur peut supprimer.")


def _journal(kind, label, details, by):
    DeletionLog.objects.create(kind=kind, label=label[:200], details=details, deleted_by=by,
                               deleted_by_name=by.get_full_name() or by.username)


@transaction.atomic
def delete_ticket(ticket, by, reason=""):
    """Supprime un ticket et son historique, en gardant une trace dans le journal."""
    _check_admin(by)
    details = (f"{ticket.title} · client : {ticket.client} · agent : {ticket.agent or '—'} · "
               f"statut : {ticket.get_status_display()} · {ticket.interventions.count()} intervention(s)")
    if reason:
        details += f"\nMotif : {reason}"
    _journal(DeletionLog.Kind.TICKET, ticket.reference, details, by)
    ticket.delete()  # l'historique (interventions) est supprimé avec le ticket


def deletion_impact(user):
    """Ce que la suppression d'un utilisateur va entraîner (affiché avant de confirmer)."""
    return {
        "tickets_created": user.tickets_created.count(),
        "open_assigned": user.tickets_assigned.filter(status__in=Ticket.OPEN_STATUSES).count(),
        "closed_assigned": user.tickets_assigned.exclude(status__in=Ticket.OPEN_STATUSES).count(),
    }


@transaction.atomic
def delete_user(user, by, reason=""):
    """Supprime un compte (client, agent, superviseur ou administrateur).

    - Ses tickets ouverts en tant qu'agent repassent « Nouveau » (à attribuer).
    - Les tickets qu'il a créés sont supprimés avec leur historique.
    - Dans les autres historiques, ses actions restent, sans auteur (« Système »).
    """
    _check_admin(by)
    if user.pk == by.pk:
        raise ValidationError("Vous ne pouvez pas supprimer votre propre compte.")
    if user.is_admin and User.objects.filter(role=User.Role.ADMIN, is_active=True).exclude(pk=user.pk).count() == 0 \
            and not User.objects.filter(is_superuser=True, is_active=True).exclude(pk=user.pk).exists():
        raise ValidationError("Impossible de supprimer le dernier administrateur.")

    impact = deletion_impact(user)
    # 1. Les tickets ouverts de l'agent retournent dans la file « À attribuer »
    for ticket in user.tickets_assigned.filter(status__in=Ticket.OPEN_STATUSES):
        ticket.agent = None
        ticket.status = S.NEW
        ticket.save()
        Intervention.objects.create(ticket=ticket, author=by, action=Intervention.Action.ASSIGNED,
                                    old_value=str(user)[:100], new_value="—",
                                    comment="Agent supprimé : ticket à réattribuer.")
    # 2. Les tickets créés par ce compte sont supprimés (avec trace dans le journal)
    for ticket in user.tickets_created.all():
        delete_ticket(ticket, by, reason=f"Suppression du compte {user.username}")

    details = (f"{user.get_full_name() or '—'} · rôle : {user.get_role_display()} · {user.email or '—'} · "
               f"{impact['tickets_created']} ticket(s) créé(s) supprimé(s) · "
               f"{impact['open_assigned']} ticket(s) remis à attribuer")
    if reason:
        details += f"\nMotif : {reason}"
    _journal(DeletionLog.Kind.USER, user.username, details, by)
    user.delete()  # les tickets déjà traités par cet agent gardent « agent : — »