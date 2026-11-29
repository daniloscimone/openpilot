from collections.abc import Callable
from datetime import UTC, datetime
from time import monotonic


class EventBus:
    """Operational events for the frontend and local trace, without model or tool payloads."""

    def __init__(self, session: str, emit: Callable[[str, dict], None]):
        self.session = session
        self.emit = emit
        self.started = monotonic()

    def publish(self, event: str, status: str, **metadata) -> None:
        self.emit("agent.activity", {
            "timestamp": datetime.now(UTC).isoformat(),
            "session": self.session, "task": self.session, "agent": "computer",
            "event": event, "status": status, "elapsed": round(monotonic() - self.started, 2),
            "metadata": metadata,
        })
