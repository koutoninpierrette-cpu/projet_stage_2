"""NOUVEAU : pages réservées à l'administrateur (utilisateurs, suppressions)."""
from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import DeletionLog, Ticket
from .services import admin_actions

User = get_user_model()


def admin_required(view):
    """Réserve une page à l'administrateur (les autres reçoivent une erreur 403)."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_admin:
            raise PermissionDenied("Réservé à l'administrateur.")
        return view(request, *args, **kwargs)
    return wrapper


@admin_required
def user_list(request):
    role = request.GET.get("role", "")
    users = User.objects.annotate(
        created=Count("tickets_created", distinct=True),
        open_assigned=Count("tickets_assigned", distinct=True,
                            filter=Q(tickets_assigned__status__in=Ticket.OPEN_STATUSES)),
    ).order_by("role", "last_name", "username")
    if role:
        users = users.filter(role=role)
    return render(request, "tickets/user_list.html", {
        "users": users, "roles": User.Role.choices, "role": role,
        "journal": DeletionLog.objects.select_related("deleted_by")[:20],
    })


@admin_required
@require_POST
def user_toggle(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.pk == request.user.pk:
        messages.error(request, "Vous ne pouvez pas désactiver votre propre compte.")
    else:
        user.is_active = not user.is_active
        user.save(update_fields=["is_active"])
        messages.success(request, f"Compte « {user.username} » "
                                  f"{'réactivé' if user.is_active else 'désactivé'}.")
    return redirect("tickets:users")


@admin_required
def user_delete(request, pk):
    """GET : page de confirmation avec les conséquences. POST : suppression."""
    user = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        try:
            admin_actions.delete_user(user, request.user, request.POST.get("reason", ""))
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
            return redirect("tickets:users")
        messages.success(request, f"Compte « {user.username} » supprimé.")
        return redirect("tickets:users")
    return render(request, "tickets/confirm_delete.html", {
        "kind": "user", "target": user, "impact": admin_actions.deletion_impact(user),
        "is_self": user.pk == request.user.pk,
    })


@admin_required
def ticket_delete(request, pk):
    ticket = get_object_or_404(Ticket, pk=pk)
    if request.method == "POST":
        reference = ticket.reference
        admin_actions.delete_ticket(ticket, request.user, request.POST.get("reason", ""))
        messages.success(request, f"Ticket {reference} supprimé.")
        return redirect("tickets:list")
    return render(request, "tickets/confirm_delete.html", {
        "kind": "ticket", "target": ticket, "history_count": ticket.interventions.count(),
    })