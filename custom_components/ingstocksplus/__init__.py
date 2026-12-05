"""The ING Stocks Plus integration."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import TypeAlias

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_ISIN, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
from .coordinator import INGStocksCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]
_LOGGER = logging.getLogger(__name__)

INGStocksConfigEntry: TypeAlias = ConfigEntry[INGStocksCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: INGStocksConfigEntry) -> bool:
    """Set up ING Stocks Plus from a config entry."""
    isin: str = entry.data[CONF_ISIN]

    if CONF_SCAN_INTERVAL in entry.options:
        scan_interval_min = int(entry.options[CONF_SCAN_INTERVAL])
        interval_source = "options"
    else:
        scan_interval_min = int(entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        interval_source = "data"

    coordinator = INGStocksCoordinator(
        hass=hass,
        entry=entry,
        isin=isin,
        update_interval=timedelta(minutes=scan_interval_min),
    )

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    _LOGGER.debug(
        "ING Stocks Plus setup: ISIN=%s, scan_interval=%s min (source=%s)",
        isin,
        scan_interval_min,
        interval_source,
    )

    entry.async_on_unload(entry.add_update_listener(_async_entry_updated))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_entry_updated(hass: HomeAssistant, entry: INGStocksConfigEntry) -> None:
    """Reload config entry when options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: INGStocksConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
