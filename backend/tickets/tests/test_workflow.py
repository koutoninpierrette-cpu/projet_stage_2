from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from backend.tickets.models import Category, Intervention, Priority, Ticket, compute_priority  # MODIFIÉ
from backend.tickets.services import workflow  # MODIFIÉ
from backend.tickets.services.sla import check_sla  # MODIFIÉ

User = get_user_model()
S = Ticket.Status


class BaseCase(TestCase):
    def setUp(self):
        self.client_user = User.objects.create_user("cli", password="x", role=User.Role.CLIENT)
        self.agent1 = User.objects.create_user("a1", password="x", role=User.Role.AGENT)
        self.agent2 = User.objects.create_user("a2", password="x", role=User.Role.AGENT)
        self.sup = User.objects.create_user("sup", password="x", role=User.Role.SUPERVISOR)
        self.cat = Category.objects.create(name="Réseau")
        self.cat.agents.add(self.agent2)

    def new_ticket(self, impact="MEDIUM", urgency="MEDIUM", **kw):
        # MODIFIÉ : ces tests vérifient le traitement d'un ticket déjà attribué,
        # on demande donc explicitement l'attribution automatique.
        kw.setdefault("auto_assign", True)
        return workflow.create_ticket(client=self.client_user, title="Test", description="d",
                                      category=self.cat, impact=impact, urgency=urgency, **kw)


class PriorityTests(BaseCase):
    def test_matrix(self):
        self.assertEqual(compute_priority("HIGH", "HIGH"), Priority.CRITICAL)
        self.assertEqual(compute_priority("LOW", "LOW"), Priority.LOW)

    def test_due_dates_follow_priority(self):
        t = self.new_ticket("HIGH", "HIGH")
        self.assertEqual(t.resolution_due - t.created_at, timedelta(hours=4))
        self.assertTrue(t.reference.startswith("TCK-"))


class AssignmentTests(BaseCase):
    def test_auto_assign_to_category_specialist(self):
        t = self.new_ticket()
        self.assertEqual(t.agent, self.agent2)
        self.assertEqual(t.status, S.ASSIGNED)

    def test_least_loaded_agent(self):
        self.cat.agents.clear()
        first = self.new_ticket()
        second = self.new_ticket()
        self.assertNotEqual(first.agent, second.agent)

    def test_only_supervisor_can_assign(self):
        t = self.new_ticket()
        with self.assertRaises(PermissionDenied):
            workflow.assign(t, self.agent1, by=self.agent2)
        workflow.assign(t, self.agent1, by=self.sup)
        self.assertEqual(t.agent, self.agent1)
class WaitingForSupervisorTests(BaseCase):
    """NOUVEAU : par défaut, un ticket attend qu'un superviseur lui attribue un agent."""

    def test_new_ticket_waits_for_supervisor(self):
        t = self.new_ticket(auto_assign=None)  # réglage par défaut (TICKETS_AUTO_ASSIGN = False)
        self.assertIsNone(t.agent)
        self.assertEqual(t.status, S.NEW)
        self.assertFalse(t.interventions.filter(action=Intervention.Action.ASSIGNED).exists())

    def test_supervisor_assigns_then_ticket_is_assigned(self):
        t = self.new_ticket(auto_assign=None)
        workflow.assign(t, self.agent1, by=self.sup)
        self.assertEqual(t.agent, self.agent1)
        self.assertEqual(t.status, S.ASSIGNED)

    def test_admin_can_assign_too(self):
        admin = User.objects.create_user("adm", password="x", role=User.Role.ADMIN)
        t = self.new_ticket(auto_assign=None)
        workflow.assign(t, self.agent1, by=admin)
        self.assertEqual(t.agent, self.agent1)

    def test_agent_cannot_take_unassigned_ticket(self):
        t = self.new_ticket(auto_assign=None)
        with self.assertRaises(PermissionDenied):
            workflow.assign(t, self.agent1, by=self.agent1)
        self.assertEqual(workflow.allowed_transitions(t, self.agent1), [])

    def test_assign_form_suggests_competent_agent(self):
        from backend.tickets.forms import AssignForm
        t = self.new_ticket(auto_assign=None)
        form = AssignForm(ticket=t)
        self.assertEqual(form.fields["agent"].initial, self.agent2.pk)  # agent2 est compétent
        self.assertIn("Agent suggéré", form.fields["agent"].help_text)

    def test_dashboard_lists_tickets_to_assign(self):
        t = self.new_ticket(auto_assign=None)
        self.client.force_login(self.sup)
        r = self.client.get(reverse("tickets:dashboard"))
        self.assertContains(r, "À attribuer (1)")
        self.assertContains(r, t.reference)

