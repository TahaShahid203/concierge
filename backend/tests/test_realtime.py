import pytest
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.db import transaction

from apps.realtime.events import STAFF_GROUP, publish
from config.asgi import application

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.mark.asyncio
async def test_anonymous_socket_is_refused():
    communicator = WebsocketCommunicator(application, "/ws/staff/", headers=[(b"origin", b"http://localhost:8000")])
    connected, _code = await communicator.connect()
    assert not connected
    await communicator.disconnect()


@pytest.mark.asyncio
async def test_authenticated_socket_receives_group_notifications(staff):
    from channels.testing import WebsocketCommunicator as WC

    from apps.realtime.consumers import StaffConsumer

    communicator = WC(StaffConsumer.as_asgi(), "/ws/staff/")
    communicator.scope["user"] = staff
    connected, _ = await communicator.connect()
    assert connected
    await get_channel_layer().group_send(
        STAFF_GROUP, {"type": "notify", "event": "message.created", "data": {"conversation_id": 7}}
    )
    event = await communicator.receive_json_from()
    assert event == {"type": "event", "event": "message.created", "data": {"conversation_id": 7}}
    await communicator.send_json_to({"type": "ping"})
    assert (await communicator.receive_json_from())["type"] == "pong"
    await communicator.disconnect()


def test_events_are_published_only_after_commit(django_capture_on_commit_callbacks):
    sent = []

    from apps.realtime import events

    original = events.get_channel_layer
    events.get_channel_layer = lambda: type("L", (), {"group_send": staticmethod(lambda *a, **k: sent.append(a))})()
    try:
        with pytest.raises(RuntimeError), transaction.atomic():
            publish("message.created", {"x": 1})
            raise RuntimeError("rolled back")
        assert sent == []  # a rolled-back transaction never emits an event
    finally:
        events.get_channel_layer = original
