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

        categories = list(Category.objects.filter(is_active=True))
        if Ticket.objects.exists():
            self.stdout.write("Des tickets existent déjà : création des exemples ignorée.")
        elif not categories:
            self.stdout.write(self.style.WARNING(
                "Aucune catégorie : tickets d'exemple non créés. Connectez-vous en administrateur, "
                "créez vos catégories (menu « Catégories »), puis relancez cette commande."))
        else:
            now = timezone.now()
            samples = [
                (c1, "Le site de l'entreprise ne s'affiche plus", "HIGH", "HIGH", 3),
                (c2, "Facture de novembre en double", "LOW", "MEDIUM", 30),
                (c1, "Compte de messagerie bloqué", "MEDIUM", "MEDIUM", 80),
                (c2, "Les appels entrants ne sont plus transférés", "MEDIUM", "HIGH", 20),
                (c1, "Informations sur l'offre d'hébergement", "LOW", "LOW", 2),
            ]
            for i, (client, title, impact, urgency, hours_ago) in enumerate(samples):
                # Les exemples sont répartis sur les catégories créées par l'administrateur.
                cat = categories[i % len(categories)]
                t = workflow.create_ticket(
                    client=client, title=title, category=cat, impact=impact,
                    urgency=urgency, description=title,
                )
                # On antidate pour rendre la démonstration des SLA parlante.
                shift = timedelta(hours=hours_ago)
                Ticket.objects.filter(pk=t.pk).update(
                    created_at=t.created_at - shift,
                    response_due=t.response_due - shift,
                    resolution_due=t.resolution_due - shift,
                )
                t.interventions.update(created_at=now - shift)

            # MODIFIÉ : plus d'attribution automatique. Pour la démonstration, le superviseur
            # attribue 3 tickets ; les 2 plus anciens restent « à attribuer ».
            for t in Ticket.objects.order_by("created_at")[2:]:
                workflow.assign(t, workflow.pick_agent(t), by=sup)

            t = Ticket.objects.get(title__startswith="Informations sur l'offre")
            workflow.change_status(t, Ticket.Status.IN_PROGRESS, t.agent, "Pris en charge.")
            workflow.change_status(t, Ticket.Status.RESOLVED, t.agent, "Brochure et tarifs envoyés au client.")

        self.stdout.write(self.style.SUCCESS(
            f"Données créées. Mot de passe de tous les comptes : {PASSWORD}\n"
            "Comptes : admin, superviseur, kofi, ama, yao (agents), client1, client2"
        ))