class StatusAndSLATests(BaseCase):
    def test_invalid_transition_refused(self):
        t = self.new_ticket()
        with self.assertRaises(PermissionDenied):
            workflow.change_status(t, S.CLOSED, self.agent2)

    def test_pause_extends_deadline(self):
        t = self.new_ticket()
        due_before = t.resolution_due
        workflow.change_status(t, S.WAITING, self.agent2)
        later = timezone.now() + timedelta(hours=2)
        with mock.patch("django.utils.timezone.now", return_value=later):
            workflow.change_status(t, S.IN_PROGRESS, self.agent2)
        self.assertAlmostEqual((t.resolution_due - due_before).total_seconds(), 7200, delta=5)

    def test_resolve_and_client_closes(self):
        t = self.new_ticket()
        workflow.change_status(t, S.IN_PROGRESS, self.agent2)
        workflow.change_status(t, S.RESOLVED, self.agent2)
        self.assertEqual(t.sla_state, "met")
        workflow.change_status(t, S.CLOSED, self.client_user)
        self.assertIsNotNone(t.closed_at)

    def test_priority_change_recomputes_sla(self):
        t = self.new_ticket("LOW", "LOW")
        workflow.change_priority(t, Priority.CRITICAL, self.agent2)
        self.assertEqual(t.resolution_due - t.created_at, timedelta(hours=4))

    def test_breach_detected_once(self):
        t = self.new_ticket("HIGH", "HIGH")
        later = timezone.now() + timedelta(hours=5)
        with mock.patch("django.utils.timezone.now", return_value=later):
            self.assertEqual(check_sla(), (0, 1))
            self.assertEqual(check_sla(), (0, 0))
        self.assertTrue(t.interventions.filter(action=Intervention.Action.SLA_BREACH).exists())


class HistoryTests(BaseCase):
    def test_history_is_immutable(self):
        t = self.new_ticket()
        entry = t.interventions.first()
        entry.comment = "modifié"
        with self.assertRaises(ValidationError):
            entry.save()
        with self.assertRaises(ValidationError):
            entry.delete()

    def test_every_action_is_logged(self):
        t = self.new_ticket()
        workflow.add_comment(t, self.agent2, "Bonjour")
        actions = list(t.interventions.values_list("action", flat=True))
        self.assertEqual(actions, ["CREATED", "ASSIGNED", "COMMENT"])
        t.refresh_from_db()
        self.assertIsNotNone(t.first_response_at)


class ViewTests(BaseCase):
    def test_client_cannot_see_other_ticket(self):
        t = self.new_ticket()
        other = User.objects.create_user("other", password="x", role=User.Role.CLIENT)
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("tickets:detail", args=[t.pk])).status_code, 404)

    def test_pages_render(self):
        t = self.new_ticket()
        workflow.add_comment(t, self.agent2, "Note", internal=True)
        for user in (self.client_user, self.agent2, self.sup):
            self.client.force_login(user)
            for url in (reverse("tickets:dashboard"), reverse("tickets:list"),
                        reverse("tickets:create"), reverse("tickets:detail", args=[t.pk])):
                self.assertEqual(self.client.get(url).status_code, 200, (user, url))
        self.client.force_login(self.client_user)
        self.assertNotContains(self.client.get(reverse("tickets:detail", args=[t.pk])), "Note")