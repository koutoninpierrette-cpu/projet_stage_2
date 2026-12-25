from django.apps import AppConfig


class TicketsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'backend.tickets'

    def ready(self):
        from . import signals  # noqa: F401  (active la mise à jour en direct)