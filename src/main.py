"""OLX Portugal Scraper — Fast Apify Actor powered by OLX.pt public JSON API, with Apify Residential Proxy support."""

from __future__ import annotations

import asyncio
import html
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import httpx
from apify import Actor
from curl_cffi.requests import AsyncSession as CurlAsyncSession
from curl_cffi.requests.exceptions import RequestException as CurlRequestException

API_BASE = "https://www.olx.pt/api/v1/offers/"
PAGE_SIZE = 40
MAX_API_OFFSET = 1000

CATEGORY_SLUG_TO_ID: dict[str, int] = {
    "animais": 10,
    "tecnologia-e-informatica": 11,
    "desporto-e-lazer": 12,
    "moveis-casa-e-jardim": 13,
    "moda": 14,
    "imoveis": 16,
    "telemoveis-e-tablets": 25,
    "lazer": 26,
    "bebes-criancas": 99,
    "compra-venda": 185,
    "emprego": 190,
    "servicos": 191,
    "carros-motos-e-barcos": 362,
    "agricultura": 4800,
    "equipamentos-e-ferramentas": 4918,
    "pecas-e-acessorios": 5478,
}

REGION_SLUG_TO_ID: dict[str, int] = {
    "aveiro": 1,
    "beja": 2,
    "braga": 3,
    "braganca": 4,
    "castelo-branco": 5,
    "coimbra": 6,
    "evora": 7,
    "faro": 8,
    "guarda": 9,
    "leiria": 10,
    "lisboa": 11,
    "portalegre": 12,
    "porto": 13,
    "santarem": 14,
    "setubal": 15,
    "viana-do-castelo": 16,
    "vila-real": 17,
    "viseu": 18,
    "ilha-da-madeira": 31,
    "ilha-de-porto-santo": 32,
    "ilha-de-santa-maria": 41,
    "ilha-de-sao-miguel": 42,
    "ilha-terceira": 43,
    "ilha-da-graciosa": 44,
    "ilha-de-sao-jorge": 45,
    "ilha-do-pico": 46,
    "ilha-do-faial": 47,
    "ilha-das-flores": 48,
    "ilha-do-corvo": 49,
}

SORT_MAP: dict[str, str] = {
    "newest": "created_at:desc",
    "relevance": "relevance:desc",
    "price_asc": "filter_float_price:asc",
    "price_desc": "filter_float_price:desc",
}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Accept-Language": "pt-PT,pt;q=0.9,en;q=0.8",
    "Referer": "https://www.olx.pt/",
    "Origin": "https://www.olx.pt",
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Dest": "empty",
}

# Used on Apify Cloud when the run input does not include "proxyConfiguration".
DEFAULT_CLOUD_PROXY: dict[str, Any] = {
    "useApifyProxy": True,
    "apifyProxyGroups": ["RESIDENTIAL"],
    "apifyProxyCountry": "PT",
}

_BR_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
_MULTI_NL_RE = re.compile(r"\n{3,}")


def clean_description(raw: str | None) -> str | None:
    """Convert OLX HTML description snippets into clean plain text."""
    if not raw:
        return None
    text = _BR_RE.sub("\n", raw)
    text = _TAG_RE.sub("", text)
    text = html.unescape(text)
    lines = [line.strip() for line in text.splitlines()]
    text = "\n".join(lines).strip()
    return _MULTI_NL_RE.sub("\n\n", text) or None


def resolve_photo_url(photo: dict[str, Any]) -> str | None:
    """Resolve OLX CDN photo template to a direct high-resolution URL."""
    link = photo.get("link")
    if not link:
        return None
    width = photo.get("width") or 1000
    height = photo.get("height") or 1000
    return str(link).replace("{width}", str(width)).replace("{height}", str(height))


