"""DataUpdateCoordinator for ING Stocks Plus."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
import socket
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    API_FALLBACK_HEADER_URLS,
    API_HEADER_URL,
    API_KEYFIGURES_URL,
    DOMAIN,
    INSTRUMENT_TYPE_ETF,
    INSTRUMENT_TYPE_STOCK,
)

_LOGGER = logging.getLogger(__name__)


def _normalize_header_payload(payload: Any) -> dict[str, Any] | None:
    """Normalize ING instrument-header / instrumentheader payload to a single dict."""
    if isinstance(payload, list):
        if not payload:
            return None
        first = payload[0]
        return first if isinstance(first, dict) else None

    if isinstance(payload, dict):
        for list_key in ("items", "instruments", "results", "data"):
            nested_list = payload.get(list_key)
            if isinstance(nested_list, list) and nested_list:
                first = nested_list[0]
                if isinstance(first, dict):
                    return first
        return payload

    return None


def _detect_instrument_type(header: dict[str, Any]) -> str:
    """Detect whether the instrument is an ETF/Fund or a Stock from API payload."""
    raw_type = str(
        header.get("instrumentType")
        or header.get("assetClass")
        or header.get("securityType")
        or header.get("type")
        or ""
    ).lower()
    name = str(header.get("name") or header.get("title") or "").lower()

    if any(k in raw_type for k in ("etf", "fund", "fonds", "etc", "etn")) or any(
        k in name for k in ("etf", "ucits", "etc", "etn", "fonds", "fund")
    ):
        return INSTRUMENT_TYPE_ETF
    return INSTRUMENT_TYPE_STOCK


def _extract_price(payload: dict[str, Any]) -> Any:
    """Extract price across ING instrument-header / fund / ETF / share payloads."""
    for key in ("price", "lastPrice", "nav", "issuePrice", "currentPrice", "bidPrice"):
        if payload.get(key) is not None:
            return payload.get(key)
    for nested_key in ("quote", "prices", "instrument", "header"):
        nested = payload.get(nested_key)
        if isinstance(nested, dict):
            for key in ("price", "lastPrice", "nav", "currentPrice"):
                if nested.get(key) is not None:
                    return nested.get(key)
    return None


def _extract_currency(payload: dict[str, Any]) -> str:
    """Extract currency sign/symbol across ING payloads."""
    for key in ("currencySign", "currency", "currencyIsoCode"):
        val = payload.get(key)
        if val:
            return str(val)
    for nested_key in ("quote", "instrument"):
        nested = payload.get(nested_key)
        if isinstance(nested, dict):
            for key in ("currencySign", "currency", "currencyIsoCode"):
                if nested.get(key):
                    return str(nested.get(key))
    return "€"


class INGStocksCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator to fetch instrument data from ING API."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        isin: str,
        update_interval: timedelta,
    ) -> None:
        """Initialize the coordinator."""
        self.isin = isin
        self.display_name: str | None = None
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{isin}",
            update_interval=update_interval,
        )

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data from ING API endpoints with fallback support."""
        header_url = API_HEADER_URL.format(isin=self.isin)
        keyfigures_url = API_KEYFIGURES_URL.format(isin=self.isin)

        # Force IPv4 to avoid DNS/routing issues on some HAOS setups
        session = async_get_clientsession(self.hass, family=socket.AF_INET)
        timeout = aiohttp.ClientTimeout(total=20)
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Origin": "https://wertpapiere.ing.de",
            "Referer": "https://wertpapiere.ing.de/",
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
        }

        try:
            header_task = asyncio.create_task(
                self._fetch_header_with_fallback(session, header_url, headers, timeout)
            )
            keyfigures_task = asyncio.create_task(
                self._fetch_json(session, keyfigures_url, headers, timeout, allow_404=True)
            )
            header, keyfigures = await asyncio.gather(header_task, keyfigures_task)
        except UpdateFailed:
            raise
        except Exception as err:
            raise UpdateFailed(f"Unexpected error fetching {self.isin}: {err}") from err

        if not isinstance(header, dict):
            raise UpdateFailed(f"Invalid instrument header response for {self.isin}")

        price = _extract_price(header)
        if price is None:
            raise UpdateFailed(f"No price returned in instrument data for {self.isin}")

        keyfigures_available = isinstance(keyfigures, dict) and bool(keyfigures)
        kf = keyfigures if isinstance(keyfigures, dict) else {}

        change_percent = (
            header.get("changePercent")
            if header.get("changePercent") is not None
            else header.get("performancePercent")
        )
        change_absolute = (
            header.get("changeAbsolute")
            if header.get("changeAbsolute") is not None
            else header.get("performanceAbsolute")
        )
        last_update = (
            header.get("priceChangeDate")
            or header.get("lastUpdate")
            or header.get("date")
            or header.get("navDate")
        )

        return {
            "name": header.get("name") or header.get("title") or header.get("instrumentName"),
            "isin": header.get("isin") or self.isin,
            "currency": _extract_currency(header),
            "currency_iso": header.get("currencyIsoCode") or "EUR",
            "change_percent": change_percent,
            "change_absolute": change_absolute,
            "exchange": header.get("exchangeName") or header.get("marketName") or "ING",
            "last_update": last_update,
            "price": price,
            "detected_instrument_type": _detect_instrument_type(header),
            "keyfigures_available": keyfigures_available,
            "dividend_yield": kf.get("dividendYield"),
            "dividend_per_share": kf.get("dividendPerShare"),
            "price_earnings_ratio": kf.get("priceEarningsRatio"),
            "market_capitalization": kf.get("marketCapitalization"),
            "market_cap_currency": kf.get("marketCapitalizationCurrencyIsoCode"),
            "52w_low": kf.get("fiftyTwoWeekLow"),
            "52w_high": kf.get("fiftyTwoWeekHigh"),
        }

    async def _fetch_header_with_fallback(
        self,
        session: aiohttp.ClientSession,
        primary_url: str,
        headers: dict[str, str],
        timeout: aiohttp.ClientTimeout,
    ) -> dict[str, Any]:
        """Try new /api/v1/instrument-header endpoint first, then legacy fallbacks."""
        candidate_urls = [primary_url] + [
            tmpl.format(isin=self.isin) for tmpl in API_FALLBACK_HEADER_URLS
        ]
        last_err: UpdateFailed | None = None

        for idx, url in enumerate(candidate_urls):
            try:
                raw = await self._fetch_json(session, url, headers, timeout, allow_404=False)
                data = _normalize_header_payload(raw)
                if isinstance(data, dict) and _extract_price(data) is not None:
                    if idx > 0:
                        _LOGGER.debug("Resolved %s via fallback endpoint %s", self.isin, url)
                    return data
            except UpdateFailed as err:
                last_err = err
                if idx < len(candidate_urls) - 1:
                    _LOGGER.debug("Endpoint failed for %s at %s (%s), trying next", self.isin, url, err)
                    continue
                raise

        if last_err is not None:
            raise last_err
        raise UpdateFailed(f"instrument-header HTTP 404 for {self.isin}")

    async def _fetch_json(
        self,
        session: aiohttp.ClientSession,
        url: str,
        headers: dict[str, str],
        timeout: aiohttp.ClientTimeout,
        *,
        allow_404: bool,
    ) -> Any:
        """Perform an HTTP GET and decode JSON."""
        try:
            async with session.get(url, headers=headers, timeout=timeout) as resp:
                if resp.status == 404 and allow_404:
                    _LOGGER.debug("Endpoint returned 404 (expected for ETFs/funds): %s", url)
                    return None
                if resp.status != 200:
                    raise UpdateFailed(f"HTTP {resp.status} for {url}")
                return await resp.json(content_type=None)
        except UpdateFailed:
            raise
        except TimeoutError as err:
            raise UpdateFailed(f"Timeout fetching {url}") from err
        except aiohttp.ClientError as err:
            raise UpdateFailed(f"Connection error fetching {url}: {err}") from err
