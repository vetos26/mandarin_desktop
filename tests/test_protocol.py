"""Проверки конверта CLEMA и вспомогательных функций."""

from __future__ import annotations

import json

import pytest
from mandarin.clema import protocol
from mandarin.clema.protocol import Frame, describe_error
from mandarin.utils import format_phone_input, normalize_phone, parse_iso


def test_frame_parses_response():
    frame = Frame.parse(
        {
            "id": "r1",
            "type": "message.send",
            "conversation_id": "direct:1:2",
            "seq": "41",
            "ok": True,
            "data": {"message": {"msg_id": "5"}},
        }
    )
    assert frame.id == "r1"
    assert frame.type == "message.send"
    assert frame.ok is True
    assert frame.data["message"]["msg_id"] == "5"
    assert frame.seq == "41"
    assert frame.conversation_id == "direct:1:2"
    assert frame.is_response


def test_frame_parses_event_and_error():
    event = Frame.parse({"type": "typing.changed", "data": {"user_id": 1}})
    assert event.id is None
    assert not event.is_response

    error = Frame.parse(
        {
            "id": "r2",
            "type": "auth.phone",
            "ok": False,
            "error": {"code": "invalid_code"},
        }
    )
    assert error.error_code == "invalid_code"
    assert "Неверный код" in error.describe_error()


@pytest.mark.parametrize("payload", [None, [], {"type": ""}, {"data": {}}])
def test_frame_rejects_bad_payload(payload):
    with pytest.raises((TypeError, ValueError)):
        Frame.parse(payload)


def test_request_has_id_and_type():
    message = protocol.request("conversation.list")
    assert message["id"].startswith("r")
    assert message["type"] == "conversation.list"
    assert "data" not in message

    with_data = protocol.request("message.list", {"limit": 10})
    assert with_data["data"] == {"limit": 10}
    json.dumps(with_data)  # сериализуется без ошибок


def test_hello_types_cover_requests_and_events():
    assert "connection.ping" in protocol.HELLO_TYPES
    assert "message.send" in protocol.HELLO_TYPES
    assert "message.created" in protocol.HELLO_TYPES
    assert len(set(protocol.HELLO_TYPES)) == len(protocol.HELLO_TYPES)


def test_client_info_limits():
    info = protocol.client_info("ru-RU")
    assert len(info["device_name"]) <= 80
    assert len(info["name"]) <= 40
    assert len(info["version"]) <= 40
    assert info["platform"] in ("Android", "iOS", "macOS", "Windows", "Web")
    assert info["language"] == "ru-RU"


def test_error_texts_have_fallback():
    assert "Сервер не ответил" in describe_error({"code": "timeout"})
    assert describe_error({"code": "weird", "message": "Привет"}) == "Привет"
    assert describe_error({"code": "weird"}) == "Ошибка: weird"
    assert describe_error(None)


def test_phone_normalization():
    assert normalize_phone("+7 916 123-45-67") == "+79161234567"
    assert normalize_phone("8 (916) 123-45-67") == "+79161234567"
    assert normalize_phone("9161234567") == "+79161234567"
    assert normalize_phone("") == ""
    assert normalize_phone("123") == ""


def test_phone_formatting_is_progressive():
    assert format_phone_input("") == ""
    assert format_phone_input("9") == "+7 9"
    assert format_phone_input("916") == "+7 916"
    assert format_phone_input("9161234567") == "+7 916 123-45-67"
    assert format_phone_input("+7 (916) 123-45-67") == "+7 916 123-45-67"


def test_parse_iso():
    moment = parse_iso("2026-08-05T10:00:00Z")
    assert moment is not None
    assert moment.tzinfo is not None
    assert parse_iso("") is None
    assert parse_iso("не дата") is None
