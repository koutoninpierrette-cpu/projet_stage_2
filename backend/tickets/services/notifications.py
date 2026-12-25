"""Notifications : enregistrées en base, puis envoyées en direct par WebSocket."""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.urls import reverse

from backend.tickets.models import Notification

from . import live


def notify(recipient, ticket, text):
    """Crée une notification et la pousse vers les pages ouvertes du destinataire."""
    notification = Notification.objects.create(recipient=recipient, ticket=ticket, text=text)
    # Envoi seulement quand tout est bien enregistré en base.
    transaction.on_commit(lambda: _push(notification))
    return notification


def notify_supervisors(ticket, text, exclude=None):
    """Prévient tous les superviseurs et administrateurs actifs, sauf l'auteur de l'action."""
    User = get_user_model()
    supervisors = User.objects.filter(
        Q(role__in=[User.Role.SUPERVISOR, User.Role.ADMIN]) | Q(is_superuser=True),
        is_active=True)
    if exclude is not None:
        supervisors = supervisors.exclude(pk=exclude.pk)
    for supervisor in supervisors:
        notify(supervisor, ticket, text)


def _push(notification):
    live.send(live.group_name(notification.recipient_id), {
        "type": "notification.message",
        "data": {
            "text": notification.text,
            "title": notification.ticket.title,
            "url": reverse("tickets:detail", args=[notification.ticket_id]),
            "unread": Notification.objects.filter(
                recipient_id=notification.recipient_id, is_read=False).count(),
        },
    })