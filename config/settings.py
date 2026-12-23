"""
Configuration Django du projet HelpDesk (gestion des tickets de support).
Les valeurs sensibles sont lues depuis les variables d'environnement (fichier .env).
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env_file(path):
    """Charge un fichier .env simple (CLE=valeur) sans dépendance externe."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_env_file(BASE_DIR / ".env")

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")
DEBUG = os.environ.get("DJANGO_DEBUG") == "True"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS").split(",")

INSTALLED_APPS = [
    "daphne",  # en premier : runserver gère alors aussi les WebSockets
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "channels",
    "backend",
    "backend.tickets",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "frontend/templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "backend.tickets.context_processors.notifications",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

ASGI_APPLICATION = "config.asgi.application"

# --- Temps réel (Django Channels) ----------------------------------------
# Sans REDIS_URL dans .env : messages transmis en mémoire (développement, un seul serveur).
# Avec REDIS_URL=redis://127.0.0.1:6379/0 : transmis par Redis (mise en ligne).
REDIS_URL = os.environ.get("REDIS_URL", "")
if REDIS_URL:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [REDIS_URL]},
        }
    }
else:
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

# --- Base de données : PostgreSQL ---------------------------------------
# Mettre USE_SQLITE=True dans .env uniquement pour un test rapide sans PostgreSQL.
if os.environ.get("USE_SQLITE", "False") == "True":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("DB_NAME"),
            "USER": os.environ.get("DB_USER"),
            "PASSWORD": os.environ.get("DB_PASSWORD"),
            "HOST": os.environ.get("DB_HOST"),
            "PORT": os.environ.get("DB_PORT"),
        }
    }

AUTH_USER_MODEL = "backend.User"

AUTH_PASSWORD_VALIDATORS = [
    # Règle principale : au moins 8 caractères
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Africa/Lome"
USE_I18N = True
USE_TZ = True

STATIC_URL = "frontend/static/"
STATICFILES_DIRS = [BASE_DIR / "frontend/static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "tickets:dashboard"
LOGOUT_REDIRECT_URL = "login"

# --- E-mails --------------------------------------------------------------
# Les valeurs sont lues dans le fichier .env grâce à os.environ.get("NOM", "défaut") :
# si la variable NOM existe dans .env, Django prend sa valeur, sinon il prend la valeur par défaut.

# Méthode d'envoi des e-mails.
# Par défaut : "console", les e-mails s'affichent dans le terminal sans être envoyés.
# Si .env contient EMAIL_BACKEND=...smtp.EmailBackend, ils sont envoyés en SMTP (vers Mailtrap).
EMAIL_BACKEND = os.environ.get(
    "EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
)

# Adresse du serveur SMTP qui reçoit les e-mails : ici, le bac à sable de Mailtrap.
EMAIL_HOST = os.environ.get("EMAIL_HOST", "sandbox.smtp.mailtrap.io")

# Port de connexion au serveur SMTP (Mailtrap accepte 25, 465, 587 et 2525).
# int(...) convertit le texte lu dans .env en nombre, car Django attend un entier.
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "2525"))

# Nom d'utilisateur SMTP fourni par Mailtrap (onglet Integration du bac à sable).
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")

# Mot de passe SMTP fourni par Mailtrap.
# Il est écrit uniquement dans .env, qui n'est jamais envoyé sur GitHub (.gitignore).
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")

# Chiffre la connexion avec le serveur (STARTTLS) pour que le mot de passe
# et le contenu des e-mails ne circulent pas en clair.
# == "True" transforme le texte "True" lu dans .env en vrai booléen Python (True/False).
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "True") == "True"

# Temps d'attente maximal (en secondes) pour joindre le serveur.
# Si Mailtrap ne répond pas, Django abandonne au lieu de bloquer la page.
EMAIL_TIMEOUT = 10

# Adresse d'expéditeur utilisée par défaut dans tous les e-mails de l'application
# (mot de passe oublié, alertes SLA). Le nom "HelpDesk" s'affiche devant l'adresse.
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "HelpDesk <helpdesk@exemple.tg>")

# --- Paramètres métier du SLA -------------------------------------------
# Seuil (en %) à partir duquel un ticket est considéré "à risque".
SLA_AT_RISK_THRESHOLD = 0.75


# --- Attribution des tickets ----------------------------------------------
# False : un nouveau ticket reste « Nouveau » (en attente) jusqu'à ce qu'un
# superviseur ou un administrateur choisisse l'agent. True : attribution automatique
# à l'agent compétent le moins chargé, dès la création.
TICKETS_AUTO_ASSIGN = False