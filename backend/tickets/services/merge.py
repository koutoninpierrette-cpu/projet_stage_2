"""Fusion de deux tickets qui portent sur le même problème.

Le doublon est fermé et relié au ticket principal ; rien n'est effacé. Le traitement
continue sur le ticket principal. Rouvrir le doublon annule la fusion (voir workflow.py).
"""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Case, IntegerField, Value, When

from backend.tickets.models import Intervention, Ticket

from . import workflow

S = Ticket.Status


def merge_candidates(ticket, user):
    """Tickets ouverts dans lesquels `user` peut fusionner `ticket` (même catégorie d'abord)."""
    tickets = Ticket.objects.filter(status__in=Ticket.OPEN_STATUSES).exclude(pk=ticket.pk)
    if not user.is_supervisor:
        tickets = tickets.filter(agent=user)
    same_category = Case(When(category=ticket.category_id, then=Value(0)), default=Value(1),
                         output_field=IntegerField())
    return tickets.select_related("client", "category").order_by(same_category, "-created_at")


@transaction.atomic
def merge(duplicate, main, by):
    """Ferme `duplicate` et le relie à `main`."""
    if duplicate.pk == main.pk:
        raise ValidationError("Un ticket ne peut pas être fusionné avec lui-même.")
    if not (workflow.can_handle(duplicate, by) and workflow.can_handle(main, by)):
        raise PermissionDenied("Vous devez être en charge des deux tickets pour les fusionner.")
    if not (duplicate.is_open and main.is_open):
        raise ValidationError("Seuls deux tickets ouverts peuvent être fusionnés.")

    same_client = duplicate.client_id == main.client_id
    if same_client:
        text = f"Ticket fusionné avec {main.reference}. Le suivi continue sur ce ticket."
    else:  # le client ne doit rien apprendre du ticket d'un autre client
        text = ("Votre demande a été regroupée avec une autre portant sur le même problème. "
                "Vous serez informé ici de sa résolution.")
    workflow._apply_status(duplicate, S.CLOSED, by, text)
    duplicate.merged_into = main
    if main.agent_id:
        duplicate.agent = main.agent  # un seul agent suit l'ensemble
    duplicate.save()
    # Les tickets déjà fusionnés dans le doublon suivent le ticket principal.
    duplicate.merged_tickets.update(merged_into=main, agent=duplicate.agent)

    workflow.log(main, by, Intervention.Action.MERGED, new=duplicate.reference,
                 comment=f"« {duplicate.title} » a été fusionné dans ce ticket.",
                 internal=not same_client)
    return main