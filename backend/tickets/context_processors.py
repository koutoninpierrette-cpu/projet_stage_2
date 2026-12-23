from .models import Notification


def notifications(request):
    """Nombre de notifications non lues, affiché dans la barre du haut (agents)."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated or not user.is_agent:
        return {}
    return {"unread_notifications":
            Notification.objects.filter(recipient=user, is_read=False).count()}