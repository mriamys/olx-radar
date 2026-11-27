<p align="center">
  <a href="README.md">🇬🇧 English</a> • <b>🇷🇺 Русский</b> • <a href="README.uk.md">🇺🇦 Українська</a>
</p>

# OLX Radar (монитор `olx.ua` для Telegram)

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![aiogram](https://img.shields.io/badge/aiogram-3.30-2CA5E0?logo=telegram&logoColor=white)](https://docs.aiogram.dev/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Upstream](https://img.shields.io/badge/Upstream-Magerko%2Folx--radar-6e5494?logo=github)](https://github.com/Magerko/olx-radar)

Личный Telegram-бот для отслеживания объявлений на [olx.ua](https://www.olx.ua), который присылает уведомления сразу после их появления или поднятия. Спроектирован вокруг минимальной задержки реакции (медиана от публикации до уведомления ~15 секунд) для одного владельца и 1–5+ отслеживаемых запросов.

> **Примечание о форке:** Этот репозиторий (`mriamys/olx-radar`) является форком [**Magerko/olx-radar**](https://github.com/Magerko/olx-radar), распространяемого под лицензией [MIT](LICENSE). Изменения, добавленные в форке поверх апстрима, описаны в разделе [Доработки форка](#-доработки-форка-mriamys).

---

## ✨ Возможности

- **Серверные + клиентские фильтры** — цена (с учётом валюты), город или область, раздел (включая подкатегории), состояние (`new` / `used`), тип продавца (`private` / `business`) и локальные стоп-слова по заголовку (например, `на запчастини`, `подобово`, `icloud`).
- **Два режима опроса:**
  - `fast` — первая страница выдачи каждые 25 секунд (`POLL_INTERVAL_FAST`) для максимальной скорости.
  - `full` — обход до 10 страниц (`FULL_MAX_PAGES`) каждые 10 минут (`POLL_INTERVAL_FULL`), чтобы ничего не пропустить.
- **Два режима уведомлений:**
  - **Только новые** — уведомления только о ранее не встречавшихся объявлениях.
  - **Новые + переподнятые** — дополнительно сообщает, когда продавец оплатил поднятие объявления (часто это признак готовности торговаться).
- **Мастер настройки и импорт по ссылке** — настройка через инлайн-кнопки (`/add`) или вставка готовой ссылки поиска с `olx.ua` (`/addurl`).
- **Альбомы фото и компактные карточки** — отправка до 10 фотографий медиагруппой (`sendMediaGroup`) с фоллбэком, очистка HTML-описания, цена, город, время публикации (включая пояснение при задержке >3 часов) и прямая ссылка на OLX.
- **История цен и экспорт** — сохранение объявлений и истории цен в SQLite (`WAL`), автоочистка старых записей (`HISTORY_RETENTION_DAYS=30`) и выгрузка через `/export` в CSV или JSON.

---

## 🚀 Доработки форка (`mriamys`)

Поверх оригинального кода [**Magerko/olx-radar**](https://github.com/Magerko/olx-radar) в этом форке добавлено:

1. **Команда `/addurl` и парсер поисковых ссылок OLX** (`src/olx/url_parser.py`, `src/olx/bot.py`, `src/olx/models.py`, `src/olx/api.py`, `src/olx/categories.py`, `src/olx/parse.py`, `src/olx/storage.py`):
   - Позволяет передать готовую ссылку поиска или категории `olx.ua` через `/addurl <url>` (или прямо на первом шаге `/add`).
   - Извлекает `window.__PRERENDERED_STATE__` (`listing.listing.params`) со страницы OLX, сохраняя `extra_params` — включая `region_id`, `currency` и специфичные фильтры категории (количество комнат, память, пробег и т.д.).
   - Показывает предпросмотр с текущим числом объявлений на первой странице и даёт либо сразу запустить поиск (`⚡ быстрый · 🆕 новые`), либо настроить стоп-слова и режимы.
   - Добавлена проверка вложенных категорий (`categories.is_in_category`) и локальная сверка `region_id` и валюты в `matches_filters()`.
2. **Упрощённый формат карточек уведомлений** (`src/olx/notify.py`):
   - Убрана верхняя строка заголовка `Новое / Переподнято · запрос «...»` — карточка начинается сразу с названия объявления, цены, города, времени, описания и ссылки на OLX.
3. **Docker Compose (`bots-net`) и автодеплой на VPS через GitHub Actions** (`docker-compose.yml`, `.github/workflows/deploy.yml`):
   - Сервис и контейнер переименованы в `olx-radar`, заданы `TZ=Europe/Kyiv`, `DB_PATH=/app/data/db/olx.db`, резервирование памяти (`50M`), ротация логов (`10m` × `5`), `restart: unless-stopped` и подключение к внешней Docker-сети `bots-net`.
   - Добавлен workflow `.github/workflows/deploy.yml` для автоматического деплоя по SSH на VPS при пуше в `main` (или через `workflow_dispatch`) с помощью `appleboy/ssh-action`.

---

## 🧠 Архитектура

```text
Telegram  ── /add | /addurl ──▶  bot.py  ──▶  storage.py (SQLite)
                                                ▲
                                                │
  olx.ua  ◀── transport.py ◀── api.py ──────────┴─▶ parse.py ──▶ monitor.py ──▶ notify.py ──▶ Telegram
```

Ключевые принципы работы апстрима:
- **Подмена TLS-отпечатка (`curl_cffi`)**: обычный HTTP-клиент получает `403` от CloudFront на любой запрос; версия `curl_cffi==0.15.0` закреплена точно.
- **Перепроверка выдачи OLX**: сервер молча игнорирует `private_business` и добивает пустые страницы посторонними товарами, поэтому `parse.matches_filters()` повторно сверяет каждое объявление локально.
- **Сравнение множеств ID**: порядок выдачи между узлами нестабилен, поэтому детектор новизны сравнивает множества идентификаторов, а не позиции.

---

## 📦 Установка и настройка

Требуется **Python 3.11+**.

```bash
git clone https://github.com/mriamys/olx-radar.git
cd olx-radar
python -m venv .venv
.venv/bin/pip install -e .          # Windows: .venv\Scripts\pip install -e .
```

Создайте файл `.env` в корне репозитория (по образцу [`.env.example`](.env.example)):

```ini
TELEGRAM_BOT_TOKEN=<токен от @BotFather>
TELEGRAM_OWNER_ID=<ваш числовой ID из @userinfobot>

DB_PATH=./data/olx.db
POLL_INTERVAL_FAST=25
POLL_INTERVAL_FULL=600
FULL_MAX_PAGES=10
SILENCE_ALERT_HOURS=12
HISTORY_RETENTION_DAYS=30

PROXY_ENABLED=false
PROXY_LIST_FILE=./proxies.txt

BACKOFF_BASE=2.0
BACKOFF_MAX=1800
LOG_LEVEL=INFO
```

Локальный запуск:

```bash
python -m olx
```

Откройте бота в Telegram, отправьте `/start` и добавьте первый запрос через `/add` или `/addurl`.

---

## 🤖 Команды

| Команда | Назначение |
| :--- | :--- |
| `/add` | Пошаговый мастер создания запроса (принимает и ссылку OLX) |
| `/addurl` | Добавить запрос по готовой ссылке поиска или категории `olx.ua` |
| `/list` | Показать все отслеживаемые запросы |
| `/edit` | Изменить цену, стоп-слова, режимы или поставить на паузу |
| `/del` | Удалить запрос |
| `/export` | Выгрузить находки в CSV или JSON |
| `/status` | Состояние монитора и активных запросов |
| `/pause`, `/resume` | Приостановить и возобновить весь опрос |
| `/cancel` | Прервать текущий диалог |
| `/help` | Справка в боте |

> 🔒 **Контроль доступа:** Middleware `OwnerOnly` пропускает только `TELEGRAM_OWNER_ID`; сообщения от любых других аккаунтов молча игнорируются.

---

## 🐳 Развёртывание

### Docker Compose (основной способ в этом форке)

Конфигурация `docker-compose.yml` использует внешнюю Docker-сеть `bots-net` и файл `.env`:

```bash
docker network create bots-net   # один раз на сервере, если сеть ещё не создана
mkdir -p data/db data/exports
docker compose up -d --build
```

Для автодеплоя через `.github/workflows/deploy.yml` задайте секреты репозитория `SSH_HOST`, `SSH_USER` и `SSH_KEY` (workflow обновляет `/home/ubuntu/projects/olx-radar` и запускает `docker compose up -d --build`).

### Systemd (альтернатива без Docker)

Инструкция и юнит-файл находятся в [`deploy/README.md`](deploy/README.md) и [`deploy/olx-monitor.service`](deploy/olx-monitor.service).

> ⚠️ На один токен Telegram можно запускать только **один** экземпляр бота — два параллельных процесса будут перехватывать обновления друг у друга.

---

## 🛠 Справочники и разработка

Обновление локальных справочников разделов и городов OLX:

```bash
python scripts/refresh_categories.py
python scripts/refresh_cities.py
```

Запуск тестов и линтера:

```bash
.venv/bin/pip install -e ".[dev]"
pytest tests/ -q
ruff check src/ tests/ scripts/
```

Сетевые тесты и реальная отправка в Telegram по умолчанию отключены и включаются явно:

```bash
OLX_LIVE_TESTS=1 pytest tests/ -q
```

---

## ⚠️ Ограничения

- Поддерживается только `olx.ua`, один владелец, без веб-интерфейса.
- Работа опирается на недокументированный внутренний API OLX и SSR-объект `__PRERENDERED_STATE__`; при изменении структуры ответа парсер падает явно (`SchemaError`), чтобы не молчать незаметно.
- Предназначен для личного использования с бытовым объёмом запросов без перепубликации данных третьим лицам.

---

## 📄 Лицензия и благодарности

- **Апстрим-проект:** [**Magerko/olx-radar**](https://github.com/Magerko/olx-radar)
- **Лицензия:** [MIT License](LICENSE) — `Copyright (c) 2026 OLX Monitor contributors`
