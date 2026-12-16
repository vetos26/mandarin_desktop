"""Сквозной сценарий против локального демо-сервера: вход, чаты, отправка."""

from __future__ import annotations

import gc

import pytest
from mandarin.clema.client import ClemaClient
from mandarin.demo import DemoServer, fixtures
from tests.conftest import Collector, wait_for


@pytest.fixture()
def server(qapp):
    demo = DemoServer()
    demo.start(0)
    yield demo
    demo.stop()
    # Даём Qt обработать отложенные удаления сокетов до следующего теста
    wait_for(qapp, lambda: False, 0.15)
    gc.collect()


@pytest.fixture()
def client(server, qapp):
    instance = ClemaClient()
    instance.configure(server_url=server.url, language="ru-RU")
    instance.connect_to_server()
    assert wait_for(qapp, lambda: instance.state in ("online", "ready"), timeout=5)
    yield instance
    instance.stop()
    wait_for(qapp, lambda: False, 0.2)
    gc.collect()


def authenticate(qapp, client: ClemaClient) -> None:
    codes = Collector()
    client.code_sent.connect(codes.append)
    client.request_code("+79161234567")
    assert wait_for(qapp, lambda: bool(codes), timeout=5)
    assert codes.last[0]["code_length"] == 4
    client.submit_code(codes.last[0]["verification_id"], fixtures.DEMO_CODE)
    assert wait_for(qapp, lambda: client.is_ready, timeout=5)
    assert client.user_id == fixtures.SELF_ID


def test_authenticate_and_list_conversations(qapp, client):
    authenticate(qapp, client)

    conversations = Collector()
    client.conversations.connect(conversations.append)
    client.list_conversations()
    assert wait_for(qapp, lambda: bool(conversations), timeout=5)
    items = conversations.last[0]
    ids = {item.conversation_id for item in items}
    assert fixtures.ALICE in ids
    assert fixtures.TEAM in ids
    assert len(items) >= 5


def test_history_and_pagination(qapp, client):
    authenticate(qapp, client)
    pages = Collector()
    client.messages.connect(pages.append)
    client.load_messages(fixtures.ALICE)
    assert wait_for(qapp, lambda: bool(pages), timeout=5)
    conversation_id, messages, has_more = pages.last
    assert conversation_id == fixtures.ALICE
    assert [item.msg_id for item in messages][-1] == "1004"
    assert has_more is False

    older_pages = Collector()
    client.messages.connect(older_pages.append)
    client.load_messages(fixtures.ALICE, before="1004", limit=2)
    assert wait_for(qapp, lambda: bool(older_pages), timeout=5)
    assert [item.msg_id for item in older_pages.last[1]] == ["1002", "1003"]


def test_send_message_gets_confirmation(qapp, client):
    authenticate(qapp, client)
    created = Collector()
    client.message_created.connect(created.append)
    client.send_text(fixtures.TEAM, "Проверка отправки")
    assert wait_for(qapp, lambda: bool(created), timeout=5)
    message = created.last[0]
    assert message["payload"]["text"] == "Проверка отправки"
    assert message["conversation_id"] == fixtures.TEAM
    assert message["from"] == fixtures.SELF_ID


def test_typing_reaches_other_connection(qapp, server, client):
    authenticate(qapp, client)

    other = ClemaClient()
    other.configure(server_url=server.url)
    other.connect_to_server()
    assert wait_for(qapp, lambda: other.state in ("online", "ready"), timeout=5)
    authenticate(qapp, other)

    typing_events = Collector()
    other.typing_changed.connect(typing_events.append)
    client.set_typing(fixtures.ALICE, True)
    assert wait_for(qapp, lambda: bool(typing_events), timeout=5)
    conversation_id, user_id, state = typing_events.last
    assert conversation_id == fixtures.ALICE
    assert user_id == fixtures.SELF_ID
    assert state is True
    other.stop()
    wait_for(qapp, lambda: False, 0.15)
    gc.collect()


def test_read_receipt_response(qapp, client):
    authenticate(qapp, client)
    frames = Collector()
    client.request(
        "read.set", {"operation_id": "read-test", "through": "1004"}, frames.append
    )
    assert wait_for(qapp, lambda: bool(frames), timeout=5)
    frame = frames.last[0]
    assert frame.ok
    assert frame.data["read"]["through"] == "1004"
    assert frame.data["conversation"]["read"]["unread_count"] == 0


def test_presence(qapp, client):
    authenticate(qapp, client)
    statuses = Collector()
    client.presence.connect(statuses.append)
    client.get_presence()
    assert wait_for(qapp, lambda: bool(statuses), timeout=5)
    users = {item["user_id"]: item for item in statuses.last[0]}
    assert users[1001]["online"] is True
    assert users[1003]["online"] is False


def test_reconnect_after_socket_loss(qapp, server, client):
    authenticate(qapp, client)
    server_socket = server._clients[0]
    server_socket.close()
    assert wait_for(
        qapp,
        lambda: client.state in ("reconnecting", "connecting", "handshake"),
        timeout=8,
    )
    assert wait_for(qapp, lambda: client.is_ready, timeout=8)
