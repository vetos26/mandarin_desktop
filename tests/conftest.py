"""Общие фикстуры тестов: приложение Qt и ожидание событий."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Any, ClassVar

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def wait_for(app, predicate: Callable[[], bool], timeout: float = 6.0) -> bool:
    """Крутит цикл событий Qt, пока условие не станет истинным."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return predicate()


class Collector:
    """Приёмник сигналов Qt.

    Держим экземпляры живыми до конца сессии: PySide6 не хранит сильную
    ссылку на получателя-не-QObject, и освобождённый получатель может
    уронить Qt при следующей обработке событий.
    """

    _keep: ClassVar[list[Collector]] = []

    def __init__(self) -> None:
        self.items: list[tuple[Any, ...]] = []
        Collector._keep.append(self)

    def append(self, *args: Any) -> None:
        self.items.append(args)

    @property
    def last(self) -> tuple[Any, ...]:
        return self.items[-1] if self.items else ()

    def __bool__(self) -> bool:
        return bool(self.items)

    def __len__(self) -> int:
        return len(self.items)
