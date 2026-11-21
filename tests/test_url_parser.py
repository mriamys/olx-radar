from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlparse

import pytest

from olx import api, bot, categories, parse, storage, texts, url_parser
from olx.errors import SchemaError
from olx.models import Filters, Listing, NotifyMode, OwnerType, PollMode, State, Watch


def _make_html(params: dict, *, extra_ad_desc: str = "") -> str:
    state = {
        "listing": {
            "listing": {
                "params": params,
                "ads": [{"description": extra_ad_desc}],
            }
        }
    }
    encoded = json.dumps(json.dumps(state, ensure_ascii=False))
    return f"<html><script>window.__PRERENDERED_STATE__ = {encoded};</script></html>"


class FakeState:
    def __init__(self) -> None:
        self.state = None
        self.data: dict = {}

    async def set_state(self, value) -> None:
        self.state = value

    async def update_data(self, **kwargs) -> None:
        self.data.update(kwargs)

    async def get_data(self) -> dict:
        return dict(self.data)

    async def clear(self) -> None:
        self.state = None
        self.data.clear()


def test_normalize_olx_url_accepts_desktop_mobile_and_bare():
    assert (
        url_parser.normalize_olx_url("https://m.olx.ua/uk/elektronika/kiev/?currency=UAH")
        == "https://www.olx.ua/uk/elektronika/kiev/?currency=UAH"
    )
    assert (
        url_parser.normalize_olx_url("http://olx.ua/uk/list/q-iphone/")
        == "https://www.olx.ua/uk/list/q-iphone/"
    )
    assert url_parser.is_olx_url("https://www.olx.ua/uk/list/q-iphone/")
    assert not url_parser.is_olx_url("iphone 15 pro")
    assert not url_parser.is_olx_url("https://example.com/uk/list/")


def test_normalize_olx_url_rejects_invalid_and_single_ad():
    with pytest.raises(ValueError, match="olx.ua"):
        url_parser.normalize_olx_url("https://prom.ua/search?q=iphone")
    with pytest.raises(ValueError, match="конкретное объявление"):
        url_parser.normalize_olx_url(
            "https://www.olx.ua/d/uk/obyavlenie/iphone-15-pro-ID12345.html"
        )
    with pytest.raises(ValueError, match="полная ссылка"):
        url_parser.normalize_olx_url("olx.ua/uk/list/")


def test_extract_prerendered_params_handles_semicolon_quote_in_description():
    html = _make_html(
        {"offset": 0, "limit": 40, "query": "macbook pro", "category_id": 85},
        extra_ad_desc='Текст с "; внутри описания',
    )
    params = url_parser.extract_prerendered_params(html)
    assert params["query"] == "macbook pro"
    assert params["category_id"] == 85


def test_extract_prerendered_params_errors_on_missing_state():
    with pytest.raises(SchemaError):
        url_parser.extract_prerendered_params("<html>no state</html>")


def test_params_to_query_and_filters_extracts_standard_and_extra():
    params = {
        "offset": 0,
        "limit": 40,
        "sort_by": "filter_float_price:asc",
        "query": "iphone 15",
        "category_id": 85,
        "region_id": 25,
        "city_id": 268,
        "owner_type": "private",
        "currency": "USD",
        "filter_enum_state": ["used"],
        "filter_float_price:from": "500",
        "filter_float_price:to": "900",
        "filter_enum_mobile_phone_manufacturer": ["apple"],
        "filter_enum_number_of_rooms_string": ["odnokomnatnye", "dvuhkomnatnye"],
    }
    query, filters = url_parser.params_to_query_and_filters(params)
    assert query == "iphone 15"
    assert filters.category_id == 85
    assert filters.city_id == 268
    assert filters.price_from == 500
    assert filters.price_to == 900
    assert filters.state is State.USED
    assert filters.owner_type is OwnerType.PRIVATE
    assert filters.extra_params == {
        "region_id": "25",
        "currency": "USD",
        "filter_enum_mobile_phone_manufacturer": ["apple"],
        "filter_enum_number_of_rooms_string": ["odnokomnatnye", "dvuhkomnatnye"],
    }


def test_build_search_url_supports_empty_query_and_extra_params():
    filters = Filters(
        category_id=1760,
        city_id=62,
        price_to=15000,
        extra_params={
            "currency": "UAH",
            "filter_enum_number_of_rooms_string": ["odnokomnatnye", "dvuhkomnatnye"],
        },
    )
    url = api.build_search_url("", filters)
    qs = parse_qs(urlparse(url).query)
    assert "query" not in qs
    assert qs["category_id"] == ["1760"]
    assert qs["city_id"] == ["62"]
    assert qs["filter_float_price:to"] == ["15000"]
    assert qs["currency"] == ["UAH"]
    assert qs["filter_enum_number_of_rooms_string[0]"] == ["odnokomnatnye"]
    assert qs["filter_enum_number_of_rooms_string[1]"] == ["dvuhkomnatnye"]
    assert qs["sort_by"] == ["created_at:desc"]


