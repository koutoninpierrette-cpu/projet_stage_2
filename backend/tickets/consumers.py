"""Connexions WebSocket : une par page ouverte, pour recevoir les notifications en direct."""
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .services.notifications import group_name


class NotificationConsumer(AsyncJsonWebsocketConsumer):
    group = None

    async def connect(self):
        user = self.scope["user"]
        if not user.is_authenticated:
            await self.close()
            return
        # Chaque utilisateur a son propre groupe : il ne reçoit que ses notifications.
        self.group = group_name(user.pk)
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        if self.group:
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None, **kwargs):
        """Le navigateur ne fait qu'écouter : tout message reçu est ignoré."""

    async def notification_message(self, event):
        await self.send_json(event["data"])