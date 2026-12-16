"""Дымовые тесты интерфейса: окна собираются и рисуются без падений."""

from __future__ import annotations

from mandarin import theme
from mandarin.clema.client import ClemaClient
from mandarin.clema.models import Conversation, Message
from mandarin.demo import fixtures
from mandarin.state import ChatStore


def build_store() -> ChatStore:
    store = ChatStore()
    store.set_self(fixtures.SELF_ID, fixtures.SELF_NAME)
    raw_messages = fixtures.build_messages()
    conversations = [
        Conversation.from_dict(item)
        for item in fixtures.build_conversations(raw_messages)
    ]
    store.set_conversations(conversations)
    for conversation_id, items in raw_messages.items():
        store.set_messages(
            conversation_id, [Message.from_dict(item) for item in items], has_more=False
        )
    store.set_presence(fixtures.build_presence())
    return store


def test_splash_renders(qapp):
    from mandarin.ui.splash import SplashScreen

    splash = SplashScreen()
    splash.show()
    qapp.processEvents()
    pixmap = splash.grab()
    assert not pixmap.isNull()
    assert pixmap.width() == SplashScreen.WIDTH
    splash.finish()
    splash.close()


def test_login_view_steps(qapp):
    theme.apply_theme(qapp)
    from mandarin.ui.login_view import LoginView

    view = LoginView()
    view.set_demo(True)
    view.show()
    view._phone_edit.setText("+7 916 123-45-67")
    qapp.processEvents()
    assert not view.grab().isNull()

    view.show_code_step(
        {
            "verification_id": "v_1",
            "code_length": 4,
            "sent_to": "sms",
            "state": "delivered",
            "resend_in": 30,
            "next": "telegram",
        },
        "+79161234567",
    )
    qapp.processEvents()
    assert view._stack.currentIndex() == 1
    assert view._code_input.code() == ""
    assert not view.grab().isNull()
    view.close()


def test_main_window_renders_conversation(qapp):
    theme.apply_theme(qapp)
    from mandarin.ui.main_window import MainWindow

    store = build_store()
    client = ClemaClient()
    window = MainWindow(client, store)
    window.show()
    window.open_conversation(fixtures.TEAM)
    qapp.processEvents()

    assert window.chat.conversation is not None
    assert window.chat.conversation.conversation_id == fixtures.TEAM
    assert not window.grab().isNull()

    window.open_conversation(fixtures.NEWS)
    qapp.processEvents()
    assert not window.chat.composer._send.isEnabled()

    window.open_conversation(fixtures.ALICE)
    qapp.processEvents()
    assert window.chat.composer._send.isEnabled() is False  # пустое поле
    window.chat.composer.set_text("Привет")
    qapp.processEvents()
    assert window.chat.composer._send.isEnabled()
    window.close()


def test_chat_view_empty_state(qapp):
    theme.apply_theme(qapp)
    from mandarin.ui.chat_view import ChatView

    store = ChatStore()
    view = ChatView(store)
    view.show()
    qapp.processEvents()
    assert not view.grab().isNull()
    view.show_conversation(None)
    qapp.processEvents()
    assert not view.grab().isNull()
    view.close()