def test_matches_filters_parent_category_region_and_currency():
    # 37 — Електроніка, 85 — Смартфони (дочерняя категория 37)
    assert categories.is_in_category(85, 37)
    assert not categories.is_in_category(1760, 37)

    listing = Listing(
        id=1,
        url="https://www.olx.ua/d/uk/obyavlenie/test-ID1.html",
        title="iPhone 15",
        description="",
        price=40000,
        currency="UAH",
        negotiable=False,
        arranged=False,
        city_id=268,
        city_name="Київ",
        region_id=25,
        business=False,
        state=State.USED,
        status="active",
        created_at=datetime.now(UTC),
        pushed_at=None,
        refreshed_at=None,
        photo_url=None,
        category_id=85,
        seller_id=10,
        seller_name="Seller",
    )

    assert parse.matches_filters(listing, Filters(category_id=37))
    assert parse.matches_filters(listing, Filters(extra_params={"region_id": "25"}))
    assert not parse.matches_filters(listing, Filters(extra_params={"region_id": "9"}))
    # Цена в фильтре в USD, объявление в UAH — не должно ошибочно отбрасываться по UAH-числу
    assert parse.matches_filters(
        listing, Filters(price_to=1200, extra_params={"currency": "USD"})
    )


def test_storage_migrates_old_schema_and_persists_extra_params(tmp_path: Path):
    db_file = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_file)
    conn.execute(
        """
        CREATE TABLE watches (
            id INTEGER PRIMARY KEY,
            query TEXT NOT NULL,
            price_from INTEGER,
            price_to INTEGER,
            city_id INTEGER,
            city_name TEXT,
            category_id INTEGER,
            state TEXT,
            owner_type TEXT,
            stop_words TEXT NOT NULL DEFAULT '[]',
            poll_mode TEXT NOT NULL DEFAULT 'fast',
            notify_mode TEXT NOT NULL DEFAULT 'new',
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            last_polled_at TEXT,
            last_found_at TEXT
        )
        """
    )
    conn.commit()
    conn.close()

    storage.init_db(db_file)
    filters = Filters(
        category_id=1760,
        city_id=62,
        price_to=15000,
        extra_params={"currency": "UAH", "filter_enum_number_of_rooms_string": ["odnokomnatnye"]},
    )
    url = "https://www.olx.ua/uk/nedvizhimost/kvartiry/dolgosrochnaya-arenda-kvartir/odessa/"
    watch = storage.add_watch("", filters, PollMode.FAST, NotifyMode.NEW, source_url=url)

    loaded = storage.list_watches(enabled_only=False)[0]
    assert loaded.id == watch.id
    assert loaded.query == ""
    assert loaded.source_url == url
    assert loaded.filters.extra_params == filters.extra_params
    assert loaded.display_label != ""
    card = texts.watch_card(loaded)
    assert "Ссылка OLX" in card
    assert "odnokomnatnye" in card


@pytest.mark.asyncio
async def test_bot_addurl_quick_save_flow(tmp_path: Path):
    storage.init_db(tmp_path / "bot.db")
    state = FakeState()
    url = "https://www.olx.ua/uk/nedvizhimost/kvartiry/dolgosrochnaya-arenda-kvartir/odessa/"
    parsed = url_parser.ParsedOlxUrl(
        url=url,
        query="",
        filters=Filters(
            category_id=1760,
            city_id=62,
            price_to=15000,
            extra_params={"filter_enum_number_of_rooms_string": ["odnokomnatnye"]},
        ),
    )

    msg = MagicMock()
    msg.text = f"/addurl {url}"
    msg.answer = AsyncMock()

    with (
        patch("olx.url_parser.resolve_olx_url", return_value=parsed),
        patch("olx.api.search_raw", return_value={"data": [{"id": 1}, {"id": 2}]}),
    ):
        await bot.cmd_addurl(msg, state)

    assert state.state == bot.AddUrl.confirm
    assert state.data["category_id"] == 1760
    assert state.data["source_url"] == url

    call = SimpleNamespace(
        data="urlgo:fast",
        message=SimpleNamespace(edit_text=AsyncMock(), answer=AsyncMock()),
        answer=AsyncMock(),
    )
    await bot.addurl_confirm(call, state)

    watches = storage.list_watches(enabled_only=False)
    assert len(watches) == 1
    assert watches[0].source_url == url
    assert watches[0].filters.category_id == 1760
    assert watches[0].filters.extra_params == {
        "filter_enum_number_of_rooms_string": ["odnokomnatnye"]
    }
    assert isinstance(Watch(id=1, query="", filters=Filters()).display_label, str)
