"""NOUVEAU : gestion des catégories par l'administrateur, directement dans l'application."""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import CategoryForm
from .models import Category, Ticket


def admin_required(view):
    """Réserve une page aux administrateurs (les autres reçoivent une erreur 403)."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_admin:
            raise PermissionDenied("Réservé à l'administrateur.")
        return view(request, *args, **kwargs)
    return wrapper


@admin_required
def category_list(request):
    categories = (Category.objects.prefetch_related("agents")
                  .annotate(total=Count("ticket", distinct=True),
                            open_count=Count("ticket", distinct=True,
                                             filter=Q(ticket__status__in=Ticket.OPEN_STATUSES))))
    return render(request, "tickets/category_list.html", {"categories": categories})


@admin_required
def category_create(request):
    form = CategoryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        category = form.save()
        messages.success(request, f"Catégorie « {category} » créée.")
        return redirect("tickets:categories")
    return render(request, "tickets/category_form.html", {"form": form, "category": None})


@admin_required
def category_edit(request, pk):
    category = get_object_or_404(Category, pk=pk)
    form = CategoryForm(request.POST or None, instance=category)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Catégorie « {category} » modifiée.")
        return redirect("tickets:categories")
    return render(request, "tickets/category_form.html", {"form": form, "category": category})


@admin_required
@require_POST
def category_toggle(request, pk):
    category = get_object_or_404(Category, pk=pk)
    category.is_active = not category.is_active
    category.save(update_fields=["is_active"])
    etat = "réactivée" if category.is_active else "désactivée"
    messages.success(request, f"Catégorie « {category} » {etat}.")
    return redirect("tickets:categories")


@admin_required
@require_POST
def category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk)
    if category.ticket_set.exists():
        # Supprimer ferait perdre l'historique : on propose de la désactiver à la place.
        messages.error(request, f"« {category} » a déjà des tickets : elle ne peut pas être "
                                "supprimée. Désactivez-la pour ne plus la proposer.")
    else:
        name = str(category)
        category.delete()
        messages.success(request, f"Catégorie « {name} » supprimée.")
    return redirect("tickets:categories")