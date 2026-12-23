"""Adresses WebSocket (équivalent de urls.py pour le temps réel)."""
from django.urls import path

from .consumers import NotificationConsumer

websocket_urlpatterns = [
    path("ws/notifications/", NotificationConsumer.as_asgi()),
]