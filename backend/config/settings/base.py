from pathlib import Path
from typing import Any

from config.env import database_from_url, env, env_bool, env_list

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = env("SECRET_KEY", required=True)
DEBUG = env_bool("DEBUG", False)
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "drf_spectacular",
    "channels",
    "apps.core",
    "apps.people",
    "apps.catalog",
    "apps.conversations",
    "apps.viewings",
    "apps.ingest",
    "apps.agent",
    "apps.crm",
    "apps.realtime",
    "apps.api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]

ROOT_URLCONF = "config.urls"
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
            ]
        },
    }
]
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {"default": database_from_url(env("DATABASE_URL", "postgres://concierge:concierge@db:5432/concierge"))}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "people.Staff"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True
STATIC_URL = "static/"

REDIS_URL = env("REDIS_URL", "redis://redis:6379/0")
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        # redis-py >= 6 defaults to a 5 s socket timeout, which equals the 5 s blocking wait channels_redis uses
        # to receive messages, so connections kept timing out. Give the socket more room than the blocking wait.
        "CONFIG": {"hosts": [{"address": REDIS_URL, "socket_timeout": 30, "socket_connect_timeout": 5}]},
    }
}

CELERY_BROKER_URL = REDIS_URL
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": 3600, "socket_connect_timeout": 2, "socket_timeout": 5}
# The edge must answer fast even when Redis is down: give up publishing quickly; Postgres + the sweeper remember.
CELERY_BROKER_CONNECTION_TIMEOUT = 2
CELERY_TASK_PUBLISH_RETRY = True
CELERY_TASK_PUBLISH_RETRY_POLICY = {"max_retries": 1, "interval_start": 0, "interval_step": 0.2, "interval_max": 0.5}
CELERY_TASK_DEFAULT_QUEUE = "maintenance"
CELERY_TASK_ROUTES = {
    "apps.ingest.tasks.*": {"queue": "ingest"},
    "apps.agent.tasks.*": {"queue": "turns"},
    "apps.conversations.tasks.*": {"queue": "send"},
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"login": "10/min"},
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}
SPECTACULAR_SETTINGS = {"TITLE": "Concierge API", "VERSION": "1.0.0"}

# Channel
CHANNEL = env("CHANNEL", "SIMULATOR")
SIMULATOR_SECRET = env("SIMULATOR_SECRET", "dev-simulator-secret")
TWILIO_AUTH_TOKEN = env("TWILIO_AUTH_TOKEN", "")
TWILIO_ACCOUNT_SID = env("TWILIO_ACCOUNT_SID", "")
TWILIO_WHATSAPP_FROM = env("TWILIO_WHATSAPP_FROM", "")
PUBLIC_BASE_URL = env("PUBLIC_BASE_URL", "http://localhost:8000")

# LLM roles: model names are configuration, never constants.
LLM_PROVIDER = env("LLM_PROVIDER", "FAKE")
OPENROUTER_API_KEY = env("OPENROUTER_API_KEY", "")
ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY", "")
AGENT_MODEL = env("AGENT_MODEL", "fake-agent")
CLASSIFIER_MODEL = env("CLASSIFIER_MODEL", "fake-classifier")
SUMMARY_MODEL = env("SUMMARY_MODEL", "fake-summary")
JUDGE_MODEL = env("JUDGE_MODEL", "fake-judge")
FALLBACK_MODEL = env("FALLBACK_MODEL", "")
EMBEDDING_MODEL = env("EMBEDDING_MODEL", "hash-384")
EMBEDDER = env("EMBEDDER", "HASH")
EMBEDDING_DIMENSIONS = 384

# Agent tuning (starting values, to be measured)
AGENT: dict[str, Any] = {
    "QUIET_PERIOD_SECONDS": 3,
    "MAX_HOLD_SECONDS": 10,
    "MAX_BATCH_MESSAGES": 10,
    "MAX_MESSAGE_CHARS_IN_PROMPT": 1000,
    "MAX_TOOL_CALLS": 8,
    "MAX_RESTARTS": 2,
    "HISTORY_TOKEN_BUDGET": 2000,
    "TEMPERATURE": 0.2,
    "LLM_TIMEOUT_SECONDS": 45,
    "LLM_BACKOFF_SECONDS": (2, 8, 30),
    "LEASE_SECONDS": 120,
    "FLOOD_MESSAGES_PER_MINUTE": 30,
    "MAX_RUNS_PER_CONVERSATION_PER_DAY": 40,
    "CIRCUIT_FAILURE_THRESHOLD": 5,
    "CIRCUIT_OPEN_SECONDS": 60,
    "CIRCUIT_HANDOFF_AFTER_SECONDS": 300,
    "PACING_MIN_SECONDS": 1.0,
    "PACING_MAX_SECONDS": 4.0,
    "BUDGET_FLOOR": 10_000,
}
HANDOFF_DUE_MINUTES = 15
VIEWING_STAFF_DUE_MINUTES = 120
REMINDER_AFTER_HOURS = 4
CONFIRMATION_EXPIRES_HOURS = 24
OFFERS_EXPIRE_HOURS = 72
AUTO_CLOSE_DAYS = 14

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

CELERY_BEAT_SCHEDULE = {
    "sweep-stale-events": {
        "task": "apps.ingest.tasks.sweep_stale_events",
        "schedule": 30.0,
        "options": {"queue": "maintenance"},
    },
    "sweep-unhandled": {
        "task": "apps.agent.tasks.sweep_unhandled",
        "schedule": 30.0,
        "options": {"queue": "maintenance"},
    },
    "sweep-lost-runs": {
        "task": "apps.agent.tasks.sweep_lost_runs",
        "schedule": 60.0,
        "options": {"queue": "maintenance"},
    },
    "resend-pending": {"task": "apps.core.tasks.resend_pending", "schedule": 30.0, "options": {"queue": "maintenance"}},
    "sweep-viewings": {"task": "apps.core.tasks.sweep_viewings", "schedule": 60.0, "options": {"queue": "maintenance"}},
    "sweep-handoffs": {"task": "apps.core.tasks.sweep_handoffs", "schedule": 60.0, "options": {"queue": "maintenance"}},
    "sweep-summaries": {
        "task": "apps.core.tasks.sweep_summaries",
        "schedule": 120.0,
        "options": {"queue": "maintenance"},
    },
    "auto-close": {"task": "apps.core.tasks.auto_close", "schedule": 3600.0, "options": {"queue": "maintenance"}},
}
CELERY_TASK_ROUTES["apps.core.tasks.*"] = {"queue": "maintenance"}
CELERY_TASK_ROUTES["apps.crm.tasks.*"] = {"queue": "maintenance"}

SIM_CLOCK_ENABLED = env_bool("SIM_CLOCK_ENABLED", False)
SIMULATOR_UI_ENABLED = env_bool("SIMULATOR_UI_ENABLED", True)
INTERNAL_BASE_URL = env("INTERNAL_BASE_URL", "http://localhost:8000")
CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}
