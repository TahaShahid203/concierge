from __future__ import annotations

from typing import Any

from channels.generic.websocket import AsyncJsonWebsocketConsumer

from apps.realtime.events import STAFF_GROUP, conversation_group


class StaffConsumer(AsyncJsonWebsocketConsumer):
    """Authenticated staff socket. Receives notifications; tracks who is viewing a conversation."""

    viewing: str | None = None

    async def connect(self) -> None:
        user = self.scope.get("user")
        if user is None or not user.is_authenticated:
            await self.close(code=4401)
            return
        await self.channel_layer.group_add(STAFF_GROUP, self.channel_name)
        await self.accept()

    async def disconnect(self, code: int) -> None:
        await self.channel_layer.group_discard(STAFF_GROUP, self.channel_name)
        await self._leave_current()

    async def receive_json(self, content: dict[str, Any], **kwargs: Any) -> None:
        kind = content.get("type")
        if kind == "ping":
            await self.send_json({"type": "pong"})
        elif kind == "view":
            await self._leave_current()
            conversation_id = str(content.get("conversation_id", ""))
            if conversation_id.isdigit():
                self.viewing = conversation_group(conversation_id)
                await self.channel_layer.group_add(self.viewing, self.channel_name)
                await self.channel_layer.group_send(
                    self.viewing,
                    {
                        "type": "notify",
                        "event": "presence.joined",
                        "data": {"conversation_id": int(conversation_id), "staff": str(self.scope["user"])},
                    },
                )

    async def _leave_current(self) -> None:
        if self.viewing:
            await self.channel_layer.group_discard(self.viewing, self.channel_name)
            self.viewing = None

    async def notify(self, message: dict[str, Any]) -> None:
        await self.send_json({"type": "event", "event": message["event"], "data": message["data"]})


class SimulatorConsumer(AsyncJsonWebsocketConsumer):
    """Unauthenticated, one socket per fake phone. Only available when the simulator UI is enabled."""

    async def connect(self) -> None:
        from django.conf import settings

        from apps.realtime.events import simulator_group

        if not settings.SIMULATOR_UI_ENABLED:
            await self.close(code=4403)
            return
        self.group = simulator_group(self.scope["url_route"]["kwargs"]["phone"])
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()

    async def disconnect(self, code: int) -> None:
        if hasattr(self, "group"):
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def notify(self, message: dict[str, Any]) -> None:
        await self.send_json({"type": "event", "event": message["event"], "data": message["data"]})
