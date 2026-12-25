"""Mise à jour en direct des pages ouvertes (WebSocket).

Quand un ticket change, on prévient les pages concernées ; chacune recharge alors ses
propres données, avec les droits de son utilisateur. Aucun contenu de ticket ne circule ici.
"""
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction

logger = logging.getLogger(__name__)

SUPERVISORS = "supervisors"  # groupe commun aux superviseurs et aux administrateurs


def group_name(user_id):
    return f"user_{user_id}"


def send(group, message):
    """Envoie un message à un groupe, sans jamais bloquer le site si Redis est arrêté."""
    try:
        async_to_sync(get_channel_layer().group_send)(group, message)
    except Exception:
        logger.exception("Message en direct non envoyé.")


def refresh(ticket_id, *user_ids):
    """Demande aux pages ouvertes de ces utilisateurs et des superviseurs de s'actualiser."""
    groups = {SUPERVISORS} | {group_name(pk) for pk in user_ids if pk}

    def push():
        for group in groups:
            send(group, {"type": "ticket.changed", "ticket": ticket_id})
    transaction.on_commit(push)  # seulement quand tout est bien enregistré en base