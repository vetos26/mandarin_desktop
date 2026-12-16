"""Локальный демонстрационный сервер CLEMA (QtWebSockets).

Запускается флагом ``--demo`` и позволяет посмотреть интерфейс без реального
аккаунта: вход по любому номеру, код ``1234``, готовые чаты и автоответы.
Сервер реализует только тот срез протокола, который нужен клиенту.
"""

from __future__ import annotations

import json
import logging
from contextlib import suppress
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QAbstractSocket, QHostAddress
from PySide6.QtWebSockets import QWebSocket, QWebSocketServer

from mandarin.clema import protocol
from mandarin.demo import fixtures

log = logging.getLogger(__name__)


class DemoServer(QObject):
    """Мини-сервер CLEMA для демонстрации и тестов."""

    started = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._server = QWebSocketServer(
            "Mandarin Demo", QWebSocketServer.SslMode.NonSecureMode, self
        )
        self._clients: list[QWebSocket] = []
        self._verifications: dict[int, dict[str, Any]] = {}
        self._messages = fixtures.build_messages()
        self._conversations = fixtures.build_conversations(self._messages)
        self._next_id = 7000
        self._port = 0

    # ------------------------------------------------------------------
    @property
    def port(self) -> int:
        return self._port

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self._port}/ws"

    def start(self, port: int = 8765) -> str:
        if not self._server.listen(
            QHostAddress(QHostAddress.SpecialAddress.LocalHost), port
        ):
            log.warning("Порт %s занят, слушаю свободный", port)
            self._server.listen(QHostAddress(QHostAddress.SpecialAddress.LocalHost), 0)
        self._port = self._server.serverPort()
        self._server.newConnection.connect(self._on_new_connection)
        log.info("Демо-сервер: %s", self.url)
        self.started.emit(self.url)
        return self.url

    def stop(self) -> None:
        with suppress(RuntimeError, TypeError):
            self._server.newConnection.disconnect(self._on_new_connection)
        for client in list(self._clients):
            self._forget(client)
        self._clients.clear()
        self._server.close()
        self._server.deleteLater()

    # ------------------------------------------------------------------
    def _on_new_connection(self) -> None:
        socket = self._server.nextPendingConnection()
        if socket is None:
            return
        self._clients.append(socket)
        socket.textMessageReceived.connect(
            lambda text, s=socket: self._on_text(s, text)
        )
        socket.disconnected.connect(lambda s=socket: self._forget(s))

    def _forget(self, socket: QWebSocket) -> None:
        if socket in self._clients:
            self._clients.remove(socket)
        for signal in (socket.textMessageReceived, socket.disconnected):
            with suppress(RuntimeError, TypeError):
                signal.disconnect()
        socket.abort()
        socket.deleteLater()

    def _broadcast(
        self, payload: dict[str, Any], *, exclude: QWebSocket | None = None
    ) -> None:
        text = json.dumps(payload, ensure_ascii=False)
        for client in list(self._clients):
            if client is exclude:
                continue
            try:
                client.sendTextMessage(text)
            except RuntimeError:
                self._forget(client)

    def _send(self, socket: QWebSocket, payload: dict[str, Any]) -> None:
        if socket.state() != QAbstractSocket.SocketState.ConnectedState:
            return
        with suppress(RuntimeError):
            socket.sendTextMessage(json.dumps(payload, ensure_ascii=False))

    def _reply(
        self,
        socket: QWebSocket,
        request_id: str | None,
        type_: str,
        data: dict[str, Any] | None = None,
        *,
        seq: str | None = None,
        conversation_id: str | None = None,
    ) -> None:
        payload: dict[str, Any] = {"type": type_}
        if request_id:
            payload["id"] = request_id
        if conversation_id:
            payload["conversation_id"] = conversation_id
        if seq is not None:
            payload["seq"] = seq
        payload["ok"] = True
        if data is not None:
            payload["data"] = data
        self._send(socket, payload)

    def _fail(
        self,
        socket: QWebSocket,
        request_id: str | None,
        type_: str,
        code: str,
        message: str,
    ) -> None:
        payload: dict[str, Any] = {
            "type": type_,
            "ok": False,
            "error": {"code": code, "message": message},
        }
        if request_id:
            payload["id"] = request_id
        self._send(socket, payload)

    # ------------------------------------------------------------------
    def _on_text(self, socket: QWebSocket, text: str) -> None:
        try:
            frame = json.loads(text)
        except json.JSONDecodeError:
            return
        if not isinstance(frame, dict):
            return
        type_ = str(frame.get("type") or "")
        data = frame.get("data") if isinstance(frame.get("data"), dict) else {}
        request_id = frame.get("id")
        handler = getattr(self, "_h_" + type_.replace(".", "_"), None)
        if handler is None:
            log.debug("Демо-сервер: неизвестный тип %s", type_)
            if request_id:
                self._fail(
                    socket, str(request_id), type_, "not_supported", "Не поддерживается"
                )
            return
        try:
            handler(socket, str(request_id) if request_id else None, data)
        except Exception:
            log.exception("Демо-сервер: ошибка обработки %s", type_)
            if request_id:
                self._fail(
                    socket,
                    str(request_id),
                    type_,
                    "internal_error",
                    "Внутренняя ошибка",
                )

    # ------------------------------------------------------------------
    # Служебные команды
    # ------------------------------------------------------------------
    def _h_connection_hello(
        self, socket: QWebSocket, _rid: str | None, _data: dict[str, Any]
    ) -> None:
        self._send(
            socket,
            {
                "type": "connection.hello",
                "ok": True,
                "data": {"types": list(protocol.HELLO_TYPES)},
            },
        )

    def _h_connection_ping(
        self, socket: QWebSocket, rid: str | None, _data: dict[str, Any]
    ) -> None:
        payload: dict[str, Any] = {"type": "connection.pong"}
        if rid:
            payload["id"] = rid
        self._send(socket, payload)

    def _h_connection_close(
        self, socket: QWebSocket, rid: str | None, _data: dict[str, Any]
    ) -> None:
        self._reply(socket, rid, "connection.close")
        QTimer.singleShot(80, socket.close)

    def _h_activity_set(
        self, socket: QWebSocket, rid: str | None, _data: dict[str, Any]
    ) -> None:
        self._reply(socket, rid, "activity.set")

    # ------------------------------------------------------------------
    # Авторизация
    # ------------------------------------------------------------------
    def _h_auth_code(
        self, socket: QWebSocket, rid: str | None, data: dict[str, Any]
    ) -> None:
        phone = str(data.get("phone") or "")
        verification = {
            "verification_id": "demo-verification",
            "code_length": len(fixtures.DEMO_CODE),
            "expires_in": 300,
            "resend_in": 20,
            "sent_to": "fixed",
            "to": phone,
            "state": "delivered",
            "next": "fixed",
        }
        self._verifications[id(socket)] = verification
        self._reply(socket, rid, "auth.code", verification)

    def _h_code_get(
        self, socket: QWebSocket, rid: str | None, _data: dict[str, Any]
    ) -> None:
        verification = self._verifications.get(id(socket))
        if verification is None:
            self._fail(
                socket, rid, "code.get", "verification_expired", "Код не запрошен"
            )
            return
        self._reply(socket, rid, "code.get", verification)

    def _h_auth_phone(
        self, socket: QWebSocket, rid: str | None, data: dict[str, Any]
    ) -> None:
        code = str(data.get("code") or "")
        if code != fixtures.DEMO_CODE:
            self._fail(socket, rid, "auth.phone", "invalid_code", "Неверный код")
            return
        self._reply(socket, rid, "auth.phone", self._auth_payload())

    def _auth_payload(self) -> dict[str, Any]:
        return {
            "user_id": fixtures.SELF_ID,
            "access_token": fixtures.DEMO_ACCESS_TOKEN,
            "refresh_token": fixtures.DEMO_REFRESH_TOKEN,
            "expires_in": 3600,
            "created": False,
            "session": {
                "session_id": "demo-session",
                "client": protocol.client_info("ru-RU"),
                "created_at": fixtures._ago(minutes=1),
                "last_active_at": fixtures._ago(minutes=1),
                "expires_at": fixtures._ago(days=-30),
                "current": True,
                "online": True,
                "push": False,
            },
        }

    def _h_auth_token(
        self, socket: QWebSocket, rid: str | None, data: dict[str, Any]
    ) -> None:
        token = str(data.get("access_token") or "")
        if token != fixtures.DEMO_ACCESS_TOKEN:
            self._fail(
                socket, rid, "auth.token", "invalid_token", "Токен недействителен"
            )
            return
        self._reply(
            socket, rid, "auth.token", {"session": self._auth_payload()["session"]}
        )

    def _h_auth_refresh(
        self, socket: QWebSocket, rid: str | None, data: dict[str, Any]
    ) -> None:
        if str(data.get("refresh_token") or "") != fixtures.DEMO_REFRESH_TOKEN:
            self._fail(
                socket, rid, "auth.refresh", "invalid_token", "Токен недействителен"
            )
            return
        self._reply(
            socket,
            rid,
            "auth.refresh",
            {
                "access_token": fixtures.DEMO_ACCESS_TOKEN,
                "refresh_token": fixtures.DEMO_REFRESH_TOKEN,
                "expires_in": 3600,
            },
        )

    def _h_auth_logout(
        self, socket: QWebSocket, rid: str | None, _data: dict[str, Any]
    ) -> None:
        self._reply(socket, rid, "auth.logout")

    def _h_session_list(
        self, socket: QWebSocket, rid: str | None, _data: dict[str, Any]
    ) -> None:
        self._reply(
            socket, rid, "session.list", {"sessions": [self._auth_payload()["session"]]}
        )

    # ------------------------------------------------------------------
    # Беседы
    # ------------------------------------------------------------------
    def _conversation(self, conversation_id: str) -> dict[str, Any] | None:
        for item in self._conversations:
            if item["conversation_id"] == conversation_id:
                return item
        return None

    def _h_conversation_list(
        self, socket: QWebSocket, rid: str | None, _data: dict[str, Any]
    ) -> None:
        self._reply(
            socket, rid, "conversation.list", {"conversations": self._conversations}
        )

    def _h_conversation_get(
        self, socket: QWebSocket, rid: str | None, data: dict[str, Any]
    ) -> None:
        conversation_id = data.get("conversation_id")
        if conversation_id:
            conversation = self._conversation(str(conversation_id))
        else:
            user_id = data.get("user_id")
            conversation = None
            for item in self._conversations:
                if (
                    item["kind"] == "direct"
                    and item["shared"].get("peer_id") == user_id
                ):
                    conversation = item
                    break
            if conversation is None and user_id:
                conversation = fixtures._conversation(
                    f"direct:{fixtures.SELF_ID}:{user_id}",
                    "direct",
                    f"Пользователь {user_id}",
                    peer_id=int(user_id),
                )
                self._conversations.append(conversation)
                self._messages[conversation["conversation_id"]] = []
        if conversation is None:
            self._fail(
                socket, rid, "conversation.get", "not_found", "Беседа не найдена"
            )
            return
        self._reply(socket, rid, "conversation.get", {"conversation": conversation})

    # ------------------------------------------------------------------
    # Сообщения
    # ------------------------------------------------------------------
    def _h_message_list(
        self, socket: QWebSocket, rid: str | None, data: dict[str, Any]
    ) -> None:
        conversation_id = str(data.get("conversation_id") or "")
        conversation = self._conversation(conversation_id)
        if conversation is None:
            self._fail(socket, rid, "message.list", "not_found", "Беседа не найдена")
            return
        limit = int(data.get("limit") or 50)
        messages = list(self._messages.get(conversation_id, []))
        before = data.get("before")
        after = data.get("after")
        has_more = False
        if before:
            before_id = int(before)
            older = [item for item in messages if int(item["msg_id"]) < before_id]
            has_more = len(older) > limit
            messages = older[-limit:]
        elif after:
            after_id = int(after)
            newer = [item for item in messages if int(item["msg_id"]) > after_id]
            has_more = len(newer) > limit
            messages = newer[:limit]
        else:
            has_more = len(messages) > limit
            messages = messages[-limit:]
        self._reply(
            socket,
            rid,
            "message.list",
            {
                "conversation_id": conversation_id,
                "has_more": has_more,
                "messages": messages,
            },
        )

    def _h_message_send(
        self, socket: QWebSocket, rid: str | None, data: dict[str, Any]
    ) -> None:
        conversation_id = str(data.get("conversation_id") or "")
        conversation = self._conversation(conversation_id)
        if conversation is None:
            self._fail(socket, rid, "message.send", "not_found", "Беседа не найдена")
            return
        kind = str(data.get("kind") or "text")
        payload = data.get("payload") if isinstance(data.get("payload"), dict) else {}
        text = str(payload.get("text") or "")
        if kind != "text" or not text.strip():
            self._fail(
                socket, rid, "message.send", "invalid_format", "Пустое сообщение"
            )
            return
        self._next_id += 1
        message = {
            "msg_id": str(self._next_id),
            "conversation_id": conversation_id,
            "from": fixtures.SELF_ID,
            "kind": "text",
            "payload": {"text": text},
            "time": fixtures._ago(minutes=0),
            "revision": 1,
            "reactions": [],
        }
        self._messages.setdefault(conversation_id, []).append(message)
        conversation["last_message"] = message
        conversation["shared"]["updated_at"] = message["time"]
        self._reply(
            socket,
            rid,
            "message.send",
            {"message": message},
            seq=message["msg_id"],
            conversation_id=conversation_id,
        )
        self._broadcast({"type": "message.created", "data": {"message": message}})
        self._schedule_reply(conversation_id)

    def _schedule_reply(self, conversation_id: str) -> None:
        conversation = self._conversation(conversation_id)
        if conversation is None or conversation["kind"] != "direct":
            return
        peer = conversation["shared"].get("peer_id")
        if (
            not peer
            or peer == fixtures.SELF_ID
            or conversation["shared"].get("peer_bot")
        ):
            return
        QTimer.singleShot(
            900,
            lambda: self._broadcast(
                {
                    "type": "typing.changed",
                    "conversation_id": conversation_id,
                    "data": {
                        "conversation_id": conversation_id,
                        "user_id": peer,
                        "typing": True,
                    },
                }
            ),
        )
        QTimer.singleShot(2600, lambda: self._post_reply(conversation_id, int(peer)))

    def _post_reply(self, conversation_id: str, peer: int) -> None:
        conversation = self._conversation(conversation_id)
        if conversation is None:
            return
        self._next_id += 1
        text = fixtures.REPLIES[self._next_id % len(fixtures.REPLIES)]
        message = {
            "msg_id": str(self._next_id),
            "conversation_id": conversation_id,
            "from": peer,
            "kind": "text",
            "payload": {"text": text},
            "time": fixtures._ago(minutes=0),
            "revision": 1,
            "reactions": [],
        }
        self._messages.setdefault(conversation_id, []).append(message)
        conversation["last_message"] = message
        conversation["shared"]["updated_at"] = message["time"]
        self._broadcast({"type": "message.created", "data": {"message": message}})
        self._broadcast(
            {
                "type": "typing.changed",
                "conversation_id": conversation_id,
                "data": {
                    "conversation_id": conversation_id,
                    "user_id": peer,
                    "typing": False,
                },
            }
        )

    def _h_read_set(
        self, socket: QWebSocket, rid: str | None, data: dict[str, Any]
    ) -> None:
        through = str(data.get("through") or "")
        conversation_id = None
        for cid, messages in self._messages.items():
            if any(item["msg_id"] == through for item in messages):
                conversation_id = cid
                break
        if conversation_id is None:
            self._fail(socket, rid, "read.set", "not_found", "Сообщение не найдено")
            return
        conversation = self._conversation(conversation_id)
        if conversation is None:
            self._fail(socket, rid, "read.set", "not_found", "Беседа не найдена")
            return
        conversation["read"]["read_through"] = through
        conversation["read"]["unread_count"] = 0
        conversation["read"]["unread_mention_count"] = 0
        self._reply(
            socket,
            rid,
            "read.set",
            {
                "conversation": conversation,
                "read": {
                    "conversation_id": conversation_id,
                    "user_id": fixtures.SELF_ID,
                    "through": through,
                    "read_at": fixtures._ago(minutes=0),
                },
            },
            conversation_id=conversation_id,
            seq=conversation["seq"],
        )

    def _h_delivery_set(
        self, socket: QWebSocket, rid: str | None, _data: dict[str, Any]
    ) -> None:
        self._reply(socket, rid, "delivery.set", {})

    def _h_typing_set(
        self, socket: QWebSocket, rid: str | None, data: dict[str, Any]
    ) -> None:
        conversation_id = str(data.get("conversation_id") or "")
        self._reply(socket, rid, "typing.set")
        self._broadcast(
            {
                "type": "typing.changed",
                "conversation_id": conversation_id,
                "data": {
                    "conversation_id": conversation_id,
                    "user_id": fixtures.SELF_ID,
                    "typing": bool(data.get("typing")),
                },
            },
            exclude=socket,
        )

    # ------------------------------------------------------------------
    # Профиль и присутствие
    # ------------------------------------------------------------------
    def _h_presence_get(
        self, socket: QWebSocket, rid: str | None, data: dict[str, Any]
    ) -> None:
        statuses = fixtures.build_presence()
        user_id = data.get("user_id")
        if user_id is not None:
            statuses = [item for item in statuses if item["user_id"] == user_id]
        self._reply(socket, rid, "presence.get", {"statuses": statuses})

    def _h_profile_get(
        self, socket: QWebSocket, rid: str | None, data: dict[str, Any]
    ) -> None:
        user_id = data.get("user_id") or fixtures.SELF_ID
        names = {1: "Mandarin", 1001: "Алиса", 1002: "Мария", 1003: "Игорь"}
        self._reply(
            socket,
            rid,
            "profile.get",
            {
                "user": {
                    "user_id": user_id,
                    "nick": names.get(user_id, fixtures.SELF_NAME),
                    "avatar_hash": "",
                }
            },
        )

    def _h_pin_list(
        self, socket: QWebSocket, rid: str | None, _data: dict[str, Any]
    ) -> None:
        self._reply(socket, rid, "pin.list", {"pins": []})
