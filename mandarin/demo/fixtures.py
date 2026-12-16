"""Демонстрационные данные для локального сервера (--demo)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

SELF_ID = 4242
SELF_NAME = "Алексей"
DEMO_CODE = "1234"
DEMO_ACCESS_TOKEN = "demo-access-token"
DEMO_REFRESH_TOKEN = "demo-refresh-token"

CAPS_DIRECT = [
    "conversation.get",
    "member.list",
    "message.list",
    "message.send",
    "pin.list",
    "draft.update",
]
CAPS_GROUP_OWNER = [
    *CAPS_DIRECT,
    "conversation.update",
    "conversation.delete",
    "invite.create",
    "invite.list",
    "member.add",
    "member.remove",
    "member.update",
    "notification.set",
    "pin.set",
    "pin.remove",
]
CAPS_CHANNEL_READER = ["conversation.get", "member.list", "message.list", "pin.list"]


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ago(**kwargs: int) -> str:
    return _iso(datetime.now(timezone.utc) - timedelta(**kwargs))


def _message(
    msg_id: int,
    conversation_id: str,
    sender: int,
    text: str,
    moment: str,
    **extra: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"text": text}
    message = {
        "msg_id": str(msg_id),
        "conversation_id": conversation_id,
        "from": sender,
        "kind": "text",
        "payload": payload,
        "time": moment,
        "revision": 1,
        "reactions": [],
    }
    message.update(extra)
    return message


def _conversation(
    conversation_id: str,
    kind: str,
    title: str,
    *,
    peer_id: int = 0,
    member_count: int = 2,
    unread: int = 0,
    mention: int = 0,
    read_through: str = "",
    peer_read: str = "",
    capabilities: list[str] | None = None,
    role: str = "member",
    updated_at: str = "",
    minutes: int = 0,
    shared_extra: dict[str, Any] | None = None,
    last: dict[str, Any] | None = None,
) -> dict[str, Any]:
    updated = updated_at or _ago(minutes=minutes)
    shared: dict[str, Any] = {
        "title": title,
        "description": "",
        "avatar_hash": "",
        "primary_invite": "",
        "created_by": SELF_ID,
        "member_count": member_count,
        "slow_mode_seconds": 0,
        "created_at": _ago(days=30),
        "updated_at": updated,
    }
    if peer_id:
        shared["peer_id"] = peer_id
    if shared_extra:
        shared.update(shared_extra)
    conversation: dict[str, Any] = {
        "conversation_id": conversation_id,
        "kind": kind,
        "seq": "1",
        "shared": shared,
        "membership": {
            "role": role,
            "capabilities": list(capabilities or CAPS_DIRECT),
            "posting_restriction": None,
            "next_send_at": "",
        },
        "read": {
            "unread_count": unread,
            "unread_mention_count": mention,
            "read_through": read_through,
            "read_at": updated,
            "peer_read_through": peer_read,
        },
        "personal": {"notification": {"level": "all"}, "draft": None},
    }
    if last is not None:
        conversation["last_message"] = last
    return conversation


ALICE = "direct:4242:1001"
TEAM = "c_demo_team"
NEWS = "c_demo_news"
BOT = "direct:4242:1"
MARIA = "direct:4242:1002"
IGOR = "direct:4242:1003"


def build_messages() -> dict[str, list[dict[str, Any]]]:
    alice = [
        _message(
            1001,
            ALICE,
            1001,
            "Привет! Уже видел новый клиент Mandarin для десктопа?",
            _ago(minutes=64),
        ),
        _message(
            1002,
            ALICE,
            SELF_ID,
            "Да, только запустил. Выглядит отлично!",
            _ago(minutes=61),
        ),
        _message(
            1003, ALICE, 1001, "Он оранжево-белый, как ты любишь", _ago(minutes=57)
        ),
        _message(1004, ALICE, 1001, "И с загрузочным экраном!", _ago(minutes=56)),
    ]
    team = [
        _message(
            2001,
            TEAM,
            1002,
            "Собрали прототип экрана загрузки — как вам?",
            _ago(minutes=190),
        ),
        _message(
            2002,
            TEAM,
            SELF_ID,
            "Огонь! Оранжевый градиент очень в тему",
            _ago(minutes=185),
        ),
        _message(2003, TEAM, 1003, "Завтра выкатываем бету", _ago(minutes=130)),
        _message(2004, TEAM, 1002, "Напоминаю: стендап в 11:00", _ago(minutes=42)),
    ]
    news = [
        _message(
            3001,
            NEWS,
            900,
            "Встречайте Mandarin Desktop 1.0 — быстрый, лёгкий и оранжевый.",
            _ago(days=1, minutes=20),
            as_conversation=True,
        ),
        _message(
            3002,
            NEWS,
            900,
            "Протокол CLEMA 2.0: каналы, поиск и звонки в одном протоколе.",
            _ago(days=1, minutes=10),
            as_conversation=True,
        ),
        _message(
            3003,
            NEWS,
            900,
            "Спасибо, что вы с нами!",
            _ago(hours=3),
            as_conversation=True,
        ),
    ]
    bot = [
        _message(
            4001, BOT, 1, "Добро пожаловать в Mandarin!", _ago(days=2, minutes=30)
        ),
        _message(
            4002,
            BOT,
            1,
            "Это служебный чат: сюда приходят коды входа и важные уведомления.",
            _ago(days=2, minutes=29),
        ),
    ]
    maria = [
        _message(
            5001,
            MARIA,
            1002,
            "Скинь, пожалуйста, макет сплэша — гляну вечером",
            _ago(days=3, minutes=5),
        ),
        _message(
            5002,
            MARIA,
            SELF_ID,
            "Уже в фигме, посмотри вчерашнюю версию",
            _ago(days=3, minutes=2),
        ),
        _message(5003, MARIA, 1002, "Спасибо! Беру в работу", _ago(days=2, hours=23)),
    ]
    igor = [
        _message(
            6001,
            IGOR,
            1003,
            "Привет! Подскажи, как запустить клиент на Python?",
            _ago(days=9),
        ),
        _message(
            6002,
            IGOR,
            SELF_ID,
            "python main.py --demo — и всё готово)",
            _ago(days=8, hours=23),
        ),
    ]
    return {ALICE: alice, TEAM: team, NEWS: news, BOT: bot, MARIA: maria, IGOR: igor}


def build_conversations(
    messages: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    return [
        _conversation(
            ALICE,
            "direct",
            "Алиса",
            peer_id=1001,
            unread=2,
            read_through="1002",
            peer_read="1004",
            minutes=56,
            last=messages[ALICE][-1],
        ),
        _conversation(
            TEAM,
            "group",
            "Команда Mandarin",
            member_count=6,
            read_through="2004",
            peer_read="2002",
            capabilities=CAPS_GROUP_OWNER,
            role="owner",
            minutes=42,
            shared_extra={"description": "Продукт, дизайн и релизы"},
            last=messages[TEAM][-1],
        ),
        _conversation(
            NEWS,
            "channel",
            "Mandarin News",
            member_count=1280,
            read_through="3003",
            capabilities=CAPS_CHANNEL_READER,
            minutes=180,
            shared_extra={"description": "Новости сервиса"},
            last=messages[NEWS][-1],
        ),
        _conversation(
            MARIA,
            "direct",
            "Мария",
            peer_id=1002,
            read_through="5003",
            peer_read="5002",
            minutes=2 * 24 * 60,
            last=messages[MARIA][-1],
        ),
        _conversation(
            BOT,
            "direct",
            "Mandarin",
            peer_id=1,
            read_through="4002",
            capabilities=["conversation.get", "message.list", "pin.list"],
            minutes=2 * 24 * 60,
            shared_extra={"peer_bot": True, "peer_official": True},
            last=messages[BOT][-1],
        ),
        _conversation(
            IGOR,
            "direct",
            "Игорь",
            peer_id=1003,
            read_through="6002",
            peer_read="6002",
            minutes=9 * 24 * 60,
            last=messages[IGOR][-1],
        ),
    ]


def build_presence() -> list[dict[str, Any]]:
    now = _iso(datetime.now(timezone.utc))
    return [
        {
            "user_id": 1001,
            "online": True,
            "active": True,
            "time": _ago(minutes=55),
        },
        {
            "user_id": 1002,
            "online": True,
            "active": False,
            "last_active_at": _ago(minutes=25),
            "custom": {"emoji": "*", "text": "Рисую"},
            "time": _ago(minutes=25),
        },
        {
            "user_id": 1003,
            "online": False,
            "active": False,
            "last_active_at": _ago(hours=3),
            "time": _ago(hours=3),
        },
        {"user_id": 1, "online": True, "active": False, "time": now},
    ]


REPLIES = (
    "Принято!",
    "Спасибо, что написал(а)! Отвечу подробнее чуть позже.",
    "Ок, договорились!",
    "Класс, давай так и сделаем.",
    "Хорошая идея, беру в работу.",
)
