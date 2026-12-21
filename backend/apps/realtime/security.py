from typing import Any

from channels.auth import AuthMiddlewareStack
from channels.security.websocket import AllowedHostsOriginValidator


def OriginSessionMiddlewareStack(inner: Any) -> Any:
    """Session-cookie auth plus an Origin check (rejects cross-site socket hijacking)."""
    return AllowedHostsOriginValidator(AuthMiddlewareStack(inner))
