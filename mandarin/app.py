"""Сборка приложения: сплэш → вход → главное окно и связывание слоёв."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from contextlib import suppress
from typing import Any

from PySide6.QtCore import QByteArray, QObject, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from mandarin import APP_NAME, __version__, config, theme
from mandarin.clema import ClemaClient
from mandarin.clema.protocol import DEFAULT_SERVER_URL, describe_closing
from mandarin.demo import DemoServer
from mandarin.state import ChatStore
from mandarin.ui import icons
from mandarin.ui.login_view import LoginView
from mandarin.ui.main_window import MainWindow
from mandarin.ui.splash import SplashScreen

log = logging.getLogger(__name__)

MIN_SPLASH_SECONDS = 1.6
STARTUP_TIMEOUT_SECONDS = 9.0


class Application(QObject):
    """Контроллер: держит окна, клиент и хранилище вместе."""

    def __init__(
        self,
        app: QApplication,
        *,
        demo: bool = False,
        server_url: str | None = None,
        language: str = "ru-RU",
    ) -> None:
        super().__init__()
        self.app = app
        self._demo = demo
        self._language = language

        self.settings = config.load_config()
        self.store = ChatStore(self)
        self.client = ClemaClient(self)
        self.client.configure(
            server_url=server_url
            or self.settings.get("server_url")
            or DEFAULT_SERVER_URL,
            language=language,
            ignore_ssl=bool(self.settings.get("ignore_ssl")),
        )

        self.demo_server: DemoServer | None = None
        self.splash = SplashScreen()
        self.login: LoginView | None = None
        self.main: MainWindow | None = None

        self._splash_started = time.monotonic()
        self._splash_done = False
        self._startup_finished = False
        self._last_error = ""
        self._phone = ""
        self._verification_id = ""

        self._wire_client()

    # ------------------------------------------------------------------
    # Запуск
    # ------------------------------------------------------------------
    def start(self) -> None:
        self.splash.show()
        self.splash.set_status("Подготовка интерфейса…")
        self.app.setWindowIcon(icons.app_icon())
        QTimer.singleShot(120, self._bootstrap)
        QTimer.singleShot(int(STARTUP_TIMEOUT_SECONDS * 1000), self._on_startup_timeout)

    def _bootstrap(self) -> None:
        self.splash.set_progress(0.3)
        if self._demo:
            self.splash.set_status("Запуск демо-сервера…")
            self.demo_server = DemoServer(self)
            url = self.demo_server.start(8765)
            self.client.configure(server_url=url)
            self.splash.set_progress(0.5)

        auth = config.auth_from_config(self.settings)
        if not self._demo and (auth.get("access_token") or auth.get("refresh_token")):
            self.client.set_tokens(
                str(auth.get("access_token") or ""),
                str(auth.get("refresh_token") or ""),
            )
            user_id = auth.get("user_id")
            if user_id is not None:
                with suppress(TypeError, ValueError):
                    self.client.set_user(int(user_id))
            self.splash.set_status("Проверка сохранённой сессии…")
        else:
            self.splash.set_status("Подключение к серверу…")

        self.client.connect_to_server()

    def _on_startup_timeout(self) -> None:
        if self._splash_done or self._startup_finished:
            return
        log.warning("Старт занял слишком много времени — показываем экран входа")
        message = (
            "Нет связи с сервером. Проверьте адрес в настройках."
            if not self._last_error
            else self._last_error
        )
        self._finish_splash(lambda: self._show_login(message))

    def _finish_splash(self, callback) -> None:
        elapsed = time.monotonic() - self._splash_started
        delay_ms = int(max(0.0, MIN_SPLASH_SECONDS - elapsed) * 1000)
        self.splash.set_progress(1.0)

        def run() -> None:
            if self._splash_done:
                callback()
                return
            self._splash_done = True
            self.splash.finish(callback)

        QTimer.singleShot(delay_ms, run)

    # ------------------------------------------------------------------
    # Связывание протокола и хранилища
    # ------------------------------------------------------------------
    def _wire_client(self) -> None:
        client = self.client
        store = self.store

        client.state_changed.connect(self._on_state_changed)
        client.authorized.connect(self._on_authorized)
        client.unauthorized.connect(self._on_unauthorized)
        client.error.connect(self._on_error)
        client.notice.connect(self._on_notice)
        client.closing.connect(self._on_closing)
        client.code_sent.connect(self._on_code_sent)
        client.code_updated.connect(self._on_code_updated)
        client.tokens_changed.connect(self._on_tokens_changed)

        client.conversations.connect(store.set_conversations)
        client.conversation_created.connect(store.upsert_conversation)
        client.conversation_updated.connect(store.upsert_conversation)
        client.conversation_deleted.connect(store.remove_conversation)
        client.message_created.connect(store.add_message)
        client.message_edited.connect(store.update_message)
        client.message_deleted.connect(store.delete_message)
        client.message_cleared.connect(store.clear_messages)
        client.read_updated.connect(store.apply_read_update)
        client.typing_changed.connect(store.set_typing)
        client.presence.connect(store.set_presence)
        client.presence_one.connect(store.update_presence)

    # ------------------------------------------------------------------
    # Состояние соединения
    # ------------------------------------------------------------------
    def _on_state_changed(self, state: str) -> None:
        from mandarin.clema.client import (
            STATE_CLOSED,
            STATE_CONNECTING,
            STATE_HANDSHAKE,
            STATE_ONLINE,
            STATE_READY,
            STATE_RECONNECTING,
        )

        statuses = {
            STATE_CONNECTING: ("Подключение к серверу…", 0.45),
            STATE_HANDSHAKE: ("Рукопожатие CLEMA…", 0.6),
            STATE_ONLINE: ("Проверка сессии…", 0.75),
            STATE_READY: ("Готово", 1.0),
            STATE_RECONNECTING: ("Переподключение…", 0.6),
            STATE_CLOSED: ("Соединение закрыто", 1.0),
        }
        if state in statuses and not self._splash_done:
            text, progress = statuses[state]
            self.splash.set_status(text)
            if progress < 1.0:
                self.splash.set_progress(progress)

    def _on_authorized(self, data: dict[str, Any]) -> None:
        self._startup_finished = True
        user_id = data.get("user_id") or self.client.user_id
        parsed_id: int | None = None
        if user_id is not None:
            try:
                parsed_id = int(user_id)
            except (TypeError, ValueError):
                parsed_id = None
        self.store.set_self(parsed_id)
        self._verification_id = ""

        if not self._demo and parsed_id is not None:
            self.settings = config.load_config()
            self.settings["auth"] = {
                "access_token": self.client.access_token,
                "refresh_token": self.client.refresh_token,
                "user_id": parsed_id,
            }
            config.save_config(self.settings)

        if self.login is not None:
            self.login.hide()
        self._finish_splash(self._show_main)

    def _on_unauthorized(self, reason: str) -> None:
        if self.main is not None and self.main.isVisible():
            self._handle_session_lost(reason)
            return
        if self._splash_done:
            self._show_login(reason)
            return
        self._finish_splash(lambda: self._show_login(reason))

    def _handle_session_lost(self, reason: str) -> None:
        log.info("Сессия завершена: %s", reason)
        self.store.reset()
        if self.main is not None:
            self.main.hide()
        config.clear_auth()
        message = reason or "Требуется вход в аккаунт."
        self._show_login(message)

    def _on_error(self, text: str) -> None:
        log.warning("Ошибка клиента: %s", text)
        self._last_error = text
        if not self._splash_done:
            self.splash.set_status(text)
            return
        if self.main is not None and self.main.isVisible():
            self.main.chat.flash_notice(text, error=True)
        elif self.login is not None and self.login.isVisible():
            self.login.set_busy(False)
            self.login.show_error(text)

    def _on_notice(self, text: str) -> None:
        if self.main is not None and self.main.isVisible():
            self.main.chat.flash_notice(text)

    def _on_closing(self, reason: str, message: str, update: dict[str, Any]) -> None:
        text = describe_closing(reason, message)
        log.info("Сервер закрывает соединение: %s (%s)", reason, message)
        if reason == "client_outdated":
            url = update.get("url") if isinstance(update, dict) else None
            if url:
                text += f"\nОбновление: {url}"
            self._show_login(text)
            return
        if self.main is not None and self.main.isVisible():
            self.main.chat.show_banner(text)

    # ------------------------------------------------------------------
    # Авторизация по коду
    # ------------------------------------------------------------------
    def _on_code_sent(self, data: dict[str, Any]) -> None:
        self._verification_id = str(data.get("verification_id") or "")
        if self.login is None:
            return
        self.login.set_busy(False)
        self.login.show_code_step(data, self._phone)

    def _on_code_updated(self, data: dict[str, Any]) -> None:
        if self.login is not None and self.login.isVisible():
            self.login.update_code_state(data)

    def _on_tokens_changed(self, tokens: dict[str, Any]) -> None:
        if self._demo:
            return
        if tokens.get("access_token"):
            config.save_auth(
                str(tokens.get("access_token") or ""),
                str(tokens.get("refresh_token") or ""),
                self.client.user_id,
            )
        else:
            config.clear_auth()

    # ------------------------------------------------------------------
    # Окна
    # ------------------------------------------------------------------
    def _ensure_login(self) -> LoginView:
        if self.login is None:
            login = LoginView()
            login.request_code.connect(self._request_code)
            login.submit_code.connect(self._submit_code)
            login.resend_requested.connect(self._resend_code)
            login.change_server_requested.connect(self._change_server)
            self.login = login
        self.login.set_demo(self._demo)
        self.login.set_server(self.client.server_url)
        self.login.set_busy(False)
        return self.login

    def _show_login(self, message: str = "") -> None:
        login = self._ensure_login()
        if self.main is not None:
            self.main.hide()
        login.show()
        login.raise_()
        login.activateWindow()
        if message:
            login.show_error(message)

    def _request_code(self, phone: str) -> None:
        self._phone = phone

        def done(frame: Any) -> None:
            if not frame.ok and self.login is not None:
                self.login.show_error(frame.describe_error())

        self.client.request_code(phone, done)

    def _submit_code(self, code: str) -> None:
        if not self._verification_id:
            if self.login is not None:
                self.login.show_error("Сначала запросите код.")
            return

        def done(frame: Any) -> None:
            if not frame.ok and self.login is not None:
                self.login.show_error(frame.describe_error())

        self.client.submit_code(self._verification_id, code, done)

    def _resend_code(self) -> None:
        via = self.login.next_via() if self.login is not None else None

        def done(frame: Any) -> None:
            if self.login is not None:
                self.login.set_busy(False)
                if not frame.ok:
                    self.login.show_error(frame.describe_error())

        self.client.resend_code(via, done)

    def _change_server(self) -> None:
        parent = self.login or self.splash
        url, accepted = QInputDialog.getText(
            parent,
            "Адрес сервера",
            "WebSocket-адрес (wss://host/ws):",
            text=self.client.server_url,
        )
        url = (url or "").strip()
        if not accepted or not url:
            return
        if not url.startswith(("ws://", "wss://")):
            QMessageBox.warning(
                parent, "Адрес сервера", "Адрес должен начинаться с ws:// или wss://"
            )
            return
        self.settings = config.load_config()
        self.settings["server_url"] = url
        config.save_config(self.settings)
        self.client.configure(server_url=url)
        if self.login is not None:
            self.login.set_server(url)
            self.login.clear_errors()
        self.client.reconnect_now()

    def _show_main(self) -> None:
        if self.main is None:
            self.main = MainWindow(self.client, self.store, demo=self._demo)
            self.main.logged_out.connect(self._on_logged_out)
            self.main.closed.connect(self._on_main_closed)
            geometry = self.settings.get("window", {}).get("geometry")
            if isinstance(geometry, str) and geometry:
                try:
                    self.main.restoreGeometry(
                        QByteArray.fromBase64(geometry.encode("ascii"))
                    )
                except Exception:
                    log.debug("Не удалось восстановить геометрию окна", exc_info=True)
        if self.login is not None:
            self.login.hide()
        self.main.show()
        self.main.raise_()
        self.main.activateWindow()
        self._refresh_account()

    def _refresh_account(self) -> None:
        def conversations_done(frame: Any) -> None:
            if not frame.ok or self.main is None:
                return
            if self.main is not None and self.main.current_conversation_id is None:
                conversations = self.store.sorted_conversations()
                if conversations:
                    self.main.open_conversation(conversations[0].conversation_id)

        self.client.list_conversations(conversations_done)
        self.client.get_presence()

        def profile_done(frame: Any) -> None:
            if frame.ok:
                self.store.set_self_profile(frame.data)

        if self.client.user_id:
            self.client.request(
                "profile.get", {"user_id": self.client.user_id}, profile_done
            )

    def _on_logged_out(self) -> None:
        self.settings = config.load_config()
        self._verification_id = ""
        self._show_login()

    def _on_main_closed(self) -> None:
        if self.main is not None:
            geometry = bytes(self.main.saveGeometry().toBase64()).decode("ascii")
            self.settings = config.load_config()
            self.settings["window"] = {"geometry": geometry}
            config.save_config(self.settings)
        self.client.stop()
        self.app.quit()

    # ------------------------------------------------------------------
    def shutdown(self) -> None:
        if self.demo_server is not None:
            self.demo_server.stop()
        self.client.stop()


# ----------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mandarin-desktop",
        description="Mandarin Desktop — клиент Mandarin на протоколе CLEMA 2.0",
    )
    parser.add_argument(
        "--demo", action="store_true", help="запустить локальный демо-сервер"
    )
    parser.add_argument(
        "--server",
        default=None,
        help="WebSocket-адрес сервера, например wss://mandarin.im/ws",
    )
    parser.add_argument(
        "--language", default="ru-RU", help="язык интерфейса и сессии (BCP 47)"
    )
    parser.add_argument("--verbose", action="store_true", help="подробный лог")
    parser.add_argument(
        "--version", action="version", version=f"Mandarin Desktop {__version__}"
    )
    return parser


def run(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv[1:] if argv else sys.argv[1:])
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s  %(levelname)-7s %(name)s: %(message)s",
    )

    QGuiApplication.setApplicationName(APP_NAME)
    QGuiApplication.setOrganizationName("Mandarin")
    QGuiApplication.setApplicationVersion(__version__)
    QGuiApplication.setDesktopFileName("mandarin-desktop")

    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName("Mandarin")
    app.setQuitOnLastWindowClosed(False)
    theme.apply_theme(app)

    controller = Application(
        app,
        demo=args.demo,
        server_url=args.server,
        language=args.language,
    )
    app.setWindowIcon(icons.app_icon())
    controller.start()

    # Возможность прервать приложение из терминала
    ticker = QTimer()
    ticker.start(400)
    ticker.timeout.connect(lambda: None)

    try:
        exit_code = app.exec()
    finally:
        controller.shutdown()
        ticker.stop()
    return int(exit_code)


if __name__ == "__main__":
    raise SystemExit(run(sys.argv))
