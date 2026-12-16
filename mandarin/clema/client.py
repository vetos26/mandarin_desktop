"""Асинхронный клиент CLEMA поверх QtWebSockets.

Клиент живёт в цикле событий Qt: WebSocket, таймауты, переподключение и
keepalive — всё на QTimer/QWebSocket, без сторонних зависимостей.

Сценарий соединения (см. https://mandarin.im/docs/clema/handshake/):

    открыть WebSocket → connection.hello → (auth.token | auth.refresh |
    auth.code + auth.phone) → ready

Все запросы сопоставляются с ответами по ``id``, события приходят без ``id``
и транслируются в сигналы Qt.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QAbstractSocket
from PySide6.QtWebSockets import QWebSocket

from . import protocol
from .models import Conversation, Message
from .protocol import Frame

log = logging.getLogger(__name__)

Callback = Callable[[Frame], None]

REQUEST_TIMEOUT_MS = 20_000
CONNECT_TIMEOUT_MS = 15_000
PING_INTERVAL_MS = 40_000

STATE_OFFLINE = "offline"
STATE_CONNECTING = "connecting"
STATE_HANDSHAKE = "handshake"
STATE_ONLINE = "online"
STATE_READY = "ready"
STATE_RECONNECTING = "reconnecting"
STATE_CLOSED = "closed"


@dataclass(slots=True)
class _Pending:
    callback: Callback | None
    timer: QTimer


class ClemaClient(QObject):
    """Клиент протокола CLEMA с сигналами для интерфейса."""

    # Состояние соединения
    state_changed = Signal(str)
    online_changed = Signal(bool)
    authorized = Signal(dict)
    unauthorized = Signal(str)
    error = Signal(str)
    notice = Signal(str)
    closing = Signal(str, str, dict)

    # Авторизация по коду
    tokens_changed = Signal(dict)
    code_sent = Signal(dict)
    code_updated = Signal(dict)

    # Данные
    conversations = Signal(list)
    conversation_created = Signal(dict)
    conversation_updated = Signal(dict)
    conversation_deleted = Signal(str)
    messages = Signal(str, list, bool)
    message_created = Signal(dict)
    message_edited = Signal(dict)
    message_deleted = Signal(dict)
    message_cleared = Signal(str, str)
    read_updated = Signal(dict)
    typing_changed = Signal(str, int, bool)
    presence = Signal(list)
    presence_one = Signal(dict)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._socket = QWebSocket()
        self._socket.setParent(self)

        self._socket.connected.connect(self._on_connected)
        self._socket.disconnected.connect(self._on_disconnected)
        self._socket.textMessageReceived.connect(self._on_text_message)
        self._socket.errorOccurred.connect(self._on_socket_error)
        self._socket.sslErrors.connect(self._on_ssl_errors)

        self._url = protocol.DEFAULT_SERVER_URL
        self._language = "ru-RU"
        self._ignore_ssl = False
        self._active = True

        self._state = STATE_OFFLINE
        self._manual_close = False
        self._hello_done = False
        self._authorized = False
        self._server_types: list[str] = []

        self._access_token = ""
        self._refresh_token = ""
        self._user_id: int | None = None
        self._session: dict[str, Any] = {}

        self._pending: dict[str, _Pending] = {}
        self._last_phone = ""

        self._stopped = False
        self._reconnect_attempt = 0
        self._reconnect_timer = QTimer(self)
        self._reconnect_timer.setSingleShot(True)
        self._reconnect_timer.timeout.connect(self._reconnect)

        self._connect_timer = QTimer(self)
        self._connect_timer.setSingleShot(True)
        self._connect_timer.timeout.connect(self._on_connect_timeout)

        self._ping_timer = QTimer(self)
        self._ping_timer.setInterval(PING_INTERVAL_MS)
        self._ping_timer.timeout.connect(self._send_ping)

    # ------------------------------------------------------------------
    # Свойства
    # ------------------------------------------------------------------
    @property
    def state(self) -> str:
        return self._state

    @property
    def is_ready(self) -> bool:
        return self._state == STATE_READY and self._authorized

    @property
    def is_online(self) -> bool:
        return self._state in (STATE_ONLINE, STATE_READY)

    @property
    def is_authorized(self) -> bool:
        return self._authorized

    @property
    def user_id(self) -> int | None:
        return self._user_id

    @property
    def session(self) -> dict[str, Any]:
        return dict(self._session)

    @property
    def server_url(self) -> str:
        return self._url

    @property
    def ignore_ssl(self) -> bool:
        return self._ignore_ssl

    @property
    def access_token(self) -> str:
        return self._access_token

    @property
    def refresh_token(self) -> str:
        return self._refresh_token

    @property
    def server_types(self) -> list[str]:
        return list(self._server_types)

    def has_tokens(self) -> bool:
        return bool(self._access_token or self._refresh_token)

    # ------------------------------------------------------------------
    # Настройка
    # ------------------------------------------------------------------
    def configure(
        self,
        server_url: str | None = None,
        *,
        language: str | None = None,
        ignore_ssl: bool | None = None,
    ) -> None:
        if server_url:
            self._url = server_url.strip()
        if language:
            self._language = language
        if ignore_ssl is not None:
            self._ignore_ssl = bool(ignore_ssl)

    def set_tokens(self, access_token: str, refresh_token: str = "") -> None:
        self._access_token = access_token or ""
        self._refresh_token = refresh_token or ""

    def set_user(
        self, user_id: int | None, session: dict[str, Any] | None = None
    ) -> None:
        self._user_id = user_id
        if session is not None:
            self._session = dict(session)

    # ------------------------------------------------------------------
    # Соединение
    # ------------------------------------------------------------------
    def connect_to_server(self, server_url: str | None = None) -> None:
        if server_url:
            self._url = server_url.strip()
        if not self._url:
            self.error.emit("Не указан адрес сервера.")
            return
        self._manual_close = False
        self._reconnect_timer.stop()
        self._set_state(STATE_CONNECTING)
        log.info("Подключение к %s", self._url)
        self._socket.abort()
        self._socket.open(QUrl(self._url))
        self._connect_timer.start(CONNECT_TIMEOUT_MS)

    def reconnect_now(self) -> None:
        self._reconnect_attempt = 0
        self._reconnect_timer.stop()
        self.connect_to_server()

    def stop(self) -> None:
        """Закрывает соединение по инициативе клиента (выход из приложения)."""
        if self._stopped:
            return
        self._stopped = True
        self._manual_close = True
        self._reconnect_timer.stop()
        self._connect_timer.stop()
        self._ping_timer.stop()
        self._fail_pending("offline", "Соединение закрыто")
        # Отключаем обработчики до удаления сокета: иначе Qt может доставить
        # отложенные сигналы уже освобождённому объекту Python.
        for signal, slot in (
            (self._socket.connected, self._on_connected),
            (self._socket.disconnected, self._on_disconnected),
            (self._socket.textMessageReceived, self._on_text_message),
            (self._socket.errorOccurred, self._on_socket_error),
            (self._socket.sslErrors, self._on_ssl_errors),
        ):
            with suppress(RuntimeError, TypeError):
                signal.disconnect(slot)
        self._socket.abort()
        self._socket.close()
        self._socket.deleteLater()
        self._set_state(STATE_CLOSED)

    def _set_state(self, state: str) -> None:
        if state == self._state:
            return
        self._state = state
        self.online_changed.emit(state in (STATE_ONLINE, STATE_READY))
        self.state_changed.emit(state)

    def _schedule_reconnect(self) -> None:
        if self._manual_close:
            return
        delay = min(30, 2 ** min(self._reconnect_attempt, 5))
        self._reconnect_attempt += 1
        log.info("Переподключение через %s с", delay)
        self._set_state(STATE_RECONNECTING)
        self._reconnect_timer.start(delay * 1000)

    def _reconnect(self) -> None:
        if self._manual_close:
            return
        self.connect_to_server()

    # ------------------------------------------------------------------
    # Транспорт
    # ------------------------------------------------------------------
    def _on_connected(self) -> None:
        self._connect_timer.stop()
        self._reconnect_attempt = 0
        self._hello_done = False
        self._set_state(STATE_HANDSHAKE)
        self._send_hello()

    def _on_disconnected(self) -> None:
        self._connect_timer.stop()
        self._ping_timer.stop()
        was_ready = self._authorized
        self._hello_done = False
        self._authorized = False
        self._fail_pending("offline", "Соединение закрыто")
        if self._manual_close:
            self._set_state(STATE_CLOSED)
            return
        if was_ready:
            self.notice.emit("Соединение потеряно, переподключаемся…")
        self._schedule_reconnect()

    def _on_connect_timeout(self) -> None:
        if self._socket.state() != QAbstractSocket.SocketState.ConnectedState:
            log.warning("Таймаут подключения")
            self._socket.abort()
            self.error.emit("Сервер не отвечает. Проверьте адрес и интернет.")
            self._schedule_reconnect()

    def _on_socket_error(self, _error: Any) -> None:
        text = self._socket.errorString() or "Ошибка соединения"
        log.warning("Ошибка WebSocket: %s", text)
        if self._state in (STATE_CONNECTING, STATE_HANDSHAKE):
            self.error.emit(f"Не удалось подключиться: {text}")
        self._connect_timer.stop()
        if (
            not self._manual_close
            and self._socket.state() != QAbstractSocket.SocketState.ConnectedState
        ):
            self._schedule_reconnect()

    def _on_ssl_errors(self, errors: list[Any]) -> None:
        parts = []
        for item in errors:
            error_string = getattr(item, "errorString", None)
            parts.append(error_string() if callable(error_string) else str(item))
        joined = "; ".join(parts)
        if self._ignore_ssl:
            log.warning("SSL-ошибки проигнорированы: %s", joined)
            self._socket.ignoreSslErrors()
            return
        self.error.emit(f"Ошибка сертификата сервера: {joined}")

    def _send_raw(self, payload: dict[str, Any]) -> bool:
        if self._socket.state() != QAbstractSocket.SocketState.ConnectedState:
            return False
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        return self._socket.sendTextMessage(text) > 0

    def _on_text_message(self, text: str) -> None:
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            log.warning("Некорректный JSON от сервера: %s", text[:200])
            return
        try:
            frame = Frame.parse(payload)
        except ValueError as exc:
            log.warning("Плохой кадр протокола: %s", exc)
            return

        if frame.id is not None and frame.id in self._pending:
            self._resolve(frame)
            return
        if frame.type == "connection.hello" and frame.is_response:
            self._on_hello(frame)
            return
        self._on_event(frame)

    def _resolve(self, frame: Frame) -> None:
        pending = self._pending.pop(frame.id or "", None)
        if pending is None:
            return
        pending.timer.stop()
        pending.timer.deleteLater()
        if pending.callback is not None:
            try:
                pending.callback(frame)
            except Exception:
                log.exception("Ошибка обработчика ответа %s", frame.type)

    def _fail_pending(self, code: str, message: str) -> None:
        failed = list(self._pending.items())
        self._pending.clear()
        frame = Frame(ok=False, error={"code": code, "message": message}, type="")
        for _request_id, pending in failed:
            pending.timer.stop()
            pending.timer.deleteLater()
            if pending.callback is not None:
                try:
                    pending.callback(frame)
                except Exception:
                    log.exception("Ошибка обработчика при обрыве соединения")

    # ------------------------------------------------------------------
    # Запросы
    # ------------------------------------------------------------------
    def request(
        self,
        type_: str,
        data: dict[str, Any] | None = None,
        callback: Callback | None = None,
        *,
        timeout_ms: int = REQUEST_TIMEOUT_MS,
    ) -> str | None:
        """Отправляет запрос. Возвращает id или None, если соединения нет."""
        request_id = protocol.new_request_id()
        payload = protocol.request(type_, data, request_id)

        if self._socket.state() != QAbstractSocket.SocketState.ConnectedState:
            if callback is not None:
                QTimer.singleShot(
                    0,
                    lambda: callback(
                        Frame(
                            type=type_,
                            ok=False,
                            error={"code": "offline", "message": "Нет соединения"},
                        )
                    ),
                )
            return None

        timer = QTimer(self)
        timer.setSingleShot(True)

        def on_timeout() -> None:
            pending = self._pending.pop(request_id, None)
            if pending is None:
                return
            pending.timer.deleteLater()
            if pending.callback is not None:
                pending.callback(
                    Frame(
                        type=type_,
                        ok=False,
                        error={"code": "timeout", "message": "Истекло время ожидания"},
                    )
                )

        timer.timeout.connect(on_timeout)
        timer.start(timeout_ms)
        self._pending[request_id] = _Pending(callback, timer)

        if not self._send_raw(payload):
            self._fail_pending("offline", "Не удалось отправить запрос")
        return request_id

    # ------------------------------------------------------------------
    # Рукопожатие и авторизация
    # ------------------------------------------------------------------
    def _send_hello(self) -> None:
        hello = {
            "type": "connection.hello",
            "data": {
                "client": protocol.client_info(self._language),
                "types": list(protocol.HELLO_TYPES),
                "active": self._active,
            },
        }
        if not self._send_raw(hello):
            self.error.emit("Не удалось отправить приветствие серверу.")
            self._schedule_reconnect()

    def _on_hello(self, frame: Frame) -> None:
        if not frame.ok:
            self.error.emit(frame.describe_error())
            self._socket.close()
            return
        self._hello_done = True
        self._server_types = [str(item) for item in frame.data.get("types", [])]
        self._set_state(STATE_ONLINE)
        self._ping_timer.start()
        self._authenticate_with_tokens()

    def _authenticate_with_tokens(self) -> None:
        if not self._access_token and not self._refresh_token:
            self._authorized = False
            self.unauthorized.emit("")
            return
        if self._access_token:
            self._auth_with_access_token()
        else:
            self._auth_with_refresh_token()

    def _auth_with_access_token(self) -> None:
        def done(frame: Frame) -> None:
            if frame.ok:
                self._apply_auth(frame.data)
                return
            if (
                frame.error_code
                in ("invalid_token", "session_expired", "not_authorized")
                and self._refresh_token
            ):
                self._auth_with_refresh_token()
                return
            self._access_token = ""
            self._authorized = False
            self.unauthorized.emit(frame.describe_error())

        self.request(
            "auth.token",
            {"access_token": self._access_token},
            done,
            timeout_ms=15_000,
        )

    def _auth_with_refresh_token(self) -> None:
        def done(frame: Frame) -> None:
            if not frame.ok:
                self._access_token = ""
                self._refresh_token = ""
                self._authorized = False
                self.tokens_changed.emit({})
                self.unauthorized.emit(frame.describe_error())
                return
            access = str(frame.data.get("access_token") or "")
            refresh = str(frame.data.get("refresh_token") or self._refresh_token)
            expires_in = frame.data.get("expires_in")
            if not access:
                self._authorized = False
                self.unauthorized.emit("Сервер не выдал токен доступа.")
                return
            self._access_token = access
            self._refresh_token = refresh
            self.tokens_changed.emit(
                {
                    "access_token": access,
                    "refresh_token": refresh,
                    "expires_in": expires_in,
                    "user_id": self._user_id,
                }
            )
            if self._hello_done:
                self._auth_with_access_token()
            else:
                self._authenticate_with_tokens()

        if not self._refresh_token:
            self.unauthorized.emit("Требуется вход по номеру телефона.")
            return
        self.request(
            "auth.refresh",
            {"refresh_token": self._refresh_token},
            done,
            timeout_ms=15_000,
        )

    def login_with_tokens(self, access_token: str, refresh_token: str = "") -> None:
        """Пробует войти сохранёнными токенами (используется при входе)."""
        self.set_tokens(access_token, refresh_token)
        if self._hello_done:
            self._authenticate_with_tokens()
        else:
            self.connect_to_server()

    def _apply_auth(self, data: dict[str, Any]) -> None:
        self._authorized = True
        user_id = data.get("user_id")
        if user_id is not None:
            try:
                self._user_id = int(user_id)
            except (TypeError, ValueError):
                self._user_id = None
        session = data.get("session")
        if isinstance(session, dict):
            self._session = session
        if data.get("access_token"):
            self._access_token = str(data["access_token"])
        if data.get("refresh_token"):
            self._refresh_token = str(data["refresh_token"])
        if data.get("access_token") or data.get("refresh_token"):
            self.tokens_changed.emit(
                {
                    "access_token": self._access_token,
                    "refresh_token": self._refresh_token,
                    "expires_in": data.get("expires_in"),
                    "user_id": self._user_id,
                }
            )
        self._set_state(STATE_READY)
        self.authorized.emit(data)

    def logout(self, forget: bool = True) -> None:
        """Выход: сообщаем серверу, забываем токены и закрываем соединение."""
        self._manual_close = True
        self._reconnect_timer.stop()
        self._ping_timer.stop()

        def finish(_frame: Frame | None = None) -> None:
            self._socket.abort()
            self._set_state(STATE_CLOSED)

        if self.is_ready:
            self.request("auth.logout", {}, finish, timeout_ms=5_000)
            QTimer.singleShot(5_500, finish)
        else:
            finish()
        if forget:
            self._access_token = ""
            self._refresh_token = ""
            self._user_id = None
            self._session = {}
            self._authorized = False
            self.tokens_changed.emit({})

    # ------------------------------------------------------------------
    # Авторизация по коду
    # ------------------------------------------------------------------
    def request_code(
        self,
        phone: str,
        callback: Callback | None = None,
        *,
        via: str | None = None,
        language: str | None = None,
    ) -> None:
        data: dict[str, Any] = {"phone": phone, "language": language or self._language}
        if via:
            data["via"] = via
        self._last_phone = phone

        def done(frame: Frame) -> None:
            if frame.ok:
                self.code_sent.emit(frame.data)
            if callback is not None:
                callback(frame)

        self.request("auth.code", data, done, timeout_ms=30_000)

    def resend_code(
        self, via: str | None = None, callback: Callback | None = None
    ) -> None:
        if not self._last_phone:
            if callback is not None:
                callback(
                    Frame(
                        ok=False,
                        error={"code": "invalid_state", "message": "Нет номера"},
                    )
                )
            return
        self.request_code(self._last_phone, callback, via=via)

    def submit_code(
        self,
        verification_id: str,
        code: str,
        callback: Callback | None = None,
    ) -> None:
        def done(frame: Frame) -> None:
            if frame.ok:
                self._apply_auth(frame.data)
            if callback is not None:
                callback(frame)

        self.request(
            "auth.phone",
            {"verification_id": verification_id, "code": code},
            done,
            timeout_ms=25_000,
        )

    def get_code_state(
        self, verification_id: str, callback: Callback | None = None
    ) -> None:
        self.request("code.get", {"verification_id": verification_id}, callback)

    # ------------------------------------------------------------------
    # Беседы и сообщения
    # ------------------------------------------------------------------
    def list_conversations(self, callback: Callback | None = None) -> None:
        def done(frame: Frame) -> None:
            if frame.ok:
                items = frame.data.get("conversations")
                parsed = [
                    Conversation.from_dict(item)
                    for item in (items if isinstance(items, list) else [])
                    if isinstance(item, dict)
                ]
                self.conversations.emit(parsed)
            if callback is not None:
                callback(frame)

        self.request("conversation.list", None, done)

    def get_conversation(
        self,
        *,
        conversation_id: str | None = None,
        user_id: int | None = None,
        callback: Callback | None = None,
    ) -> None:
        data: dict[str, Any] = {}
        if conversation_id:
            data["conversation_id"] = conversation_id
        elif user_id is not None:
            data["user_id"] = user_id
        self.request("conversation.get", data, callback)

    def load_messages(
        self,
        conversation_id: str,
        *,
        before: str | None = None,
        after: str | None = None,
        limit: int = 50,
        callback: Callback | None = None,
    ) -> None:
        data: dict[str, Any] = {"conversation_id": conversation_id, "limit": limit}
        if before:
            data["before"] = str(before)
        if after:
            data["after"] = str(after)

        def done(frame: Frame) -> None:
            if frame.ok:
                raw_messages = frame.data.get("messages")
                messages = [
                    Message.from_dict(item)
                    for item in (raw_messages if isinstance(raw_messages, list) else [])
                    if isinstance(item, dict)
                ]
                self.messages.emit(
                    conversation_id, messages, bool(frame.data.get("has_more"))
                )
            if callback is not None:
                callback(frame)

        self.request("message.list", data, done)

    def send_text(
        self,
        conversation_id: str,
        text: str,
        *,
        reply_to: str | None = None,
        callback: Callback | None = None,
    ) -> str:
        operation_id = protocol.new_operation_id()
        data: dict[str, Any] = {
            "operation_id": operation_id,
            "conversation_id": conversation_id,
            "kind": "text",
            "payload": {"text": text},
        }
        if reply_to:
            data["reply_to"] = reply_to

        def done(frame: Frame) -> None:
            message = frame.data.get("message")
            if frame.ok and isinstance(message, dict):
                self.message_created.emit(message)
            if callback is not None:
                callback(frame)

        self.request("message.send", data, done, timeout_ms=30_000)
        return operation_id

    def mark_read(self, msg_id: str, callback: Callback | None = None) -> None:
        if not msg_id or msg_id == "0":
            return
        data = {"operation_id": protocol.new_operation_id(), "through": str(msg_id)}
        self.request("read.set", data, callback)

    def set_typing(self, conversation_id: str, typing: bool = True) -> None:
        self.request(
            "typing.set",
            {"conversation_id": conversation_id, "typing": bool(typing)},
        )

    def set_activity(self, active: bool) -> None:
        self._active = bool(active)
        if self.is_ready:
            self.request("activity.set", {"active": bool(active)})

    def get_presence(
        self, user_id: int | None = None, callback: Callback | None = None
    ) -> None:
        data = {"user_id": user_id} if user_id is not None else None

        def done(frame: Frame) -> None:
            if frame.ok:
                statuses = frame.data.get("statuses")
                if isinstance(statuses, list):
                    self.presence.emit(
                        [item for item in statuses if isinstance(item, dict)]
                    )
            if callback is not None:
                callback(frame)

        self.request("presence.get", data, done)

    def _send_ping(self) -> None:
        """Application-level keepalive без ожидания ответа (сервер отвечает pong)."""
        if self.is_online:
            self._send_raw({"type": "connection.ping"})

    # ------------------------------------------------------------------
    # События
    # ------------------------------------------------------------------
    def _on_event(self, frame: Frame) -> None:
        type_ = frame.type
        data = frame.data

        if type_ == "connection.closing":
            reason = str(data.get("reason") or "")
            message = str(data.get("message") or "")
            update = data.get("update") if isinstance(data.get("update"), dict) else {}
            self.closing.emit(reason, message, update)
            if reason == "client_outdated":
                self._manual_close = True
                self._set_state(STATE_CLOSED)
            return

        if type_ in (
            "presence.online",
            "presence.offline",
            "presence.updated",
            "presence.self",
        ):
            self.presence_one.emit(data)
            return

        if type_ == "message.created":
            message = data.get("message")
            if isinstance(message, dict):
                self.message_created.emit(message)
            return

        if type_ == "message.edited":
            message = data.get("message")
            if isinstance(message, dict):
                self.message_edited.emit(message)
            return

        if type_ == "message.reacted":
            message = data.get("message")
            if isinstance(message, dict):
                self.message_edited.emit(message)
            return

        if type_ == "message.deleted":
            delete = dict(data)
            if frame.conversation_id and "conversation_id" not in delete:
                delete["conversation_id"] = frame.conversation_id
            self.message_deleted.emit(delete)
            return

        if type_ == "message.cleared":
            conversation_id = str(
                data.get("conversation_id") or frame.conversation_id or ""
            )
            self.message_cleared.emit(conversation_id, str(data.get("through") or ""))
            return

        if type_ in ("conversation.created", "conversation.updated"):
            raw = (
                data.get("conversation")
                if isinstance(data.get("conversation"), dict)
                else data
            )
            if isinstance(raw, dict) and raw.get("conversation_id"):
                if type_ == "conversation.created":
                    self.conversation_created.emit(raw)
                else:
                    self.conversation_updated.emit(raw)
            return

        if type_ == "conversation.deleted":
            conversation_id = data.get("conversation_id") or frame.conversation_id
            if not conversation_id:
                conversation = data.get("conversation")
                if isinstance(conversation, dict):
                    conversation_id = conversation.get("conversation_id")
            if conversation_id:
                self.conversation_deleted.emit(str(conversation_id))
            return

        if type_ == "read.updated":
            self.read_updated.emit(data)
            return

        if type_ == "typing.changed":
            conversation_id = str(
                data.get("conversation_id") or frame.conversation_id or ""
            )
            user_id = data.get("user_id")
            typing = data.get("typing")
            if typing is None:
                typing = bool(data.get("until") or data.get("active"))
            try:
                user_int = int(user_id) if user_id is not None else 0
            except (TypeError, ValueError):
                user_int = 0
            if conversation_id:
                self.typing_changed.emit(conversation_id, user_int, bool(typing))
            return

        if type_ == "code.updated":
            self.code_updated.emit(data)
            return

        if type_ == "qr.accepted":
            self._apply_auth(dict(data))
            return

        if type_ == "session.revoked":
            if data.get("current") or data.get("session_id") == self._session.get(
                "session_id"
            ):
                self._manual_close = True
                self._authorized = False
                self.unauthorized.emit("Сессия завершена на другом устройстве.")
            return

        if type_ == "connection.pong":
            return

        if type_ in ("announcement.updated", "announcement.removed"):
            text = data.get("text") or data.get("message")
            if text:
                self.notice.emit(str(text))
            return

        log.debug("Необработанное событие %s", type_)
