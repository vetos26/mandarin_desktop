"""Хранилище состояния: беседы, сообщения, присутствие, набор текста."""

from __future__ import annotations

from mandarin.clema.models import Conversation, Message
from mandarin.demo import fixtures
from mandarin.state import ChatStore


def build_store() -> ChatStore:
    store = ChatStore()
    store.set_self(fixtures.SELF_ID, fixtures.SELF_NAME)
    messages = fixtures.build_messages()
    conversations = [
        Conversation.from_dict(item) for item in fixtures.build_conversations(messages)
    ]
    store.set_conversations(conversations)
    for conversation_id, items in messages.items():
        store.set_messages(
            conversation_id, [Message.from_dict(item) for item in items], has_more=False
        )
    return store


def test_sorted_conversations_by_activity(qapp):
    store = build_store()
    ordered = store.sorted_conversations()
    assert ordered[0].conversation_id == fixtures.TEAM
    assert ordered[-1].conversation_id == fixtures.IGOR
    assert store.total_unread() == 2


def test_last_message_and_preview(qapp):
    store = build_store()
    message = store.last_message(fixtures.ALICE)
    assert message is not None
    assert "загрузочным экраном" in message.text
    assert store.display_name(1002) == "Мария"
    assert store.display_name(9999) == "Пользователь 9999"
    assert store.display_name(fixtures.SELF_ID) == fixtures.SELF_NAME


def test_add_and_update_messages(qapp):
    store = build_store()
    raw = {
        "msg_id": "9001",
        "conversation_id": fixtures.ALICE,
        "from": 1001,
        "kind": "text",
        "payload": {"text": "Новое сообщение"},
        "time": "2026-12-16T10:00:00Z",
        "revision": 1,
        "reactions": [],
    }
    store.add_message(raw)
    assert store.last_message(fixtures.ALICE).text == "Новое сообщение"

    updated = dict(raw)
    updated["payload"] = {"text": "Изменённое"}
    updated["revision"] = 2
    store.update_message(updated)
    messages = store.messages(fixtures.ALICE)
    assert len([item for item in messages if item.msg_id == "9001"]) == 1
    assert messages[-1].text == "Изменённое"


def test_delete_message_tombstone(qapp):
    store = build_store()
    store.delete_message(
        {
            "conversation_id": fixtures.ALICE,
            "msg_id": "1004",
            "message": {
                "msg_id": "1004",
                "conversation_id": fixtures.ALICE,
                "from": 1001,
                "kind": "text",
                "payload": {},
                "deleted": True,
            },
        }
    )
    messages = store.messages(fixtures.ALICE)
    tombstone = next(item for item in messages if item.msg_id == "1004")
    assert tombstone.deleted


def test_read_local_and_active_conversation(qapp):
    store = build_store()
    store.set_active_conversation(fixtures.ALICE)
    conversation = store.conversation(fixtures.ALICE)
    assert conversation.unread_count == 0
    store.mark_read_local(fixtures.ALICE, "1004")
    assert conversation.read_through == "1004"


def test_presence_text(qapp):
    store = build_store()
    store.set_presence(fixtures.build_presence())
    alice = store.conversation(fixtures.ALICE)
    team = store.conversation(fixtures.TEAM)
    assert store.presence_text(alice) == "в сети"
    assert "участник" in store.presence_text(team)
    assert store.is_online_user(1001)
    assert not store.is_online_user(1003)


def test_typing_state(qapp):
    store = build_store()
    store.set_typing(fixtures.ALICE, 1001, True)
    assert store.typing_users(fixtures.ALICE) == [1001]
    store.set_typing(fixtures.ALICE, 1001, False)
    assert store.typing_users(fixtures.ALICE) == []


def test_clear_messages(qapp):
    store = build_store()
    store.clear_messages(fixtures.ALICE, "1003")
    remaining = [item.msg_id for item in store.messages(fixtures.ALICE)]
    assert remaining == ["1004"]


def test_prepend_older_messages(qapp):
    store = build_store()
    older = Message.from_dict(
        {
            "msg_id": "1000",
            "conversation_id": fixtures.ALICE,
            "from": 1001,
            "kind": "text",
            "payload": {"text": "старое"},
            "revision": 1,
        }
    )
    store.prepend_messages(fixtures.ALICE, [older], has_more=False)
    assert store.messages(fixtures.ALICE)[0].msg_id == "1000"


def test_reset_clears_state(qapp):
    store = build_store()
    store.reset()
    assert store.conversations() == []
    assert store.self_user_id is None
