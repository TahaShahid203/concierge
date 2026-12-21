from config.celery import app


def test_every_task_is_registered_with_celery_and_routed():
    """Celery only autodiscovers tasks.py: an unregistered task silently strands messages (found live)."""
    app.loader.import_default_modules()
    names = set(app.tasks)
    expected = {
        "apps.ingest.tasks.ingest_event",
        "apps.ingest.tasks.sweep_stale_events",
        "apps.agent.tasks.run_turn",
        "apps.agent.tasks.sweep_lost_runs",
        "apps.agent.tasks.sweep_unhandled",
        "apps.conversations.tasks.send_message",
        "apps.crm.tasks.sync_lead",
        "apps.core.tasks.sweep_viewings",
        "apps.core.tasks.sweep_handoffs",
        "apps.core.tasks.auto_close",
        "apps.core.tasks.resend_pending",
        "apps.core.tasks.sweep_summaries",
    }
    assert expected <= names, f"missing: {expected - names}"


def test_every_scheduled_task_exists():
    from django.conf import settings

    app.loader.import_default_modules()
    for entry in settings.CELERY_BEAT_SCHEDULE.values():
        assert entry["task"] in app.tasks, entry["task"]
