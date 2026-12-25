"""Chaque création, modification ou suppression d'un ticket actualise les pages ouvertes."""
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Intervention, Ticket
from .services import live


@receiver([post_save, post_delete], sender=Ticket)
def ticket_changed(sender, instance, **kwargs):
    live.refresh(instance.pk, instance.client_id, instance.agent_id)


@receiver(post_save, sender=Intervention)
def history_changed(sender, instance, **kwargs):
    ticket = instance.ticket
    live.refresh(ticket.pk, ticket.client_id, ticket.agent_id)