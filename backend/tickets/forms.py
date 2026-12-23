from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Count, Q

from .models import Category, Priority, Ticket

User = get_user_model()


class TicketCreateForm(forms.Form):
    title = forms.CharField(label="Objet de la demande", max_length=200)
        # MODIFIÉ : seules les catégories actives sont proposées au client
    category = forms.ModelChoiceField(label="Catégorie",
                                      queryset=Category.objects.filter(is_active=True))
    description = forms.CharField(
        label="Description", widget=forms.Textarea(attrs={"rows": 6}),
        help_text="Décrivez le problème, les messages d'erreur et ce que vous avez déjà essayé.",
    )
    priority = forms.ChoiceField(
        label="Priorité", choices=Priority.choices, initial=Priority.MEDIUM,
        help_text="Critique : travail impossible pour tous · Haute : travail très perturbé · "
                  "Moyenne : gênant · Basse : peut attendre",
    )


class CommentForm(forms.Form):
    text = forms.CharField(label="Message", widget=forms.Textarea(attrs={"rows": 3}))
    internal = forms.BooleanField(label="Note interne (invisible pour le client)", required=False)


class StatusForm(forms.Form):
    status = forms.ChoiceField(label="Nouveau statut")
    comment = forms.CharField(label="Commentaire", required=False,
                              widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, choices=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = [(c, Ticket.Status(c).label) for c in choices]


class AssignForm(forms.Form):
    agent = forms.ModelChoiceField(
        label="Agent", queryset=User.objects.filter(role=User.Role.AGENT, is_active=True)
    )

    def __init__(self, *args, ticket=None, **kwargs):
        """MODIFIÉ : aide le superviseur à choisir.

        Chaque agent est affiché avec son nombre de tickets en cours et sa compétence
        pour la catégorie ; l'agent suggéré (compétent et le moins chargé) est présélectionné.
        """
        super().__init__(*args, **kwargs)
        if ticket is None:
            return
        from .services.workflow import pick_agent  # import local : évite un import circulaire

        agents = (User.objects.filter(role=User.Role.AGENT, is_active=True)
                  .annotate(open_count=Count("tickets_assigned", filter=Q(
                      tickets_assigned__status__in=Ticket.OPEN_STATUSES)))
                  .order_by("first_name", "last_name"))
        competent = set(ticket.category.agents.values_list("pk", flat=True))
        field = self.fields["agent"]
        field.queryset = agents

        def label(u):  # ex. « Yao Dossou – 2 en cours ✓ » (✓ = compétent pour la catégorie)
            text = f"{u.get_full_name() or u.username} – {u.open_count} en cours"
            return text + (" ✓" if u.pk in competent else "")
        field.label_from_instance = label

        suggested = pick_agent(ticket)
        if ticket.agent_id:
            field.initial = ticket.agent_id
        elif suggested:
            field.initial = suggested.pk
            field.help_text = (f"Agent suggéré : {suggested.get_full_name() or suggested.username} "
                               "(compétent pour la catégorie et le moins chargé). "
                               "✓ = compétent pour cette catégorie.")


class PriorityForm(forms.Form):
    priority = forms.ChoiceField(label="Priorité", choices=Priority.choices)
    comment = forms.CharField(label="Justification", required=False)

class MergeForm(forms.Form):
    """Choix du ticket principal dans lequel fusionner le ticket affiché."""
    main = forms.ModelChoiceField(label="Ticket à conserver", queryset=Ticket.objects.none(),
                                  empty_label="Choisir un ticket…")

    def __init__(self, *args, queryset, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["main"].queryset = queryset
        self.fields["main"].label_from_instance = (
            lambda t: f"{t.reference} – {t.title[:60]} ({t.client})")

class TicketFilterForm(forms.Form):
    q = forms.CharField(label="Recherche", required=False, widget=forms.TextInput(
        attrs={"placeholder": "Référence, objet, description…", "type": "search"}))
    status = forms.ChoiceField(
        label="Statut", required=False, choices=[("", "Tous")] + list(Ticket.Status.choices)
    )
    priority = forms.ChoiceField(
        label="Priorité", required=False, choices=[("", "Toutes")] + list(Priority.choices)
    )
    sla = forms.ChoiceField(
        label="SLA", required=False,
        choices=[("", "Tous"), ("at_risk", "À risque"), ("breached", "Dépassé")],
    )


class CategoryForm(forms.ModelForm):
    """NOUVEAU : création et modification d'une catégorie par l'administrateur."""

    class Meta:
        model = Category
        fields = ["name", "description", "agents", "is_active"]
        labels = {"name": "Nom de la catégorie", "description": "Description",
                  "agents": "Agents compétents", "is_active": "Catégorie active"}
        help_texts = {
            "description": "Exemples de demandes, pour aider le client à choisir.",
            "agents": "Les tickets de cette catégorie seront attribués automatiquement à l'un "
                      "de ces agents (le moins chargé). Aucun agent coché : n'importe quel agent "
                      "actif peut la recevoir.",
            "is_active": "Décochée : la catégorie n'est plus proposée aux clients, "
                         "mais ses anciens tickets la conservent.",
        }
        widgets = {"description": forms.Textarea(attrs={"rows": 3}),
                   "agents": forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["agents"].queryset = User.objects.filter(
            role=User.Role.AGENT, is_active=True).order_by("first_name", "last_name")
        self.fields["agents"].label_from_instance = lambda u: u.get_full_name() or u.username

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())  # espaces en trop retirés
        doublon = Category.objects.filter(name__iexact=name).exclude(pk=self.instance.pk)
        if doublon.exists():
            raise forms.ValidationError("Une catégorie porte déjà ce nom.")
        return name