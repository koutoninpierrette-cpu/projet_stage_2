"""Crée des données de démonstration : SLA, catégories, utilisateurs, tickets."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from backend.tickets.models import DEFAULT_SLA_HOURS, Category, SLAPolicy, Ticket
from backend.tickets.services import workflow

User = get_user_model()
PASSWORD = "Demo2026!"


class Command(BaseCommand):
    help = "Initialise des données de démonstration."

    @transaction.atomic
    def handle(self, *args, **options):
        for prio, (resp, res) in DEFAULT_SLA_HOURS.items():
            SLAPolicy.objects.update_or_create(
                priority=prio, defaults={"response_hours": resp, "resolution_hours": res}
            )

        def user(username, first, last, role, **extra):
            u, created = User.objects.get_or_create(
                username=username,
                defaults={"first_name": first, "last_name": last, "role": role,
                          "email": f"{username}@exemple.tg", **extra},
            )
            if created:
                u.set_password(PASSWORD)
                u.save()
            return u

        admin = user("admin", "Admin", "Système", User.Role.ADMIN,
                     is_staff=True, is_superuser=True)
        sup = user("superviseur", "Afi", "Mensah", User.Role.SUPERVISOR)
        kofi = user("kofi", "Kofi", "Agbeko", User.Role.AGENT)
        ama = user("ama", "Ama", "Lawson", User.Role.AGENT)
        yao = user("yao", "Yao", "Dossou", User.Role.AGENT)
        c1 = user("client1", "Essi", "Kpodar", User.Role.CLIENT)
        c2 = user("client2", "Komi", "Adjo", User.Role.CLIENT)

        # Catégories adaptées à l'activité d'ADKontact (relation client et services numériques)
        cats = {}
        for name, description, agents in [
            ("Assistance technique", "Application ou service numérique en panne, message d'erreur.", [kofi]),
            ("Site web et hébergement", "Site inaccessible, mise à jour, nom de domaine.", [ama]),
            ("Messagerie et comptes d'accès", "Mot de passe, compte bloqué, e-mail professionnel.", [yao]),
            ("Centre d'appels et relation client", "Campagnes d'appels, standard téléphonique, SMS.", [kofi]),
            ("Facturation et contrat", "Facture, devis, abonnement.", [ama]),
            ("Demande d'information", "Question sur une offre ou un service.", [yao]),
            ("Réclamation", "Insatisfaction sur un service rendu (attribuée par le superviseur).", []),
        ]:
            cat, _ = Category.objects.get_or_create(name=name, defaults={"description": description})
            cat.agents.set(agents)
            cats[name] = cat

        if Ticket.objects.exists():
            self.stdout.write("Des tickets existent déjà : création des exemples ignorée.")
        else:
            now = timezone.now()
            samples = [
                (c1, "Le site de l'entreprise ne s'affiche plus", "Site web et hébergement", "HIGH", "HIGH", 3),
                (c2, "Facture de novembre en double", "Facturation et contrat", "LOW", "MEDIUM", 30),
                (c1, "Compte de messagerie bloqué", "Messagerie et comptes d'accès", "MEDIUM", "MEDIUM", 80),
                (c2, "Les appels entrants ne sont plus transférés", "Centre d'appels et relation client", "MEDIUM", "HIGH", 20),
                (c1, "Informations sur l'offre d'hébergement", "Demande d'information", "LOW", "LOW", 2),
            ]
            for client, title, cat, impact, urgency, hours_ago in samples:
                t = workflow.create_ticket(
                    client=client, title=title, category=cats[cat], impact=impact,
                    urgency=urgency,
                    description=f"{title}. Merci de traiter cette demande rapidement.",
                )
                # On antidate pour rendre la démonstration des SLA parlante.
                shift = timedelta(hours=hours_ago)
                Ticket.objects.filter(pk=t.pk).update(
                    created_at=t.created_at - shift,
                    response_due=t.response_due - shift,
                    resolution_due=t.resolution_due - shift,
                )
                t.interventions.update(created_at=now - shift)

            t = Ticket.objects.get(title__startswith="Informations sur l'offre")
            workflow.change_status(t, Ticket.Status.IN_PROGRESS, t.agent, "Pris en charge.")
            workflow.change_status(t, Ticket.Status.RESOLVED, t.agent, "Brochure et tarifs envoyés au client.")

        self.stdout.write(self.style.SUCCESS(
            f"Données créées. Mot de passe de tous les comptes : {PASSWORD}\n"
            "Comptes : admin, superviseur, kofi, ama, yao (agents), client1, client2"
        ))