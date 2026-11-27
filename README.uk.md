<p align="center">
  <a href="README.md">🇬🇧 English</a> • <a href="README.ru.md">🇷🇺 Русский</a> • <b>🇺🇦 Українська</b>
</p>

# OLX Radar (монітор `olx.ua` для Telegram)

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![aiogram](https://img.shields.io/badge/aiogram-3.30-2CA5E0?logo=telegram&logoColor=white)](https://docs.aiogram.dev/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Upstream](https://img.shields.io/badge/Upstream-Magerko%2Folx--radar-6e5494?logo=github)](https://github.com/Magerko/olx-radar)

Особистий Telegram-бот для відстеження оголошень на [olx.ua](https://www.olx.ua), який надсилає сповіщення одразу після їх появи або підняття. Побудований навколо мінімальної затримки реакції (медіана від публікації до сповіщення ~15 секунд) для одного власника та 1–5+ відстежуваних запитів.

> **Примітка про форк:** Цей репозиторій (`mriamys/olx-radar`) є форком [**Magerko/olx-radar**](https://github.com/Magerko/olx-radar), що поширюється за ліцензією [MIT](LICENSE). Зміни, додані у форку поверх апстриму, описані в розділі [Доопрацювання форку](#-доопрацювання-форку-mriamys).

---

## ✨ Можливості

- **Серверні + клієнтські фільтри** — ціна (з урахуванням валюти), місто або область, розділ (включно з підкатегоріями), стан (`new` / `used`), тип продавця (`private` / `business`) та локальні стоп-слова у заголовку (наприклад, `на запчастини`, `подобово`, `icloud`).
- **Два режими опитування:**
  - `fast` — перша сторінка видачі кожні 25 секунд (`POLL_INTERVAL_FAST`) для максимальної швидкості.
  - `full` — обхід до 10 сторінок (`FULL_MAX_PAGES`) кожні 10 хвилин (`POLL_INTERVAL_FULL`), щоб нічого не пропустити.
- **Два режими сповіщень:**
  - **Тільки нові** — сповіщення лише про оголошення, яких раніше не було.
  - **Нові + перепідняті** — додатково повідомляє, коли продавець оплатив підняття оголошення (часто це ознака готовності торгуватися).
- **Майстер налаштування та імпорт за посиланням** — налаштування через інлайн-кнопки (`/add`) або вставка готового посилання пошуку з `olx.ua` (`/addurl`).
- **Альбоми фото та охайні картки** — надсилання до 10 фотографій медіагрупою (`sendMediaGroup`) із фоллбеком, очищення HTML-опису, ціна, місто, час публікації (разом із поясненням при затримці >3 годин) і пряме посилання на OLX.
- **Історія цін та експорт** — збереження оголошень та історії цін у SQLite (`WAL`), автоочищення старих записів (`HISTORY_RETENTION_DAYS=30`) і вивантаження через `/export` у CSV або JSON.

---

## 🚀 Доопрацювання форку (`mriamys`)

Поверх оригінального коду [**Magerko/olx-radar**](https://github.com/Magerko/olx-radar) у цьому форку додано:

1. **Команда `/addurl` і парсер пошукових посилань OLX** (`src/olx/url_parser.py`, `src/olx/bot.py`, `src/olx/models.py`, `src/olx/api.py`, `src/olx/categories.py`, `src/olx/parse.py`, `src/olx/storage.py`):
   - Дозволяє передати готове посилання пошуку або категорії `olx.ua` через `/addurl <url>` (або просто на першому кроці `/add`).
   - Витягує `window.__PRERENDERED_STATE__` (`listing.listing.params`) зі сторінки OLX, зберігаючи `extra_params` — зокрема `region_id`, `currency` та специфічні фільтри категорії (кількість кімнат, пам'ять, пробіг тощо).
   - Показує попередній перегляд із поточною кількістю оголошень на першій сторінці та дає змогу або одразу запустити пошук (`⚡ швидкий · 🆕 нові`), або налаштувати стоп-слова й режими.
   - Додано перевірку вкладених категорій (`categories.is_in_category`) та локальну звірку `region_id` і валюти у `matches_filters()`.
2. **Спрощений формат карток сповіщень** (`src/olx/notify.py`):
   - Прибрано верхній рядок заголовка `Нове / Перепідняте · запит «...»` — картка починається одразу з назви оголошення, ціни, міста, часу, опису та посилання на OLX.
3. **Docker Compose (`bots-net`) і автодеплой на VPS через GitHub Actions** (`docker-compose.yml`, `.github/workflows/deploy.yml`):
   - Сервіс і контейнер перейменовано на `olx-radar`, задано `TZ=Europe/Kyiv`, `DB_PATH=/app/data/db/olx.db`, резервування пам'яті (`50M`), ротацію логів (`10m` × `5`), `restart: unless-stopped` та підключення до зовнішньої Docker-мережі `bots-net`.
   - Додано workflow `.github/workflows/deploy.yml` для автоматичного деплою через SSH на VPS при пуші в `main` (або через `workflow_dispatch`) за допомогою `appleboy/ssh-action`.

---

## 🧠 Архітектура

```text
Telegram  ── /add | /addurl ──▶  bot.py  ──▶  storage.py (SQLite)
                                                ▲
                                                │
  olx.ua  ◀── transport.py ◀── api.py ──────────┴─▶ parse.py ──▶ monitor.py ──▶ notify.py ──▶ Telegram
```

Ключові принципи роботи апстриму:
- **Підміна TLS-відбитка (`curl_cffi`)**: звичайний HTTP-клієнт отримує `403` від CloudFront на будь-який запит; версію `curl_cffi==0.15.0` закріплено точно.
- **Повторна перевірка видачі OLX**: сервер мовчки ігнорує `private_business` і доповнює порожні сторінки сторонніми оголошеннями, тому `parse.matches_filters()` повторно звіряє кожне оголошення локально.
- **Порівняння множин ID**: порядок видачі між вузлами нестабільний, тому детектор новизни порівнює множини ідентифікаторів, а не позиції.

---

## 📦 Встановлення та налаштування

Потрібен **Python 3.11+**.

```bash
git clone https://github.com/mriamys/olx-radar.git
cd olx-radar
python -m venv .venv
.venv/bin/pip install -e .          # Windows: .venv\Scripts\pip install -e .
```

Створіть файл `.env` у корені репозиторію (за зразком [`.env.example`](.env.example)):

```ini
TELEGRAM_BOT_TOKEN=<токен від @BotFather>
TELEGRAM_OWNER_ID=<ваш числовий ID з @userinfobot>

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

Локальний запуск:

```bash
python -m olx
```

Відкрийте бота в Telegram, надішліть `/start` і створіть перший запит через `/add` або `/addurl`.

---

## 🤖 Команди

| Команда | Призначення |
| :--- | :--- |
| `/add` | Покроковий майстер створення запиту (приймає і посилання OLX) |
| `/addurl` | Додати запит за готовим посиланням пошуку або категорії `olx.ua` |
| `/list` | Показати всі відстежувані запити |
| `/edit` | Змінити ціну, стоп-слова, режими або поставити на паузу |
| `/del` | Видалити запит |
| `/export` | Вивантажити знахідки у CSV або JSON |
| `/status` | Стан монітора та активних запитів |
| `/pause`, `/resume` | Призупинити та відновити все опитування |
| `/cancel` | Перервати поточний діалог |
| `/help` | Довідка в боті |

> 🔒 **Контроль доступу:** Middleware `OwnerOnly` пропускає лише `TELEGRAM_OWNER_ID`; повідомлення від будь-яких інших акаунтів мовчки ігноруються.

---

## 🐳 Розгортання

### Docker Compose (основний спосіб у цьому форку)

Конфігурація `docker-compose.yml` використовує зовнішню Docker-мережу `bots-net` і файл `.env`:

```bash
docker network create bots-net   # один раз на сервері, якщо мережа ще не створена
mkdir -p data/db data/exports
docker compose up -d --build
```

Для автодеплою через `.github/workflows/deploy.yml` задайте секрети репозиторію `SSH_HOST`, `SSH_USER` і `SSH_KEY` (workflow оновлює `/home/ubuntu/projects/olx-radar` і запускає `docker compose up -d --build`).

### Systemd (альтернатива без Docker)

Інструкція та юніт-файл знаходяться у [`deploy/README.md`](deploy/README.md) та [`deploy/olx-monitor.service`](deploy/olx-monitor.service).

> ⚠️ На один токен Telegram можна запускати лише **один** екземпляр бота — два паралельні процеси перехоплюватимуть оновлення один в одного.

---

## 🛠 Довідники та розробка

Оновлення локальних довідників розділів і міст OLX:

```bash
python scripts/refresh_categories.py
python scripts/refresh_cities.py
```

Запуск тестів і лінтера:

```bash
.venv/bin/pip install -e ".[dev]"
pytest tests/ -q
ruff check src/ tests/ scripts/
```

Мережеві тести та реальне надсилання в Telegram за замовчуванням вимкнено й вмикаються явно:

```bash
OLX_LIVE_TESTS=1 pytest tests/ -q
```

---

## ⚠️ Обмеження

- Підтримується лише `olx.ua`, один власник, без вебінтерфейсу.
- Робота спирається на недокументований внутрішній API OLX та SSR-об'єкт `__PRERENDERED_STATE__`; при зміні структури відповіді парсер падає явно (`SchemaError`), щоб не мовчати непомітно.
- Призначений для особистого використання з побутовим обсягом запитів без перепублікації даних третім особам.

---

## 📄 Ліцензія та подяки

- **Апстрим-проєкт:** [**Magerko/olx-radar**](https://github.com/Magerko/olx-radar)
- **Ліцензія:** [MIT License](LICENSE) — `Copyright (c) 2026 OLX Monitor contributors`
