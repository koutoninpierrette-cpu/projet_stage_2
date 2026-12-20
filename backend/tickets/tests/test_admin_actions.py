"""Tests des suppressions réservées à l'administrateur."""
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse

from backend.tickets.models import Category, DeletionLog, Intervention, Ticket
from backend.tickets.services import admin_actions, workflow

User = get_user_model()
S = Ticket.Status


class AdminDeletionTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("adm", password="x", role=User.Role.ADMIN)
        self.sup = User.objects.create_user("sup", password="x", role=User.Role.SUPERVISOR)
        self.agent = User.objects.create_user("agent", password="x", role=User.Role.AGENT)
        self.cli = User.objects.create_user("cli", password="x")
        self.cat = Category.objects.create(name="Réseau")

    def ticket(self, client=None):
        return workflow.create_ticket(client=client or self.cli, title="Panne", description="d",
                                      category=self.cat, impact="LOW", urgency="LOW",
                                      auto_assign=False)

    # --- Tickets ---------------------------------------------------------
    def test_admin_deletes_ticket_and_history_with_trace(self):
        t = self.ticket()
        ref = t.reference
        admin_actions.delete_ticket(t, self.admin, "doublon")
        self.assertFalse(Ticket.objects.exists())
        self.assertFalse(Intervention.objects.exists())
        log = DeletionLog.objects.get()
        self.assertEqual(log.label, ref)
        self.assertIn("doublon", log.details)

    def test_only_admin_can_delete_ticket(self):
        t = self.ticket()
        for user in (self.sup, self.agent, self.cli):
            with self.assertRaises(PermissionDenied):
                admin_actions.delete_ticket(t, user)
            self.client.force_login(user)
            self.assertEqual(self.client.post(reverse("tickets:ticket_delete", args=[t.pk])).status_code, 403)
        self.assertTrue(Ticket.objects.filter(pk=t.pk).exists())

    def test_delete_ticket_through_page(self):
        t = self.ticket()
        self.client.force_login(self.admin)
        r = self.client.get(reverse("tickets:ticket_delete", args=[t.pk]))
        self.assertContains(r, "Cette action est définitive")
        r = self.client.post(reverse("tickets:ticket_delete", args=[t.pk]), {"reason": "test"})
        self.assertRedirects(r, reverse("tickets:list"))
        self.assertFalse(Ticket.objects.exists())

    def test_deletion_log_is_immutable(self):
        admin_actions.delete_ticket(self.ticket(), self.admin)
        log = DeletionLog.objects.get()
        with self.assertRaises(ValidationError):
            log.delete()

    # --- Utilisateurs ----------------------------------------------------
    def test_delete_agent_puts_open_tickets_back_to_assign(self):
        t = self.ticket()
        workflow.assign(t, self.agent, by=self.sup)
        admin_actions.delete_user(self.agent, self.admin)
        t.refresh_from_db()
        self.assertIsNone(t.agent)
        self.assertEqual(t.status, S.NEW)
        self.assertFalse(User.objects.filter(username="agent").exists())

    def test_delete_client_deletes_his_tickets(self):
        self.ticket()
        self.ticket()
        admin_actions.delete_user(self.cli, self.admin)
        self.assertFalse(Ticket.objects.exists())
        self.assertEqual(DeletionLog.objects.filter(kind="TICKET").count(), 2)
        self.assertEqual(DeletionLog.objects.filter(kind="USER").count(), 1)

    def test_admin_cannot_delete_himself(self):
        with self.assertRaises(ValidationError):
            admin_actions.delete_user(self.admin, self.admin)

    def test_supervisor_cannot_delete_users(self):
        with self.assertRaises(PermissionDenied):
            admin_actions.delete_user(self.cli, self.sup)
        self.client.force_login(self.sup)
        self.assertEqual(self.client.get(reverse("tickets:users")).status_code, 403)

    def test_users_page_and_delete_page(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("tickets:users"))
        self.assertContains(r, "cli")
        r = self.client.post(reverse("tickets:user_delete", args=[self.cli.pk]))
        self.assertRedirects(r, reverse("tickets:users"))
        self.assertFalse(User.objects.filter(username="cli").exists())

    def test_toggle_user(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("tickets:user_toggle", args=[self.agent.pk]))
        self.agent.refresh_from_db()
        self.assertFalse(self.agent.is_active)