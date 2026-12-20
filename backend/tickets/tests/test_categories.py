"""Tests de la gestion des catégories par l'administrateur."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from backend.tickets.forms import TicketCreateForm
from backend.tickets.models import Category
from backend.tickets.services import workflow

User = get_user_model()
PWD = "MotDePasse!2026"


class CategoryManagementTests(TestCase):
    def setUp(self):
        # Un utilisateur de chaque rôle pour vérifier les droits d'accès
        self.admin = User.objects.create_user("adm", password=PWD, role=User.Role.ADMIN)
        self.sup = User.objects.create_user("sup", password=PWD, role=User.Role.SUPERVISOR)
        self.agent = User.objects.create_user("agent", password=PWD, role=User.Role.AGENT,
                                              first_name="Kofi", last_name="A")
        self.cli = User.objects.create_user("cli", password=PWD)

    def login(self, user):
        self.client.login(username=user.username, password=PWD)

    def test_only_admin_can_access(self):
        """Seul l'administrateur peut ouvrir la page des catégories."""
        for user in (self.sup, self.agent, self.cli):
            self.login(user)
            self.assertEqual(self.client.get(reverse("tickets:categories")).status_code, 403)
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("tickets:categories")).status_code, 200)

    def test_admin_creates_category_with_agents(self):
        """L'administrateur crée une catégorie et choisit ses agents compétents."""
        self.login(self.admin)
        r = self.client.post(reverse("tickets:category_create"), {
            "name": "  Site web   et hébergement ", "description": "Site inaccessible",
            "agents": [self.agent.pk], "is_active": "on"})
        self.assertRedirects(r, reverse("tickets:categories"))
        cat = Category.objects.get()
        self.assertEqual(cat.name, "Site web et hébergement")  # espaces en trop retirés
        self.assertEqual(list(cat.agents.all()), [self.agent])

    def test_duplicate_name_is_refused(self):
        """Deux catégories ne peuvent pas avoir le même nom (majuscules comprises)."""
        Category.objects.create(name="Facturation")
        self.login(self.admin)
        r = self.client.post(reverse("tickets:category_create"),
                             {"name": "facturation", "is_active": "on"})
        self.assertContains(r, "Une catégorie porte déjà ce nom.")
        self.assertEqual(Category.objects.count(), 1)

    def test_admin_edits_category(self):
        """L'administrateur peut renommer une catégorie."""
        cat = Category.objects.create(name="Logiciels")
        self.login(self.admin)
        self.client.post(reverse("tickets:category_edit", args=[cat.pk]),
                         {"name": "Assistance technique", "is_active": "on"})
        cat.refresh_from_db()
        self.assertEqual(cat.name, "Assistance technique")

    def test_inactive_category_hidden_from_clients(self):
        """Une catégorie désactivée n'apparaît plus dans le formulaire du client."""
        active = Category.objects.create(name="Active")
        hidden = Category.objects.create(name="Ancienne", is_active=False)
        choices = list(TicketCreateForm().fields["category"].queryset)
        self.assertIn(active, choices)
        self.assertNotIn(hidden, choices)

    def test_toggle_category(self):
        """Le bouton Désactiver / Réactiver inverse l'état de la catégorie."""
        cat = Category.objects.create(name="Réclamation")
        self.login(self.admin)
        self.client.post(reverse("tickets:category_toggle", args=[cat.pk]))
        cat.refresh_from_db()
        self.assertFalse(cat.is_active)

    def test_delete_unused_category(self):
        """Une catégorie sans ticket peut être supprimée."""
        cat = Category.objects.create(name="Test")
        self.login(self.admin)
        self.client.post(reverse("tickets:category_delete", args=[cat.pk]))
        self.assertFalse(Category.objects.exists())

    def test_category_with_tickets_cannot_be_deleted(self):
        """Une catégorie qui a des tickets ne peut pas être supprimée (historique protégé)."""
        cat = Category.objects.create(name="Facturation")
        workflow.create_ticket(client=self.cli, title="Facture", description="Facture en double",
                               category=cat, impact="LOW", urgency="LOW")
        self.login(self.admin)
        r = self.client.post(reverse("tickets:category_delete", args=[cat.pk]), follow=True)
        self.assertContains(r, "ne peut pas être supprimée")
        self.assertTrue(Category.objects.filter(pk=cat.pk).exists())

    def test_get_is_not_allowed_for_actions(self):
        """Supprimer ou désactiver n'est possible qu'avec un formulaire (POST), pas par un simple lien."""
        cat = Category.objects.create(name="Test")
        self.login(self.admin)
        self.assertEqual(
            self.client.get(reverse("tickets:category_delete", args=[cat.pk])).status_code, 405)