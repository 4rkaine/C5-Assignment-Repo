"""
Django settings. Everything environment-specific is read from env vars
(see .env.example). No secrets or hosts are hard-coded.
"""
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    return str(env(name, str(default))).lower() in {"1", "true", "yes", "on"}


def env_int(name, default):
    return int(env(name, default))


def env_list(name, default=""):
    return [v.strip() for v in env(name, default).split(",") if v.strip()]


SECRET_KEY = env("DJANGO_SECRET_KEY", "insecure-dev-key-change-me")
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "centers",
    "accounts.apps.AccountsConfig",
    "web",
    "portal",
    "patients",
    "catalog",
    "orders",
    "reporting",
    "sharing",
    "audit",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --- Database (Postgres by default; everything from env) -------------------
DB_ENGINE = env("DB_ENGINE", "django.db.backends.postgresql")
DATABASES = {
    "default": {
        "ENGINE": DB_ENGINE,
        "NAME": env("DB_NAME", "radiology"),
        "USER": env("DB_USER", ""),
        "PASSWORD": env("DB_PASSWORD", ""),
        "HOST": env("DB_HOST", "localhost"),
        "PORT": env("DB_PORT", "5432"),
        "CONN_MAX_AGE": env_int("DB_CONN_MAX_AGE", 0 if env_bool("DB_POOL", True) else 60),
        "CONN_HEALTH_CHECKS": True,
    }
}
if env_bool("DB_POOL", True) and "postgresql" in DB_ENGINE:
    # psycopg3 connection pool (Django >= 5.1). Pool and CONN_MAX_AGE are exclusive.
    DATABASES["default"]["OPTIONS"] = {
        "pool": {
            "min_size": env_int("DB_POOL_MIN_SIZE", 4),
            "max_size": env_int("DB_POOL_MAX_SIZE", 20),
        }
    }

AUTH_USER_MODEL = "accounts.User"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Redis: cache + Celery -------------------------------------------------
REDIS_URL = env("REDIS_URL", "redis://localhost:6379/0")
CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}
if "test" in sys.argv:  # tests need no Redis
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Sessions live in Redis: no database read or write per request. A Redis flush signs everyone out.
SESSION_ENGINE = env("SESSION_ENGINE", "django.contrib.sessions.backends.cache")
SESSION_CACHE_ALIAS = "default"

CELERY_BROKER_URL = env("CELERY_BROKER_URL", env("REDIS_URL", "redis://localhost:6379/1"))
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", env("REDIS_URL", "redis://localhost:6379/2"))
CELERY_TASK_ALWAYS_EAGER = env_bool("CELERY_TASK_ALWAYS_EAGER", False)  # True in tests
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_TIME_LIMIT = env_int("CELERY_TASK_TIME_LIMIT", 300)
CELERY_TIMEZONE = "UTC"
CELERY_BEAT_SCHEDULE = {
    "archive-stale-reports": {
        "task": "reporting.tasks.archive_stale_reports",
        "schedule": env_int("ARCHIVE_SWEEP_SECONDS", 3600),
    },
}

# --- Auth ---------------------------------------------------------------------
# TEMPORARY: fixed login code, nothing is emailed. Set OTP_FIXED_CODE= (empty) to use random codes.
OTP_FIXED_CODE = env("OTP_FIXED_CODE", "9999")
LOGIN_URL = "/"
LOGIN_REDIRECT_URL = "/orders/"
SESSION_COOKIE_AGE = env_int("SESSION_COOKIE_AGE", 8 * 3600)

# --- Domain settings --------------------------------------------------------
REPORT_ARCHIVE_AFTER_DAYS = env_int("REPORT_ARCHIVE_AFTER_DAYS", 30)
SHARE_LINK_TTL_DAYS = env_int("SHARE_LINK_TTL_DAYS", 14)
# Patient-facing "expected by" estimate: hours from booking (or scan time) by priority.
PORTAL_TURNAROUND_ROUTINE_HOURS = env_int("PORTAL_TURNAROUND_ROUTINE_HOURS", 24)
PORTAL_TURNAROUND_URGENT_HOURS = env_int("PORTAL_TURNAROUND_URGENT_HOURS", 4)
PORTAL_TURNAROUND_STAT_HOURS = env_int("PORTAL_TURNAROUND_STAT_HOURS", 1)
# Public (patient-facing) origin, kept separate from the staff/API origin.
PATIENT_PORTAL_BASE_URL = env("PATIENT_PORTAL_BASE_URL", "http://localhost:8000")

# --- DRF --------------------------------------------------------------------
REST_FRAMEWORK = {
    # Auth intentionally not wired yet. Replace these two when auth lands.
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    # Authenticated + role check. A view with no `role_map` is admin-only.
    "DEFAULT_PERMISSION_CLASSES": ["accounts.permissions.RolePermission"],
    "DEFAULT_PAGINATION_CLASS": "common.pagination.DefaultCursorPagination",
    "PAGE_SIZE": env_int("API_PAGE_SIZE", 50),
    "EXCEPTION_HANDLER": "common.api.exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}
SPECTACULAR_SETTINGS = {"TITLE": "Radiology Workflow API", "VERSION": "0.1.0"}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": (
        "django.contrib.staticfiles.storage.StaticFilesStorage"
        if DEBUG or "test" in sys.argv  # hashed/compressed files only for collectstatic deploys
        else "whitenoise.storage.CompressedManifestStaticFilesStorage")},
}

if not DEBUG:
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    SESSION_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", True)
    CSRF_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", True)