def normalize_offer(offer: dict[str, Any], scraped_at: str) -> dict[str, Any]:
    """Flatten a raw OLX.pt API offer object into a clean analytics-ready record."""
    params = offer.get("params") or []
    price_val: float | None = None
    currency: str | None = None
    price_label: str | None = None
    negotiable = False
    previous_price: float | None = None
    condition: str | None = None
    attributes: dict[str, Any] = {}

    for param in params:
        key = param.get("key")
        name = param.get("name") or key
        val = param.get("value") or {}
        if key == "price":
            raw_num = val.get("value")
            price_val = float(raw_num) if isinstance(raw_num, (int, float)) else None
            currency = val.get("currency")
            price_label = val.get("label")
            negotiable = bool(val.get("negotiable"))
            prev = val.get("previous_value")
            previous_price = float(prev) if isinstance(prev, (int, float)) else None
        elif key == "state":
            condition = val.get("label") or val.get("key")
            if name and condition is not None:
                attributes[name] = condition
        else:
            label = val.get("label")
            if label is None:
                label = val.get("key")
            if name and label is not None:
                attributes[name] = label

    location = offer.get("location") or {}
    city_obj = location.get("city") or {}
    region_obj = location.get("region") or {}
    geo = offer.get("map") or {}
    user = offer.get("user") or {}
    promo = offer.get("promotion") or {}
    contact = offer.get("contact") or {}
    category = offer.get("category") or {}
    delivery = (offer.get("delivery") or {}).get("rock") or {}

    photos = offer.get("photos") or []
    image_urls = [u for p in photos if (u := resolve_photo_url(p))]

    is_top_ad = bool(promo.get("top_ad"))
    is_highlighted = bool(promo.get("highlighted"))
    is_urgent = bool(promo.get("urgent"))

    return {
        "id": offer.get("id"),
        "url": offer.get("url"),
        "title": offer.get("title"),
        "description": clean_description(offer.get("description")),
        "price": price_val,
        "currency": currency,
        "price_label": price_label,
        "negotiable": negotiable,
        "previous_price": previous_price,
        "category_id": category.get("id"),
        "category_type": category.get("type"),
        "condition": condition,
        "region": region_obj.get("name"),
        "region_id": region_obj.get("id"),
        "city": city_obj.get("name"),
        "city_id": city_obj.get("id"),
        "latitude": geo.get("lat"),
        "longitude": geo.get("lon"),
        "seller_id": user.get("id"),
        "seller_name": user.get("name") or contact.get("name"),
        "seller_company": user.get("company_name") or None,
        "is_business": bool(offer.get("business")),
        "seller_created_at": user.get("created"),
        "seller_last_seen": user.get("last_seen"),
        "is_promoted": bool(is_top_ad or is_highlighted or is_urgent or promo.get("options")),
        "is_top_ad": is_top_ad,
        "is_urgent": is_urgent,
        "has_delivery": bool(delivery.get("active")),
        "has_phone": bool(contact.get("phone")),
        "attributes": attributes,
        "thumbnail_url": image_urls[0] if image_urls else None,
        "image_urls": image_urls,
        "image_count": len(image_urls),
        "created_at": offer.get("created_time"),
        "last_refresh_at": offer.get("last_refresh_time"),
        "valid_to_at": offer.get("valid_to_time"),
        "status": offer.get("status"),
        "scraped_at": scraped_at,
    }


def parse_start_url(url: str) -> dict[str, Any]:
    """Translate an OLX.pt search URL into OLX API query parameters."""
    parsed = urlparse(url)
    params: dict[str, Any] = {}
    segments = [unquote(s).strip("/") for s in parsed.path.split("/") if s.strip("/")]

    for seg in segments:
        if seg.startswith("q-"):
            params["query"] = seg[2:].replace("-", " ")
        elif seg in CATEGORY_SLUG_TO_ID and "category_id" not in params:
            params["category_id"] = CATEGORY_SLUG_TO_ID[seg]
        elif seg in REGION_SLUG_TO_ID and "region_id" not in params:
            params["region_id"] = REGION_SLUG_TO_ID[seg]

    qs = parse_qs(parsed.query)
    for k, vals in qs.items():
        if not vals:
            continue
        val = vals[0]
        if k == "search[order]":
            params["sort_by"] = val
        elif k.startswith("search[") and k.endswith("]"):
            inner = k[len("search[") : -1]
            params[inner] = val
        elif k in ("query", "category_id", "region_id", "city_id", "owner_type", "sort_by"):
            params[k] = val

    return params


