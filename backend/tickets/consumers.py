"""Connexions WebSocket : une par page ouverte, pour tout ce qui arrive en direct."""
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .services.live import SUPERVISORS, group_name


class NotificationConsumer(AsyncJsonWebsocketConsumer):
    joined = ()

    async def connect(self):
        user = self.scope["user"]
        if not user.is_authenticated:
            await self.close()
            return
        # Chaque utilisateur a son propre groupe : il ne reçoit que ce qui le concerne.
        self.joined = [group_name(user.pk)]
        if user.is_supervisor:
            self.joined.append(SUPERVISORS)
        for group in self.joined:
            await self.channel_layer.group_add(group, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        for group in self.joined:
            await self.channel_layer.group_discard(group, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None, **kwargs):
        """Le navigateur ne fait qu'écouter : tout message reçu est ignoré."""

    async def notification_message(self, event):
        await self.send_json({"event": "notification", **event["data"]})

    async def ticket_changed(self, event):
        await self.send_json({"event": "refresh", "ticket": event["ticket"]})