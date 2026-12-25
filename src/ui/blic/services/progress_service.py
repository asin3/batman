"""Thread-safe progress event distribution for BLIC SSE."""

from queue import Queue
from threading import Lock
from typing import Any

_subscribers: set[Queue] = set()
_lock = Lock()


def subscribe() -> Queue:
    """Register a browser progress-event subscriber."""
    subscriber = Queue()
    with _lock:
        _subscribers.add(subscriber)
    return subscriber


def unsubscribe(subscriber: Queue) -> None:
    """Remove a progress-event subscriber."""
    with _lock:
        _subscribers.discard(subscriber)


def publish(event: dict[str, Any]) -> None:
    """Broadcast an actual pipeline progress event."""
    with _lock:
        subscribers = list(_subscribers)

    for subscriber in subscribers:
        subscriber.put(event)