class HttpSession:
    """Holds the active HTTP clients and rotates the proxy IP when OLX.pt blocks a request.

    OLX.pt (CloudFront) rejects the TLS fingerprint of plain Python HTTP clients such as
    httpx with HTTP 403, even from residential IPs. Requests are therefore sent with
    curl_cffi, which uses a browser-compatible TLS fingerprint. An httpx.AsyncClient is
    kept as a fallback in case curl_cffi itself fails at the transport level.
    """

    def __init__(self, proxy_config: Any | None) -> None:
        self.proxy_config = proxy_config
        self.proxy_url: str | None = None
        self.client: httpx.AsyncClient | None = None
        self.curl: CurlAsyncSession | None = None

    async def _build_clients(self) -> None:
        timeout = 30.0 if self.proxy_config is not None else 20.0
        self.proxy_url = None
        if self.proxy_config is not None:
            self.proxy_url = await self.proxy_config.new_url()

        httpx_kwargs: dict[str, Any] = {
            "headers": DEFAULT_HEADERS,
            "timeout": httpx.Timeout(timeout),
            "follow_redirects": True,
        }
        curl_kwargs: dict[str, Any] = {
            "headers": DEFAULT_HEADERS,
            "timeout": timeout,
            "allow_redirects": True,
            "impersonate": "chrome",
        }
        if self.proxy_url:
            # httpx >= 0.26 and curl_cffi both use the singular "proxy=" argument.
            httpx_kwargs["proxy"] = self.proxy_url
            curl_kwargs["proxy"] = self.proxy_url
        self.client = httpx.AsyncClient(**httpx_kwargs)
        self.curl = CurlAsyncSession(**curl_kwargs)

    async def _close_clients(self) -> None:
        if self.curl is not None:
            await self.curl.close()
            self.curl = None
        if self.client is not None:
            await self.client.aclose()
            self.client = None

    async def open(self) -> None:
        await self._build_clients()

    async def rotate(self) -> None:
        """Switch to a fresh proxy URL with fresh HTTP clients (no-op without a proxy)."""
        if self.proxy_config is None:
            return
        await self._close_clients()
        await self._build_clients()
        Actor.log.info("Rotated to a fresh proxy session.")

    async def get(self, url: str, params: dict[str, Any]) -> Any:
        """GET a URL, preferring curl_cffi and falling back to httpx on transport errors."""
        assert self.curl is not None and self.client is not None
        try:
            return await self.curl.get(url, params=params)
        except CurlRequestException as exc:
            Actor.log.warning(
                f"curl_cffi request failed ({type(exc).__name__}: {exc}); falling back to httpx."
            )
            return await self.client.get(url, params=params)

    async def aclose(self) -> None:
        await self._close_clients()


async def fetch_page(
    session: HttpSession,
    params: dict[str, Any],
    max_retries: int = 6,
) -> dict[str, Any]:
    """Fetch one page from OLX.pt API with exponential backoff, rotating proxy on 403/429."""
    last_err: Exception | None = None
    for attempt in range(max_retries):
        wait = min(1.5 * (2**attempt), 15.0)
        try:
            assert session.client is not None
            resp = await session.get(API_BASE, params=params)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (403, 429):
                last_err = RuntimeError(f"HTTP {resp.status_code}")
                if session.proxy_config is not None:
                    Actor.log.warning(
                        f"OLX API returned HTTP {resp.status_code}; rotating proxy and retrying in {wait:.1f}s..."
                    )
                    await session.rotate()
                else:
                    Actor.log.warning(
                        f"OLX API returned HTTP {resp.status_code}; retrying in {wait:.1f}s..."
                    )
                await asyncio.sleep(wait)
                continue
            if resp.status_code in (500, 502, 503, 504):
                Actor.log.warning(
                    f"OLX API returned HTTP {resp.status_code}; retrying in {wait:.1f}s..."
                )
                await asyncio.sleep(wait)
                continue
            resp.raise_for_status()
        except (httpx.HTTPError, CurlRequestException, ValueError) as exc:
            last_err = exc
            Actor.log.warning(f"Request error ({type(exc).__name__}: {exc}); retrying in {wait:.1f}s...")
            # Proxy/connection failures: try a fresh proxy IP on the next attempt.
            if session.proxy_config is not None and isinstance(
                exc, (httpx.TransportError, CurlRequestException)
            ):
                try:
                    await session.rotate()
                except Exception as rot_exc:  # noqa: BLE001
                    Actor.log.warning(f"Proxy rotation failed: {rot_exc}")
            await asyncio.sleep(wait)
    raise RuntimeError(f"Failed to fetch OLX API after {max_retries} attempts: {last_err}")


async def setup_proxy(actor_input: dict[str, Any]) -> Any | None:
    """Create an Apify Proxy configuration from input, defaulting to Residential PT on Apify Cloud."""
    proxy_input = actor_input.get("proxyConfiguration")
    if proxy_input is None and Actor.is_at_home():
        proxy_input = dict(DEFAULT_CLOUD_PROXY)
        Actor.log.info(
            "No proxyConfiguration in input; defaulting to Apify Residential Proxy (Portugal) on Apify Cloud."
        )
    if not proxy_input:
        return None
    if not isinstance(proxy_input, dict):
        Actor.log.warning("proxyConfiguration must be an object; ignoring it and using direct requests.")
        return None
    try:
        return await Actor.create_proxy_configuration(actor_proxy_input=proxy_input)
    except Exception as exc:  # noqa: BLE001
        if Actor.is_at_home():
            raise
        Actor.log.warning(f"Could not set up proxy ({exc}); falling back to direct requests.")
        return None


