#!/usr/bin/env python3
"""Снимает скриншоты интерфейса в демо-режиме (для документации).

Запуск (нужен Qt и виртуальный дисплей, например offscreen):

    QT_QPA_PLATFORM=offscreen python tools/screenshots.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mandarin import theme
from mandarin.app import Application
from mandarin.demo import fixtures
from mandarin.ui import icons
from PySide6.QtWidgets import QApplication, QWidget

OUT = ROOT / "docs" / "screenshots"
PHONE = "+7 916 123-45-67"


def pump(app: QApplication, seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def wait_until(app: QApplication, predicate, timeout: float = 15.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def shot(app: QApplication, widget: QWidget, name: str) -> Path:
    widget.repaint()
    app.processEvents()
    target = OUT / name
    pixmap = widget.grab()
    pixmap.save(str(target), "PNG")
    print(f"  · {target.relative_to(ROOT)} ({pixmap.width()}×{pixmap.height()})")
    return target


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    app.setApplicationName("Mandarin Desktop")
    app.setOrganizationName("Mandarin")
    theme.apply_theme(app)
    app.setWindowIcon(icons.app_icon())

    controller = Application(app, demo=True, language="ru-RU")
    controller.start()

    pump(app, 0.3)
    shot(app, controller.splash, "01-splash.png")

    if not wait_until(
        app, lambda: controller.login is not None and controller.login.isVisible(), 20
    ):
        print("Не дождались экрана входа")
        controller.shutdown()
        return 1
    pump(app, 0.3)
    shot(app, controller.login, "02-login-phone.png")

    controller.login.fill_phone(PHONE)
    controller.login.press_send_code()
    if not wait_until(app, lambda: controller.login._stack.currentIndex() == 1, 10):
        print("Код не запрошен")
        controller.shutdown()
        return 1
    controller.login.fill_code("12")
    pump(app, 0.35)
    shot(app, controller.login, "03-login-code.png")

    controller.login.fill_code(fixtures.DEMO_CODE)
    if not wait_until(
        app, lambda: controller.main is not None and controller.main.isVisible(), 20
    ):
        print("Главное окно не открылось")
        controller.shutdown()
        return 1
    pump(app, 0.9)
    shot(app, controller.main, "04-chats.png")

    controller.main.open_conversation(fixtures.ALICE)
    pump(app, 0.7)
    shot(app, controller.main, "05-chat.png")

    composer = controller.main.chat.composer
    composer.set_text("Привет! Клиент на Python + Qt уже работает.")
    pump(app, 0.15)
    composer._send.click()
    pump(app, 1.3)
    shot(app, controller.main, "06-typing.png")

    pump(app, 2.2)
    shot(app, controller.main, "07-reply.png")

    controller.main.open_conversation(fixtures.NEWS)
    pump(app, 0.8)
    shot(app, controller.main, "08-channel.png")

    from mandarin.ui.main_window import SettingsDialog

    settings = SettingsDialog(controller.client, demo=True, parent=controller.main)
    settings.show()
    pump(app, 0.4)
    shot(app, settings, "09-settings.png")
    settings.close()

    pump(app, 0.2)
    controller.shutdown()
    print("Готово")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
