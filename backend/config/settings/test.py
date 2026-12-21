import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("DATABASE_URL", "postgres://concierge:concierge@db:5432/concierge")

from .base import *  # noqa: F403

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
CELERY_TASK_ALWAYS_EAGER = False
LLM_PROVIDER = os.environ.get("EVAL_LLM_PROVIDER", "FAKE")
EMBEDDER = "HASH"
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
AGENT = {**AGENT, "QUIET_PERIOD_SECONDS": 0, "MAX_HOLD_SECONDS": 0, "PACING_MIN_SECONDS": 0, "PACING_MAX_SECONDS": 0}  # noqa: F405
AGENT_MODEL = os.environ.get("EVAL_AGENT_MODEL", "fake-model")
CLASSIFIER_MODEL = os.environ.get("EVAL_CLASSIFIER_MODEL", AGENT_MODEL)
SUMMARY_MODEL = JUDGE_MODEL = AGENT_MODEL
FALLBACK_MODEL = ""
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
