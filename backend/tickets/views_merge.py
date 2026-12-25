"""Fusion d'un ticket dans un autre (agent en charge des deux tickets, ou superviseur)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from .forms import MergeForm
from .services import merge as merge_service
from .views import get_ticket_for


@login_required
@require_POST
def ticket_merge(request, pk):
    ticket = get_ticket_for(request.user, pk)
    form = MergeForm(request.POST,
                     queryset=merge_service.merge_candidates(ticket, request.user))
    if not form.is_valid():
        messages.error(request, "Choisissez un ticket ouvert dont vous êtes en charge.")
        return redirect("tickets:detail", pk=pk)
    main = form.cleaned_data["main"]
    try:
        merge_service.merge(ticket, main, request.user)
    except (PermissionDenied, ValidationError) as exc:
        messages.error(request, " ".join(getattr(exc, "messages", [str(exc)])))
        return redirect("tickets:detail", pk=pk)
    messages.success(request, f"{ticket.reference} a été fusionné dans {main.reference}.")
    return redirect("tickets:detail", pk=main.pk)