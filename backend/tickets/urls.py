from django.urls import path
from . import views, views_admin, views_categories, views_merge, views_notifications

app_name = "tickets"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("tickets/", views.ticket_list, name="list"),
    path("tickets/nouveau/", views.ticket_create, name="create"),
    path("tickets/<int:pk>/", views.ticket_detail, name="detail"),
    path("tickets/<int:pk>/commenter/", views.ticket_comment, name="comment"),
    path("tickets/<int:pk>/statut/", views.ticket_status, name="status"),
    path("tickets/<int:pk>/attribuer/", views.ticket_assign, name="assign"),
    path("tickets/<int:pk>/priorite/", views.ticket_priority, name="priority"),
    path("tickets/<int:pk>/fusionner/", views_merge.ticket_merge, name="merge"),
        # Notifications
    path("notifications/", views_notifications.notification_list, name="notifications"),
    path("notifications/tout-lire/", views_notifications.notifications_read_all,
         name="notifications_read_all"),
        # NOUVEAU : gestion des catégories (administrateur)
    path("categories/", views_categories.category_list, name="categories"),
    path("categories/nouvelle/", views_categories.category_create, name="category_create"),
    path("categories/<int:pk>/modifier/", views_categories.category_edit, name="category_edit"),
    path("categories/<int:pk>/activer/", views_categories.category_toggle, name="category_toggle"),
    path("categories/<int:pk>/supprimer/", views_categories.category_delete, name="category_delete"),

        # NOUVEAU : administration (suppressions, utilisateurs)
    path("tickets/<int:pk>/supprimer/", views_admin.ticket_delete, name="ticket_delete"),
    path("utilisateurs/", views_admin.user_list, name="users"),
    path("utilisateurs/<int:pk>/activer/", views_admin.user_toggle, name="user_toggle"),
    path("utilisateurs/<int:pk>/supprimer/", views_admin.user_delete, name="user_delete"),
]
