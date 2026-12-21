import random
from typing import Any

from celery import shared_task
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist

from apps.conversations.send import NotYet, deliver


def pacing_delay(body: str) -> float:
    """A small, length-based, jittered pause so replies read naturally."""
    cfg = settings.AGENT
    base = cfg["PACING_MIN_SECONDS"] + min(len(body) / 120, 1) * (cfg["PACING_MAX_SECONDS"] - cfg["PACING_MIN_SECONDS"])
    return float(round(base * random.uniform(0.8, 1.2), 2))  # noqa: S311


@shared_task(bind=True, max_retries=40, name="apps.conversations.tasks.send_message")
def send_message(self: Any, message_id: int, allow_opted_out: bool = False) -> int:
    from apps.conversations.channels import ChannelTransientError

    try:
        deliver(message_id, allow_opted_out=allow_opted_out)
    except ObjectDoesNotExist:
        return message_id  # the message was removed (e.g. test data cleared); nothing to send
    except NotYet:
        raise self.retry(countdown=2) from None  # an earlier reply is still in flight: keep order
    except ChannelTransientError as exc:
        raise self.retry(countdown=min(2**self.request.retries * 2, 120), exc=exc) from exc
    return message_id


def schedule_send(message_id: int, body: str, *, paced: bool = True, allow_opted_out: bool = False) -> None:
    """Called after the transaction commits; the delay happens in the queue, never in a worker."""
    send_message.apply_async(args=[message_id, allow_opted_out], countdown=pacing_delay(body) if paced else 0)
