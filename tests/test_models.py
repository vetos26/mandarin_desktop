"""Модели беседы и сообщения."""

from __future__ import annotations

from mandarin.clema.models import Conversation, Message


def direct_conversation(**overrides):
    data = {
        "conversation_id": "direct:1:2",
        "kind": "direct",
        "seq": "10",
        "shared": {
            "title": "Алиса",
            "peer_id": 2,
            "avatar_hash": "",
            "member_count": 2,
        },
        "membership": {
            "role": "member",
            "capabilities": ["message.send", "message.list", "conversation.get"],
        },
        "read": {"unread_count": 3, "unread_mention_count": 1, "read_through": "7"},
        "personal": {"notification": {"level": "all"}, "draft": None},
    }
    data.update(overrides)
    return Conversation.from_dict(data)


def test_conversation_properties():
    conversation = direct_conversation()
    assert conversation.title == "Алиса"
    assert conversation.is_direct
    assert conversation.unread_count == 3
    assert conversation.unread_mention_count == 1
    assert conversation.can_send
    assert conversation.can_write_here
    assert conversation.peer_id == 2
    assert conversation.initials == "А"


def test_conversation_merge_replaces_groups():
    conversation = direct_conversation()
    updated = conversation.merged(
        {
            "conversation_id": "direct:1:2",
            "seq": "11",
            "read": {"unread_count": 0, "unread_mention_count": 0, "read_through": "9"},
        }
    )
    assert updated.unread_count == 0
    assert updated.read_through == "9"
    assert updated.seq == "11"
    assert updated.title == "Алиса"  # группа shared не пришла — сохранилась
    assert conversation.unread_count == 3  # исходный объект не изменился


def test_channel_without_send_capability():
    conversation = direct_conversation(
        kind="channel",
        shared={"title": "Новости", "member_count": 100},
        membership={"role": "member", "capabilities": ["message.list"]},
    )
    assert conversation.is_channel
    assert not conversation.can_send
    assert not conversation.can_write_here
    assert conversation.initials == "#"


def test_muted_and_draft():
    conversation = direct_conversation(
        personal={
            "notification": {"level": "none"},
            "draft": {"text": "потом допишу"},
        }
    )
    assert conversation.muted
    assert conversation.draft == "потом допишу"


def test_message_preview_and_flags():
    message = Message.from_dict(
        {
            "msg_id": "12",
            "conversation_id": "direct:1:2",
            "from": 2,
            "kind": "text",
            "payload": {"text": "Привет!"},
            "time": "2026-08-05T10:00:00Z",
            "revision": 1,
            "reactions": [{"reaction": "ok", "user_ids": [1, 2]}],
            "forwarded_from": {"conversation_title": "Чат", "from": 0},
        }
    )
    assert message.text == "Привет!"
    assert message.preview == "Привет!"
    assert message.forwarded
    assert message.reaction_total() == 2
    assert message.time is not None


def test_deleted_and_file_messages():
    deleted = Message.from_dict(
        {
            "msg_id": "1",
            "conversation_id": "c",
            "from": 2,
            "kind": "text",
            "payload": {},
            "deleted": True,
        }
    )
    assert deleted.deleted
    assert "удалено" in deleted.preview

    voice = Message.from_dict(
        {
            "msg_id": "2",
            "conversation_id": "c",
            "from": 2,
            "kind": "file",
            "payload": {
                "name": "voice.m4a",
                "voice": {"duration_ms": 3000},
                "size": 2048,
            },
        }
    )
    assert voice.is_voice
    assert voice.is_file
    assert voice.preview == "Голосовое сообщение"
