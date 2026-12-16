# Готовый пакет

`mandarin-desktop_1.0.0_amd64.deb` — собранный пакет для Debian 12+ / Ubuntu 22.04+
(amd64). Файл лежит в репозитории, потому что раздача через GitHub Releases в
этом окружении недоступна (блокируется `uploads.github.com`).

```bash
sudo apt install ./mandarin-desktop_1.0.0_amd64.deb
mandarin-desktop          # из меню «Приложения» или терминала
mandarin-desktop --demo   # демо-режим: любой номер, код 1234
```

Пакет самодостаточный: внутри код приложения, PySide6 6.12 и Qt 6.12 (только
нужные модули), плагины xcb/wayland, шрифты Inter, иконки, ярлык меню и
man-страница. Из системных зависимостей — python3 (>= 3.10) и библиотеки
X11/Wayland/GL.

Пересобрать: `packaging/build_deb.sh` (см. README в корне репозитория).