def build_jobs(actor_input: dict[str, Any]) -> list[dict[str, Any]]:
    """Build list of API parameter dictionaries from Actor input."""
    jobs: list[dict[str, Any]] = []
    start_urls = actor_input.get("startUrls") or []
    for entry in start_urls:
        url = entry.get("url") if isinstance(entry, dict) else str(entry)
        if url and "olx.pt" in url:
            jobs.append(parse_start_url(url))

    if not jobs:
        base: dict[str, Any] = {}
        query = (actor_input.get("query") or "").strip()
        if query:
            base["query"] = query

        custom_cat_id = actor_input.get("categoryId")
        category_slug = (actor_input.get("category") or "all").strip().lower()
        if custom_cat_id:
            base["category_id"] = int(custom_cat_id)
        elif category_slug != "all" and category_slug in CATEGORY_SLUG_TO_ID:
            base["category_id"] = CATEGORY_SLUG_TO_ID[category_slug]

        region_slug = (actor_input.get("region") or "all").strip().lower()
        if region_slug != "all" and region_slug in REGION_SLUG_TO_ID:
            base["region_id"] = REGION_SLUG_TO_ID[region_slug]

        min_price = actor_input.get("minPrice")
        if min_price is not None:
            base["filter_float_price:from"] = min_price

        max_price = actor_input.get("maxPrice")
        if max_price is not None:
            base["filter_float_price:to"] = max_price

        owner_type = (actor_input.get("ownerType") or "all").strip().lower()
        if owner_type in ("private", "business"):
            base["owner_type"] = owner_type

        sort_key = (actor_input.get("sortBy") or "newest").strip().lower()
        if sort_key in SORT_MAP:
            base["sort_by"] = SORT_MAP[sort_key]

        jobs.append(base)

    return jobs


async def main() -> None:
    """Actor entry point."""
    async with Actor:
        actor_input = await Actor.get_input() or {}
        max_items = max(1, min(int(actor_input.get("maxItems", 50)), 5000))
        include_promoted = bool(actor_input.get("includePromoted", True))
        jobs = build_jobs(actor_input)
        proxy_config = await setup_proxy(actor_input)

        Actor.log.info(
            f"Starting OLX Portugal Scraper | jobs={len(jobs)} | maxItems={max_items} | includePromoted={include_promoted} | proxy={'on' if proxy_config is not None else 'off'}"
        )
        if proxy_config is not None:
            Actor.log.info("Using proxy for OLX.pt requests.")
        else:
            Actor.log.info("Proxy disabled; sending direct requests to OLX.pt.")

        seen_ids: set[int] = set()
        total_pushed = 0
        pages_fetched = 0
        visible_totals: list[int] = []
        scraped_at = datetime.now(timezone.utc).isoformat()

        session = HttpSession(proxy_config)
        await session.open()
        try:
            for job_idx, base_params in enumerate(jobs, start=1):
                if total_pushed >= max_items:
                    break

                offset = 0
                Actor.log.info(f"Running job {job_idx}/{len(jobs)} with params={base_params}")

                while total_pushed < max_items and offset < MAX_API_OFFSET:
                    remaining = max_items - total_pushed
                    limit = min(PAGE_SIZE, remaining)
                    req_params = {**base_params, "offset": offset, "limit": limit}

                    payload = await fetch_page(session, req_params)
                    pages_fetched += 1

                    metadata = payload.get("metadata") or {}
                    if offset == 0 and isinstance(metadata.get("visible_total_count"), int):
                        visible_totals.append(metadata["visible_total_count"])

                    offers = payload.get("data") or []
                    if not offers:
                        break

                    batch: list[dict[str, Any]] = []
                    for offer in offers:
                        oid = offer.get("id")
                        if not isinstance(oid, int) or oid in seen_ids:
                            continue
                        record = normalize_offer(offer, scraped_at)
                        if not include_promoted and record["is_promoted"]:
                            continue
                        seen_ids.add(oid)
                        batch.append(record)
                        if total_pushed + len(batch) >= max_items:
                            break

                    if batch:
                        await Actor.push_data(batch)
                        total_pushed += len(batch)
                        Actor.log.info(
                            f"Pushed {len(batch)} listings (total {total_pushed}/{max_items}, offset={offset})"
                        )

                    links = payload.get("links") or {}
                    if not links.get("next"):
                        break

                    offset += PAGE_SIZE
                    await asyncio.sleep(0.25)
        finally:
            await session.aclose()

        run_stats = {
            "total_listings_scraped": total_pushed,
            "pages_fetched": pages_fetched,
            "jobs_executed": len(jobs),
            "olx_visible_total_counts": visible_totals,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        await Actor.set_value("RUN_STATS", run_stats)
        Actor.log.info(f"Finished OLX Portugal Scraper: {run_stats}")
