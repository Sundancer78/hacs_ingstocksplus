"""Config flow for ING Stocks Plus integration."""
from __future__ import annotations

import logging
import re
import socket
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    API_HEADER_URL,
    CONF_INSTRUMENT_TYPE,
    CONF_ISIN,
    CONF_NAME,
    CONF_QUANTITY,
    CONF_SCAN_INTERVAL,
    DEFAULT_QUANTITY,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    INSTRUMENT_TYPE_AUTO,
    INSTRUMENT_TYPE_OPTIONS,
)

_LOGGER = logging.getLogger(__name__)
ISIN_REGEX = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")


def _is_valid_isin(isin: str) -> bool:
    """Validate ISIN format and Luhn check digit."""
    if not ISIN_REGEX.match(isin):
        return False

    digits_str = "".join(
        str(ord(ch) - 55) if ch.isalpha() else ch for ch in isin
    )
    total = 0
    for idx, digit_char in enumerate(reversed(digits_str)):
        val = int(digit_char)
        if idx % 2 == 1:
            val *= 2
            if val > 9:
                val -= 9
        total += val
    return total % 10 == 0


def _build_options_schema(
    default_name: str,
    default_interval: int,
    default_type: str,
    default_quantity: float,
) -> vol.Schema:
    """Build schema shared by OptionsFlow."""
    return vol.Schema(
        {
            vol.Optional(CONF_NAME, default=default_name): TextSelector(
                TextSelectorConfig(type=TextSelectorType.TEXT)
            ),
            vol.Required(CONF_SCAN_INTERVAL, default=default_interval): NumberSelector(
                NumberSelectorConfig(min=1, max=360, step=1, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(CONF_INSTRUMENT_TYPE, default=default_type): SelectSelector(
                SelectSelectorConfig(
                    options=INSTRUMENT_TYPE_OPTIONS,
                    mode=SelectSelectorMode.DROPDOWN,
                    translation_key=CONF_INSTRUMENT_TYPE,
                )
            ),
            vol.Optional(CONF_QUANTITY, default=default_quantity): NumberSelector(
                NumberSelectorConfig(min=0, max=1_000_000_000, step="any", mode=NumberSelectorMode.BOX)
            ),
        }
    )


class INGStocksConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for ING Stocks Plus."""

    VERSION = 1

    async def _validate_isin_api(self, isin: str) -> tuple[str | None, str | None]:
        """Check if the ISIN exists at ING API (with ETF/fund fallbacks) and return (name, error_key)."""
        from .const import API_FALLBACK_HEADER_URLS
        from .coordinator import _extract_price

        candidate_urls = [API_HEADER_URL.format(isin=isin)] + [
            tmpl.format(isin=isin) for tmpl in API_FALLBACK_HEADER_URLS
        ]
        session = async_get_clientsession(self.hass, family=socket.AF_INET)
        timeout = aiohttp.ClientTimeout(total=15)
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Origin": "https://wertpapiere.ing.de",
            "Referer": "https://wertpapiere.ing.de/",
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
        }
        saw_404 = False
        try:
            for url in candidate_urls:
                async with session.get(url, headers=headers, timeout=timeout) as resp:
                    if resp.status == 404:
                        saw_404 = True
                        continue
                    if resp.status != 200:
                        return None, "cannot_connect"
                    from .coordinator import _normalize_header_payload

                    raw = await resp.json(content_type=None)
                    data = _normalize_header_payload(raw)
                    if isinstance(data, dict) and _extract_price(data) is not None:
                        return data.get("name") or data.get("title"), None
            return None, "isin_not_found" if saw_404 else "isin_not_found"
        except (TimeoutError, aiohttp.ClientError):
            return None, "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected error validating ISIN %s", isin)
            return None, "unknown"

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            isin = user_input[CONF_ISIN].strip().upper()
            name = (user_input.get(CONF_NAME) or "").strip()
            scan_interval = int(user_input.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
            instrument_type = user_input.get(CONF_INSTRUMENT_TYPE, INSTRUMENT_TYPE_AUTO)
            quantity = float(user_input.get(CONF_QUANTITY, DEFAULT_QUANTITY))

            if not _is_valid_isin(isin):
                errors[CONF_ISIN] = "invalid_isin"
            else:
                await self.async_set_unique_id(f"{DOMAIN}_{isin}")
                self._abort_if_unique_id_configured()

                api_name, api_error = await self._validate_isin_api(isin)
                if api_error:
                    errors["base"] = api_error
                else:
                    title = name or api_name or f"ING {isin}"
                    return self.async_create_entry(
                        title=title,
                        data={
                            CONF_ISIN: isin,
                            CONF_NAME: name,
                            CONF_SCAN_INTERVAL: scan_interval,
                            CONF_INSTRUMENT_TYPE: instrument_type,
                            CONF_QUANTITY: quantity,
                        },
                    )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_ISIN, default=(user_input or {}).get(CONF_ISIN, "")
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT)),
                vol.Optional(
                    CONF_NAME, default=(user_input or {}).get(CONF_NAME, "")
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT)),
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=int((user_input or {}).get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
                ): NumberSelector(
                    NumberSelectorConfig(min=1, max=360, step=1, mode=NumberSelectorMode.BOX)
                ),
                vol.Required(
                    CONF_INSTRUMENT_TYPE,
                    default=(user_input or {}).get(CONF_INSTRUMENT_TYPE, INSTRUMENT_TYPE_AUTO),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=INSTRUMENT_TYPE_OPTIONS,
                        mode=SelectSelectorMode.DROPDOWN,
                        translation_key=CONF_INSTRUMENT_TYPE,
                    )
                ),
                vol.Optional(
                    CONF_QUANTITY,
                    default=float((user_input or {}).get(CONF_QUANTITY, DEFAULT_QUANTITY)),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=0, max=1_000_000_000, step="any", mode=NumberSelectorMode.BOX
                    )
                ),
            }
        )

        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> INGStocksOptionsFlowHandler:
        """Create the options flow."""
        return INGStocksOptionsFlowHandler()


class INGStocksOptionsFlowHandler(config_entries.OptionsFlow):
    """Options flow for changing name, scan interval, instrument type, and quantity."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage the options."""
        entry = self.config_entry

        if user_input is not None:
            name = (user_input.get(CONF_NAME) or "").strip()
            scan_interval = int(user_input.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
            instrument_type = user_input.get(CONF_INSTRUMENT_TYPE, INSTRUMENT_TYPE_AUTO)
            quantity = float(user_input.get(CONF_QUANTITY, DEFAULT_QUANTITY))

            # Update entry title if custom name was set or cleared
            api_name = None
            if hasattr(entry, "runtime_data") and entry.runtime_data and entry.runtime_data.data:
                api_name = entry.runtime_data.data.get("name")
            new_title = name or api_name or f"ING {entry.data[CONF_ISIN]}"
            if entry.title != new_title:
                self.hass.config_entries.async_update_entry(entry, title=new_title)

            return self.async_create_entry(
                title="",
                data={
                    CONF_NAME: name,
                    CONF_SCAN_INTERVAL: scan_interval,
                    CONF_INSTRUMENT_TYPE: instrument_type,
                    CONF_QUANTITY: quantity,
                },
            )

        current_interval = int(
            entry.options.get(
                CONF_SCAN_INTERVAL, entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            )
        )
        current_name = str(
            entry.options.get(CONF_NAME)
            if entry.options.get(CONF_NAME) is not None
            else entry.data.get(CONF_NAME, "")
        )
        current_type = entry.options.get(
            CONF_INSTRUMENT_TYPE,
            entry.data.get(CONF_INSTRUMENT_TYPE, INSTRUMENT_TYPE_AUTO),
        )
        current_quantity = float(
            entry.options.get(CONF_QUANTITY, entry.data.get(CONF_QUANTITY, DEFAULT_QUANTITY))
        )

        schema = _build_options_schema(
            default_name=current_name,
            default_interval=current_interval,
            default_type=current_type,
            default_quantity=current_quantity,
        )

        return self.async_show_form(step_id="init", data_schema=schema)
