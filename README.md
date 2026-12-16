# Mandarin Desktop

Десктопный клиент [Mandarin](https://mandarin.im) на Python и Qt 6, который говорит
по-настоящему по протоколу **CLEMA 2.0**: подключение по WSS к `wss://<host>/ws`,
рукопожатие `connection.hello`, авторизация по коду из SMS/приложения, чаты,
группы, каналы, реакции, статусы «печатает…» и presence. Оформление — фирменное
оранжево-белое, со сплэш-экраном при запуске.

![Сплэш-экран](docs/screenshots/01-splash.png)

## Возможности

**Подключение и сессия**

- WSS-соединение с `wss://<host>/ws`, handshake `connection.hello` с описанием
  клиента (`device_name`, `platform`, `name`, `version`, `build`, `language`) и
  списком поддерживаемых типов сообщений; сервер возвращает свой список.
- Keepalive: `connection.ping` каждые 40 секунд (по документации — не реже 120 с)
  плюс `activity.set {active: …}` при уходе в фон.
- Переподключение с экспоненциальной задержкой (1, 2, 4, 8, 16, 30 с),
  обработка `connection.closing` (`timeout`, `maintenance`, `restart`,
  `client_outdated`).
- Авторизация: `auth.code` → `auth.phone`, вход по `auth.token`/`auth.refresh` при
  следующем запуске, продление токена через `auth.refresh`, выбор способа
  доставки кода (`next`), `code.get` для повторного запроса.

**Интерфейс**

- Сплэш с прогрессом загрузки и плавным исчезновением.
- Вход по номеру телефона и коду подтверждения (ячейки с автопереходом и
  вставкой из буфера), переотправка кода с обратным отсчётом.
- Список чатов с аватарами, превью, счётчиками непрочитанных, поиском и
  сортировкой по времени последнего сообщения.
- Лента сообщений: группировка по отправителю, разделители по дням, плашка
  «Непрочитанные сообщения», подгрузка истории, выделение и копирование текста,
  кликабельные ссылки, а также отрисовка реакций, вложений и голосовых, если
  сервер присылает их в `message.list`/`message.created`.
- Поле ввода: многострочное, Enter — отправить, Shift+Enter — новая строка,
  панель эмодзи, индикатор «печатает…», ограничения публикации в каналах и
  заглушки для заблокированных бесед.
- Настройки: адрес сервера, отключение проверки TLS для своих серверов,
  язык, выход из аккаунта.

| Вход | Код |
| --- | --- |
| ![Вход](docs/screenshots/02-login-phone.png) | ![Код](docs/screenshots/03-login-code.png) |

| Чат | Группа |
| --- | --- |
| ![Чат](docs/screenshots/05-chat.png) | ![Группа](docs/screenshots/04-chats.png) |

| Канал | Настройки |
| --- | --- |
| ![Канал](docs/screenshots/08-channel.png) | ![Настройки](docs/screenshots/09-settings.png) |

## Установка

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python main.py            # обычный запуск
python main.py --demo     # локальный демо-сервер, без сети
```

Требуется Python 3.10+ и PySide6 6.6+ (ставится из `requirements.txt`).
CLI-параметры: `--demo`, `--server wss://host/ws`, `--language ru-RU`,
`--verbose`, `--version`. Альтернативный запуск — `python -m mandarin`.

### Демо-режим

`--demo` поднимает локальный WebSocket-сервер (`mandarin/demo/server.py`) на
`ws://127.0.0.1:<свободный порт>/ws`, который реализует те же кадры CLEMA, что и
настоящий сервер. Номер телефона — любой, код подтверждения — **1234**. В демо
есть личный чат, группа, канал, служебный чат, собеседники с presence,
автоответы, реакции и вложения, поэтому весь интерфейс можно посмотреть без
аккаунта и сети.

### Установка из .deb

Для Debian 12+ и Ubuntu 22.04+ (glibc 2.34, Python 3.10+) есть готовый пакет:

```bash
sudo apt install ./mandarin-desktop_1.0.0_amd64.deb
mandarin-desktop          # из меню «Приложения» или из терминала
mandarin-desktop --demo   # демо-режим
```

Пакет самодостаточный: вместе с кодом в `/usr/lib/mandarin-desktop` кладутся
Qt 6.12 и PySide6 6.12 из окружения сборки (LGPL-3.0), поэтому `pip` и
виртуальное окружение на целевой машине не нужны. Устанавливаются шрифты Inter,
иконки hicolor, ярлык меню, AppStream-метаданные и man-страница. На диске пакет
занимает ~91 МБ, сам `.deb` — ~24 МБ.

Собрать пакет заново (нужны `dpkg-deb` и PySide6, например в `.venv`):

```bash
packaging/build_deb.sh
# → packaging/output/mandarin-desktop_1.0.0_amd64.deb

OUT_DIR=/tmp/out packaging/build_deb.sh          # другой каталог вывода
PYTHON=/usr/bin/python3 packaging/build_deb.sh   # системный PySide6
```

Версия пакета берётся из `mandarin/__init__.py`. Скрипт собирает Qt-библиотеки
по фактическим зависимостям (`readelf`/`ldd`), чтобы в пакет не попали
WebEngine, QML и 3D-модули; `DEBIAN/control` перечисляет только системные
библиотеки X11/Wayland/GL.

### Подключение к серверу Mandarin

1. Запустите `python main.py` (по умолчанию `wss://mandarin.im/ws`).
2. Введите номер телефона и код из SMS или приложения Mandarin.
3. Токены сохраняются в `settings.json` в каталоге настроек Qt
   (`~/.config/Mandarin/Mandarin Desktop/` на Linux, `%APPDATA%` на Windows,
   `~/Library/Preferences` на macOS) с правами `0600`. Файл можно удалить или
   выйти из аккаунта в настройках — тогда сессия будет отозвана.

Для собственного сервера укажите адрес в настройках (Ctrl+,) или
`python main.py --server wss://example.com/ws`. Флажок «Не проверять сертификат
TLS» полезен для тестовых инсталляций с самоподписанным сертификатом.

## Протокол CLEMA

Транспорт — WebSocket по TLS (`wss://<host>/ws`), каждый кадр — JSON-объект
`{type, id?, ok?, data?, error?, seq?, conversation_id?}`. Ответы на запросы
приходят с тем же `id`, события — без него. Клиент проверяет `ok`, разбирает
`error.code`/`error.message`, хранит `seq` и `conversation_id` для событий.

Запросы, которые клиент отправляет:

| Область | Типы |
| --- | --- |
| Соединение | `connection.hello`, `connection.ping`, `connection.close`, `activity.set` |
| Авторизация | `auth.code`, `code.get`, `auth.phone`, `auth.token`, `auth.refresh`, `auth.logout` |
| Беседы | `conversation.list`, `conversation.get` |
| Сообщения | `message.list`, `message.send` (идемпотентный `operation_id`) |
| Прочтение и ввод | `read.set`, `delivery.set`, `typing.set` |
| Присутствие | `presence.get` |

События, которые клиент разбирает и применяет к интерфейсу:
`connection.pong`, `connection.closing`, `message.created`, `message.edited`,
`message.deleted`, `message.cleared`, `message.reacted`, `conversation.created`,
`conversation.updated`, `conversation.deleted`, `read.updated`, `typing.changed`,
`presence.online`, `presence.offline`, `presence.updated`, `presence.self`,
`code.updated`, `qr.accepted`, `session.revoked`, `announcement.updated`,
`announcement.removed`.

В `connection.hello` дополнительно объявляется расширенный набор типов
(`message.edit/delete/react/search`, `pin.list`, `profile.get`, `user.search`,
`contact.list`, `file.updated`, `contact.*` и т. д.) — это возможности, которые
клиент сможет принять и корректно проигнорировать, если сервер их пришлёт.

Рукопожатие отправляется один раз: `connection.hello` с `data.client` и
`data.types` (полный список типов, которые клиент умеет принимать), затем
`auth.token`/`auth.refresh` при наличии сохранённой сессии или показ экрана
входа. Запросы не ставятся в очередь до готовности сокета — они отправляются
только в состоянии `ready`, поэтому после переподключения экран сам обновляет
данные.

## Устройство проекта

```
main.py                 точка входа
mandarin/
  app.py                контроллер приложения и CLI
  theme.py              палитра, шрифты, QSS (оранжевый #FF7A00 + белый)
  config.py             настройки и токены (JSON, 0600)
  state.py              ChatStore — беседы, сообщения, presence, непрочитанные
  utils.py              время, телефоны, склонения, превью
  clema/
    protocol.py         кадры, типы, hello, operation_id
    models.py           Conversation, Message и разбор данных сервера
    client.py           QWebSocket-клиент: handshake, запросы, события, reconnect
  demo/
    server.py           локальный CLEMA-сервер для --demo
    fixtures.py         демо-данные и автоответы
  ui/
    splash.py           сплэш с прогрессом
    login_view.py       вход: телефон, код, переотправка, смена сервера
    main_window.py      окно, список чатов, настройки, горячие клавиши
    conversation_list.py поиск и строки чатов
    chat_view.py        лента сообщений, группировка, реакции, плашки
    composer.py         ввод, эмодзи, отправка
    widgets.py          Avatar, IconButton, Badge, ElidedLabel, CodeInput
    icons.py            SVG-иконки и логотип
tests/                  40 тестов: протокол, модели, store, демо-сценарий, UI
tools/screenshots.py    генерация скриншотов для документации
docs/screenshots/       PNG-скриншоты из README
packaging/              сборка .deb: launcher, .desktop, AppStream, man, шрифты
packaging/build_deb.sh  скрипт сборки пакета (dpkg-deb, без debhelper)
```

Qt отвечает только за представление: сеть, протокол и состояние живут в
`mandarin/clema/*` и `mandarin/state.py` и не зависят от виджетов (кроме
`QWebSocket` из Qt Network). Поэтому протокол и модели тестируются без GUI.

## Тесты

```bash
pip install pytest ruff
QT_QPA_PLATFORM=offscreen python -m pytest tests -q
ruff check mandarin tests tools main.py
```

Что покрыто:

- `test_protocol.py` — конверт кадра, ответы/ошибки, `connection.hello`,
  `operation_id`, покрытие типов.
- `test_models.py` — разбор бесед и сообщений, превью, флаги прав.
- `test_store.py` — сортировка, непрочитанные, presence, typing, реакции.
- `test_demo_flow.py` — полный сценарий против демо-сервера: `auth.code`,
  `auth.phone`, `conversation.list`, `message.list`, `message.send` с
  подтверждением, `presence.get`, «печатает…».
- `test_ui_smoke.py` — сплэш, экран входа, главное окно, композер, настройки.

Скриншоты пересобираются командой `QT_QPA_PLATFORM=offscreen python
tools/screenshots.py` (нужен Qt; в headless-окружении — с `QT_QPA_PLATFORM=
offscreen` и доступными библиотеками GL/xkb).

## Ограничения

- Отправка файлов и голосовых, звонки и QR-вход пока не реализованы: протокол
  поддерживает их, но UI ограничен текстом, просмотром вложений и реакциями из
  истории.
- История подгружается по `message.list`, полнотекстовый поиск по серверу не
  подключён (поиск в списке чатов — локальный).
- Шифрование транспорта — TLS; ключи и токены хранятся в файле настроек с
  правами `0600`, отдельного хранилища ключей ОС нет.
