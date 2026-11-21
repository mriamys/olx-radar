"""Разбор поисковых ссылок olx.ua в параметры API /api/v1/offers/.

OLX при рендеринге страницы поиска сам вычисляет точный словарь параметров API
и кладёт его в window.__PRERENDERED_STATE__ -> listing.listing.params.
Это позволяет поддержать любые разделы, области, районы и специфичные фильтры
категории (комнаты, память, пробег и т.д.) без ручного поддержания маппинга слагов.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse, urlunparse

from olx.errors import SchemaError
from olx.models import Filters, OwnerType, State
from olx.transport import fetch

_ALLOWED_HOSTS = {"olx.ua", "www.olx.ua", "m.olx.ua"}

# Служебные ключи выдачи, которые не являются фильтрами поиска (пагинацию и
# сортировку по дате монитор задаёт сам в api.build_search_url).
_IGNORED_API_KEYS = {
    "offset",
    "limit",
    "sort_by",
    "order",
    "page",
    "query",
    "filter_refiners",
    "suggest_filters",
    "sl",
    "facets",
}


@dataclass(frozen=True)
class ParsedOlxUrl:
    url: str
    query: str
    filters: Filters


def is_olx_url(text: str) -> bool:
    """Быстрая проверка, похоже ли сообщение на ссылку olx.ua."""
    cleaned = text.strip()
    if not cleaned.startswith(("http://", "https://")):
        return False
    parsed = urlparse(cleaned)
    return (parsed.hostname or "").lower() in _ALLOWED_HOSTS


def normalize_olx_url(raw: str) -> str:
    """Валидирует и приводит ссылку olx.ua к каноничному https://www.olx.ua/..."""
    url = raw.strip()
    if not url:
        raise ValueError("Пустая ссылка.")
    if not url.startswith(("http://", "https://")):
        raise ValueError(
            "Нужна полная ссылка на поиск OLX, начинающаяся с https://www.olx.ua/…"
        )

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in _ALLOWED_HOSTS:
        raise ValueError("Поддерживаются только ссылки с olx.ua.")

    path_lower = parsed.path.lower()
    if "/obyavlenie/" in path_lower or "/ad/" in path_lower:
        raise ValueError(
            "Это ссылка на конкретное объявление, а нужна ссылка на поиск или категорию OLX."
        )

    return urlunparse(("https", "www.olx.ua", parsed.path or "/", "", parsed.query, ""))


def extract_prerendered_params(page_html: str) -> dict[str, Any]:
    """Извлекает listing.listing.params из SSR-состояния страницы OLX."""
    marker = "window.__PRERENDERED_STATE__"
    idx = page_html.find(marker)
    if idx == -1:
        raise SchemaError("На странице OLX не найдено состояние поиска (__PRERENDERED_STATE__).")

    quote = page_html.find('"', idx + len(marker))
    if quote == -1:
        raise SchemaError("Не удалось найти JSON-строку __PRERENDERED_STATE__.")

    try:
        raw_json_str, _ = json.JSONDecoder().raw_decode(page_html, quote)
        state = json.loads(raw_json_str)
    except (json.JSONDecodeError, TypeError) as e:
        raise SchemaError(f"Повреждённый JSON в __PRERENDERED_STATE__: {e}") from e

    listing_block = (state.get("listing") or {}).get("listing") or {}
    params = listing_block.get("params")
    if not isinstance(params, dict):
        raise SchemaError("Страница OLX не содержит параметров выдачи (возможно, не поиск).")
    return params


def _to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).strip()))
    except (ValueError, TypeError):
        return None


def params_to_query_and_filters(params: dict[str, Any]) -> tuple[str, Filters]:
    """Преобразует словарь params из OLX в (query, Filters)."""
    query = str(params.get("query") or "").strip()

    price_from = _to_int(params.get("filter_float_price:from"))
    price_to = _to_int(params.get("filter_float_price:to"))
    city_id = _to_int(params.get("city_id"))
    category_id = _to_int(params.get("category_id"))

    owner_raw = params.get("owner_type") or params.get("private_business")
    owner_type: OwnerType | None = None
    allowed_owners = {OwnerType.PRIVATE.value, OwnerType.BUSINESS.value}
    if isinstance(owner_raw, str) and owner_raw in allowed_owners:
        owner_type = OwnerType(owner_raw)

    state: State | None = None
    extra: dict[str, str | list[str]] = {}

    raw_state = params.get("filter_enum_state")
    if isinstance(raw_state, list) and len(raw_state) == 1 and raw_state[0] in {"new", "used"}:
        state = State(raw_state[0])
    elif isinstance(raw_state, str) and raw_state in {"new", "used"}:
        state = State(raw_state)
    elif isinstance(raw_state, list) and raw_state:
        extra["filter_enum_state"] = [str(v) for v in raw_state]

    consumed = _IGNORED_API_KEYS | {
        "filter_float_price:from",
        "filter_float_price:to",
        "city_id",
        "category_id",
        "owner_type",
        "private_business",
        "filter_enum_state",
    }

    for key, value in params.items():
        if key in consumed or value is None or value == "":
            continue
        if isinstance(value, list):
            cleaned = [str(v) for v in value if v is not None and str(v) != ""]
            if cleaned:
                extra[key] = cleaned
        elif isinstance(value, bool):
            extra[key] = "true" if value else "false"
        elif isinstance(value, (str, int, float)):
            extra[key] = str(value)

    filters = Filters(
        price_from=price_from,
        price_to=price_to,
        city_id=city_id,
        category_id=category_id,
        state=state,
        owner_type=owner_type,
        extra_params=extra,
    )
    return query, filters


def resolve_olx_url(raw_url: str, *, proxy: str | None = None) -> ParsedOlxUrl:
    """Загружает страницу поиска OLX и возвращает готовые (query, Filters)."""
    url = normalize_olx_url(raw_url)
    page_html = fetch(url, proxy=proxy).decode("utf-8", errors="ignore")
    params = extract_prerendered_params(page_html)
    query, filters = params_to_query_and_filters(params)
    if not query and not any(
        [
            filters.price_from is not None,
            filters.price_to is not None,
            filters.city_id is not None,
            filters.category_id is not None,
            filters.state is not None,
            filters.owner_type is not None,
            bool(filters.extra_params),
        ]
    ):
        raise ValueError(
            "В этой ссылке нет ни поискового запроса, ни фильтров/категории. "
            "Откройте нужную категорию или поиск на OLX и скопируйте ссылку."
        )
    return ParsedOlxUrl(url=url, query=query, filters=filters)
