"""Request-local progress notifications for the tutor stream."""

from contextvars import ContextVar
from typing import Callable

progress_callback: ContextVar[Callable | None] = ContextVar("tutor_progress", default=None)


def notify(stage: str, **details) -> None:
    callback = progress_callback.get()
    if callback:
        callback({"type": "progress", "stage": stage, **details})
