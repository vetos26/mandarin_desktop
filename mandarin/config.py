"""Локальные настройки приложения: адрес сервера, сессия, флаги."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from PySide6.QtCore import QStandardPaths

from mandarin.clema.protocol import DEFAULT_SERVER_URL

log = logging.getLogger(__name__)

APP_DIR_NAME = "mandarin-desktop"

DEFAULTS: dict[str, Any] = {
    "server_url": DEFAULT_SERVER_URL,
    "language": "ru-RU",
    "ignore_ssl": False,
    "demo": False,
    "auth": {},
    "window": {},
}


def config_dir() -> Path:
    base = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppConfigLocation
    )
    path = Path(base) if base else Path.home() / ".config"
    # AppConfigLocation уже содержит имя приложения, но не всегда — подстрахуемся
    if path.name.lower() not in ("mandarin-desktop", "mandarin desktop"):
        path = path / APP_DIR_NAME
    return path


def config_path() -> Path:
    return config_dir() / "settings.json"


def load_config() -> dict[str, Any]:
    data = dict(DEFAULTS)
    path = config_path()
    if not path.exists():
        return data
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("Не удалось прочитать настройки %s: %s", path, exc)
        return data
    if isinstance(stored, dict):
        for key, value in stored.items():
            if key in data and isinstance(data[key], dict) and isinstance(value, dict):
                data[key].update(value)
            else:
                data[key] = value
    return data


def save_config(data: dict[str, Any]) -> None:
    path = config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.chmod(temp, 0o600)
        temp.replace(path)
    except OSError as exc:
        log.warning("Не удалось сохранить настройки: %s", exc)


def save_auth(access_token: str, refresh_token: str, user_id: int | None) -> None:
    data = load_config()
    data["auth"] = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "user_id": user_id,
    }
    save_config(data)


def clear_auth() -> None:
    data = load_config()
    data["auth"] = {}
    save_config(data)


def auth_from_config(data: dict[str, Any]) -> dict[str, Any]:
    auth = data.get("auth")
    return auth if isinstance(auth, dict) else {}
