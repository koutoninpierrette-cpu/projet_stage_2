"""Notifications : enregistrées en base, puis envoyées en direct par WebSocket."""
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.urls import reverse

from backend.tickets.models import Notification

logger = logging.getLogger(__name__)


def group_name(user_id):
    return f"user_{user_id}"


def notify(recipient, ticket, text):
    """Crée une notification et la pousse vers les pages ouvertes du destinataire."""
    notification = Notification.objects.create(recipient=recipient, ticket=ticket, text=text)
    # Envoi seulement quand tout est bien enregistré en base.
    transaction.on_commit(lambda: _push(notification))
    return notification


def _push(notification):
    data = {
        "text": notification.text,
        "title": notification.ticket.title,
        "url": reverse("tickets:detail", args=[notification.ticket_id]),
        "unread": Notification.objects.filter(
            recipient_id=notification.recipient_id, is_read=False).count(),
    }
    try:
        async_to_sync(get_channel_layer().group_send)(
            group_name(notification.recipient_id),
            {"type": "notification.message", "data": data},
        )
    except Exception:  # Redis arrêté... la notification reste visible au prochain chargement
        logger.exception("Notification non envoyée en direct.")