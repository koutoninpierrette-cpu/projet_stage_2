"""Page des notifications de l'utilisateur connecté."""
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST


@login_required
def notification_list(request):
    notifications = request.user.notifications.select_related("ticket")[:50]
    return render(request, "tickets/notification_list.html", {"notifications": notifications})


@login_required
@require_POST
def notifications_read_all(request):
    request.user.notifications.filter(is_read=False).update(is_read=True)
    return redirect("tickets:notifications")