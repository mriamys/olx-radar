<p align="center">
  <b>🇬🇧 English</b> • <a href="README.ru.md">🇷🇺 Русский</a> • <a href="README.uk.md">🇺🇦 Українська</a>
</p>

# OLX Radar (`olx.ua` Telegram Monitor)

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![aiogram](https://img.shields.io/badge/aiogram-3.30-2CA5E0?logo=telegram&logoColor=white)](https://docs.aiogram.dev/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Upstream](https://img.shields.io/badge/Upstream-Magerko%2Folx--radar-6e5494?logo=github)](https://github.com/Magerko/olx-radar)

A personal Telegram bot that monitors listings on [olx.ua](https://www.olx.ua) and sends instant notifications as soon as new or bumped listings appear. Built around low reaction latency (~15 seconds median from publication to notification) for a single owner with 1–5+ active search watches.

> **Fork Notice:** This repository (`mriamys/olx-radar`) is a fork of [**Magerko/olx-radar**](https://github.com/Magerko/olx-radar), originally licensed under the [MIT License](LICENSE). See [Fork Additions](#-fork-additions-mriamys) below for enhancements added on top of upstream.

---

## ✨ Features

- **Server + Client-Side Filtering** — price (with currency awareness), city or region, category (including subcategories), item condition (`new` / `used`), seller type (`private` / `business`), and local title stop-words (e.g., `на запчастини`, `подобово`, `icloud`).
- **Two Polling Modes:**
  - `fast` — polls the first page every 25 seconds (`POLL_INTERVAL_FAST`) for maximum speed.
  - `full` — polls up to 10 pages (`FULL_MAX_PAGES`) every 10 minutes (`POLL_INTERVAL_FULL`) so nothing is missed.
- **Two Notification Modes:**
  - **New only** — notifies only on previously unseen listings.
  - **New + pushed up** — also notifies when a seller pays to bump an existing listing (often a sign of willingness to negotiate).
- **Telegram Interactive Wizard & URL Import** — configure searches via inline buttons (`/add`) or paste any configured `olx.ua` search URL directly (`/addurl`).
- **Full Photo Albums & Clean Cards** — sends up to 10 listing photos as a Telegram media group (`sendMediaGroup`) with fallback, sanitized descriptions, price, city, timestamp (including late-detection explanations when >3 hours old), and direct OLX link.
- **Price History & Data Export** — stores listing snapshots and price changes in SQLite (`WAL` mode) with automatic retention cleanup (`HISTORY_RETENTION_DAYS=30`) and `/export` to CSV or JSON.

---

## 🚀 Fork Additions (`mriamys`)

On top of the upstream [**Magerko/olx-radar**](https://github.com/Magerko/olx-radar) codebase, this fork introduces:

1. **`/addurl` Command & Arbitrary OLX Search URL Parser** (`src/olx/url_parser.py`, `src/olx/bot.py`, `src/olx/models.py`, `src/olx/api.py`, `src/olx/categories.py`, `src/olx/parse.py`, `src/olx/storage.py`):
   - Paste any `olx.ua` search or category URL via `/addurl <url>` (or directly into the `/add` prompt).
   - Extracts `window.__PRERENDERED_STATE__` (`listing.listing.params`) from the OLX page, preserving `extra_params` such as `region_id`, `currency`, and category-specific filters (e.g., room count, storage, mileage).
   - Displays a live preview with the current number of first-page results and lets you launch immediately (`⚡ fast · 🆕 new`) or customize stop-words and modes.
   - Adds hierarchical category matching (`categories.is_in_category`) and `region_id` / currency verification in `matches_filters()`.
2. **Cleaner Notification Cards** (`src/olx/notify.py`):
   - Removed the top `New / Pushup · query «...»` header line so notifications begin directly with the listing title, price, location, timing, description, and OLX link.
3. **Docker Compose (`bots-net`) & GitHub Actions VPS Deployment** (`docker-compose.yml`, `.github/workflows/deploy.yml`):
   - Renamed the Docker Compose service and container to `olx-radar`, set `TZ=Europe/Kyiv`, `DB_PATH=/app/data/db/olx.db`, memory reservation (`50M`), JSON log rotation (`10m` × `5`), and attached it to the external `bots-net` Docker network.
   - Added `.github/workflows/deploy.yml` for automated SSH deployment to a VPS on push to `main` (or manual `workflow_dispatch`) using `appleboy/ssh-action`.

---

## 🧠 Architecture

```text
Telegram  ── /add | /addurl ──▶  bot.py  ──▶  storage.py (SQLite)
                                                ▲
                                                │
  olx.ua  ◀── transport.py ◀── api.py ──────────┴─▶ parse.py ──▶ monitor.py ──▶ notify.py ──▶ Telegram
```

Key design decisions inherited from upstream:
- **TLS Fingerprint Impersonation (`curl_cffi`)**: Plain HTTP clients receive `403` from CloudFront before hitting business logic; `curl_cffi` is pinned to `0.15.0`.
- **Untrusted Server Filters**: OLX's `private_business` parameter silently ignores filtering, and exhausted pages are padded with unrelated listings. Every listing is re-validated locally in `parse.matches_filters()`.
- **ID-Set Novelty Detection**: Search ordering fluctuates across CDN nodes, so novelty detection compares listing ID sets rather than result ordering.

---

## 📦 Installation & Configuration

Requires **Python 3.11+**.

```bash
git clone https://github.com/mriamys/olx-radar.git
cd olx-radar
python -m venv .venv
.venv/bin/pip install -e .          # Windows: .venv\Scripts\pip install -e .
```

Create a `.env` file in the repository root (see [`.env.example`](.env.example)):

```ini
TELEGRAM_BOT_TOKEN=<token from @BotFather>
TELEGRAM_OWNER_ID=<your numeric Telegram user ID from @userinfobot>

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

Run locally:

```bash
python -m olx
```

Open your bot in Telegram, send `/start`, and create your first watch with `/add` or `/addurl`.

---

## 🤖 Commands

| Command | Description |
| :--- | :--- |
| `/add` | Step-by-step watch creation wizard (also accepts an OLX URL) |
| `/addurl` | Add a watch directly from a configured `olx.ua` search URL |
| `/list` | Show all configured watches |
| `/edit` | Edit price range, stop-words, polling/notification modes, or pause |
| `/del` | Delete a watch |
| `/export` | Export collected listings to CSV or JSON |
| `/status` | Check monitor status and active watches |
| `/pause`, `/resume` | Pause and resume all polling |
| `/cancel` | Cancel the current interactive dialog |
| `/help` | Show in-bot help |

> 🔒 **Access Control:** `OwnerOnly` middleware restricts the bot to `TELEGRAM_OWNER_ID`; messages from any other user are silently dropped.

---

## 🐳 Deployment

### Docker Compose (Recommended for this fork)

`docker-compose.yml` expects an external Docker network named `bots-net` and a populated `.env` file:

```bash
docker network create bots-net   # once on the host, if it does not already exist
mkdir -p data/db data/exports
docker compose up -d --build
```

For automated VPS deployment via `.github/workflows/deploy.yml`, configure repository secrets `SSH_HOST`, `SSH_USER`, and `SSH_KEY` (the workflow updates `/home/ubuntu/projects/olx-radar` and runs `docker compose up -d --build`).

### Systemd (Alternative without Docker)

See [`deploy/README.md`](deploy/README.md) and [`deploy/olx-monitor.service`](deploy/olx-monitor.service).

> ⚠️ Run only **one** bot instance per Telegram token; multiple processes polling the same token will steal updates from each other.

---

## 🛠 Reference Data & Development

Refresh local OLX category and city lookup dictionaries when OLX updates its structure:

```bash
python scripts/refresh_categories.py
python scripts/refresh_cities.py
```

Run unit tests and linter:

```bash
.venv/bin/pip install -e ".[dev]"
pytest tests/ -q
ruff check src/ tests/ scripts/
```

Live network/Telegram tests are skipped by default and can be enabled explicitly:

```bash
OLX_LIVE_TESTS=1 pytest tests/ -q
```

---

## ⚠️ Limitations

- Supports `olx.ua` only, single owner, no web UI.
- Relies on OLX's undocumented internal API and SSR `__PRERENDERED_STATE__`; if OLX changes schemas, parsing fails loudly (`SchemaError`) so silent breakage is noticed.
- Intended for personal, low-volume monitoring of public listings without third-party redistribution.

---

## 📄 License & Credits

- **Upstream Project:** [**Magerko/olx-radar**](https://github.com/Magerko/olx-radar)
- **License:** [MIT License](LICENSE) — `Copyright (c) 2026 OLX Monitor contributors`
