"""Sensor platform for ING Stocks Plus."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import logging
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import INGStocksConfigEntry
from .const import (
    CONF_INSTRUMENT_TYPE,
    CONF_NAME,
    CONF_QUANTITY,
    DEFAULT_QUANTITY,
    DOMAIN,
    INSTRUMENT_TYPE_AUTO,
    INSTRUMENT_TYPE_ETF,
)
from .coordinator import INGStocksCoordinator

_LOGGER = logging.getLogger(__name__)


def _safe_float(value: Any) -> float | None:
    """Convert value safely to float."""
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _get_quantity(entry: INGStocksConfigEntry) -> float:
    """Return configured quantity from options or data."""
    raw = entry.options.get(CONF_QUANTITY, entry.data.get(CONF_QUANTITY, DEFAULT_QUANTITY))
    try:
        qf = float(raw)
        return qf if qf >= 0 else 0.0
    except (TypeError, ValueError):
        return 0.0


def _resolve_instrument_type(configured_type: str, data: dict[str, Any]) -> str:
    """Resolve 'auto' to detected instrument type."""
    if configured_type == INSTRUMENT_TYPE_AUTO:
        return data.get("detected_instrument_type") or INSTRUMENT_TYPE_AUTO
    return configured_type


@dataclass(frozen=True, kw_only=True)
class INGStockSensorDescription(SensorEntityDescription):
    """Describes an ING Stocks Plus sensor entity."""

    precision: int | None = None
    is_monetary: bool = False
    is_market_cap: bool = False


SENSOR_DESCRIPTIONS: tuple[INGStockSensorDescription, ...] = (
    INGStockSensorDescription(
        key="price",
        translation_key="price",
        device_class=SensorDeviceClass.MONETARY,
        is_monetary=True,
        precision=2,
    ),
    INGStockSensorDescription(
        key="change_percent",
        translation_key="change_percent",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        precision=2,
    ),
    INGStockSensorDescription(
        key="change_absolute",
        translation_key="change_absolute",
        device_class=SensorDeviceClass.MONETARY,
        is_monetary=True,
        precision=3,
    ),
    INGStockSensorDescription(
        key="dividend_yield",
        translation_key="dividend_yield",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        precision=4,
    ),
    INGStockSensorDescription(
        key="dividend_per_share",
        translation_key="dividend_per_share",
        device_class=SensorDeviceClass.MONETARY,
        is_monetary=True,
        precision=3,
    ),
    INGStockSensorDescription(
        key="price_earnings_ratio",
        translation_key="price_earnings_ratio",
        state_class=SensorStateClass.MEASUREMENT,
        precision=2,
    ),
    INGStockSensorDescription(
        key="market_capitalization",
        translation_key="market_capitalization",
        device_class=SensorDeviceClass.MONETARY,
        is_market_cap=True,
        precision=0,
    ),
    INGStockSensorDescription(
        key="52w_low",
        translation_key="52w_low",
        device_class=SensorDeviceClass.MONETARY,
        is_monetary=True,
        precision=3,
    ),
    INGStockSensorDescription(
        key="52w_high",
        translation_key="52w_high",
        device_class=SensorDeviceClass.MONETARY,
        is_monetary=True,
        precision=3,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: INGStocksConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up ING Stocks Plus sensors based on a config entry."""
    coordinator = entry.runtime_data

    custom_name = entry.options.get(CONF_NAME, entry.data.get(CONF_NAME))
    if custom_name:
        coordinator.display_name = custom_name
    else:
        coordinator.display_name = (coordinator.data or {}).get("name") or entry.title

    configured_type = entry.options.get(
        CONF_INSTRUMENT_TYPE,
        entry.data.get(CONF_INSTRUMENT_TYPE, INSTRUMENT_TYPE_AUTO),
    )

    entities: list[SensorEntity] = [
        INGStockValueSensor(coordinator, entry, configured_type, description)
        for description in SENSOR_DESCRIPTIONS
    ]

    entities.append(INGStockLastUpdateSensor(coordinator, entry))
    entities.append(INGStockMarketCapCurrencySensor(coordinator, entry, configured_type))

    if _get_quantity(entry) > 0:
        entities.append(INGStockPositionValueSensor(coordinator, entry, configured_type))

    async_add_entities(entities)


class INGStockBaseSensor(CoordinatorEntity[INGStocksCoordinator], SensorEntity):
    """Base class for ING Stocks Plus sensors."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: INGStocksCoordinator,
        entry: INGStocksConfigEntry,
    ) -> None:
        """Initialize the base sensor."""
        super().__init__(coordinator)
        self.entry = entry

    @property
    def available(self) -> bool:
        """Return True if coordinator succeeded and price is present."""
        return (
            super().available
            and (self.coordinator.data or {}).get("price") is not None
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return device information linking all entities of an ISIN."""
        data = self.coordinator.data or {}
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.isin)},
            name=self.coordinator.display_name or data.get("name") or self.entry.title,
            manufacturer="ING",
            model=self.coordinator.isin,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=f"https://wertpapiere.ing.de/Investieren/Aktie/Charts/{self.coordinator.isin}",
        )


class INGStockValueSensor(INGStockBaseSensor):
    """Numeric value sensor for ING Stocks Plus."""

    entity_description: INGStockSensorDescription

    def __init__(
        self,
        coordinator: INGStocksCoordinator,
        entry: INGStocksConfigEntry,
        configured_type: str,
        description: INGStockSensorDescription,
    ) -> None:
        """Initialize the value sensor."""
        super().__init__(coordinator, entry)
        self.entity_description = description
        self.configured_type = configured_type
        self._attr_unique_id = f"{DOMAIN}_{coordinator.isin}_{description.key}"

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return dynamic currency unit from API when applicable."""
        data = self.coordinator.data or {}
        if self.entity_description.is_market_cap:
            return data.get("market_cap_currency") or data.get("currency") or "€"
        if self.entity_description.is_monetary:
            return data.get("currency") or "€"
        return self.entity_description.native_unit_of_measurement

    @property
    def icon(self) -> str | None:
        """Return dynamic Material Design icon."""
        data = self.coordinator.data or {}
        key = self.entity_description.key

        if key == "price":
            effective_type = _resolve_instrument_type(self.configured_type, data)
            return "mdi:chart-areaspline" if effective_type == INSTRUMENT_TYPE_ETF else "mdi:chart-line"

        if key in ("change_percent", "change_absolute"):
            val = _safe_float(data.get(key))
            if val is None or val == 0:
                return "mdi:trending-neutral"
            return "mdi:trending-up" if val > 0 else "mdi:trending-down"

        if key == "dividend_yield":
            return "mdi:cash-percent"
        if key == "dividend_per_share":
            return "mdi:cash"
        if key == "price_earnings_ratio":
            return "mdi:calculator-variant"
        if key == "market_capitalization":
            return "mdi:bank"
        if key in ("52w_low", "52w_high"):
            return "mdi:arrow-expand-vertical"

        return "mdi:finance"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional attributes (full set on price sensor, concise on others)."""
        data = self.coordinator.data or {}
        effective_type = _resolve_instrument_type(self.configured_type, data)
        quantity = _get_quantity(self.entry)

        if self.entity_description.key == "price":
            return {
                "name": data.get("name"),
                "isin": data.get("isin"),
                "currency": data.get("currency"),
                "change_percent": data.get("change_percent"),
                "change_absolute": data.get("change_absolute"),
                "exchange": data.get("exchange"),
                "last_update": data.get("last_update"),
                "dividend_yield": data.get("dividend_yield"),
                "dividend_per_share": data.get("dividend_per_share"),
                "price_earnings_ratio": data.get("price_earnings_ratio"),
                "market_capitalization": data.get("market_capitalization"),
                "market_cap_currency": data.get("market_cap_currency"),
                "52w_low": data.get("52w_low"),
                "52w_high": data.get("52w_high"),
                "instrument_type_selected": self.configured_type,
                "instrument_type_effective": effective_type,
                "quantity": quantity,
            }

        return {
            "isin": data.get("isin"),
            "exchange": data.get("exchange"),
            "instrument_type_effective": effective_type,
        }

    @property
    def native_value(self) -> float | int | None:
        """Return formatted state value."""
        raw = (self.coordinator.data or {}).get(self.entity_description.key)
        val = _safe_float(raw)
        if val is None:
            return None
        precision = self.entity_description.precision
        if precision is not None:
            rounded = round(val, precision)
            return int(rounded) if precision == 0 else rounded
        return val


class INGStockMarketCapCurrencySensor(INGStockBaseSensor):
    """Diagnostic sensor for market capitalization currency."""

    _attr_translation_key = "market_cap_currency"
    _attr_icon = "mdi:currency-sign"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: INGStocksCoordinator,
        entry: INGStocksConfigEntry,
        configured_type: str,
    ) -> None:
        """Initialize the currency sensor."""
        super().__init__(coordinator, entry)
        self.configured_type = configured_type
        self._attr_unique_id = f"{DOMAIN}_{coordinator.isin}_market_cap_currency"

    @property
    def native_value(self) -> str | None:
        """Return currency ISO code."""
        val = (self.coordinator.data or {}).get("market_cap_currency")
        return str(val) if val is not None else None


class INGStockPositionValueSensor(INGStockBaseSensor):
    """Calculated position value sensor (price * quantity)."""

    _attr_translation_key = "position_value"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_icon = "mdi:briefcase"

    def __init__(
        self,
        coordinator: INGStocksCoordinator,
        entry: INGStocksConfigEntry,
        configured_type: str,
    ) -> None:
        """Initialize the position value sensor."""
        super().__init__(coordinator, entry)
        self.configured_type = configured_type
        self._attr_unique_id = f"{DOMAIN}_{coordinator.isin}_position_value"

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return currency unit from API."""
        return (self.coordinator.data or {}).get("currency") or "€"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return position breakdown attributes."""
        data = self.coordinator.data or {}
        return {
            "isin": data.get("isin"),
            "exchange": data.get("exchange"),
            "currency": data.get("currency"),
            "quantity": _get_quantity(self.entry),
            "unit_price": data.get("price"),
            "instrument_type_effective": _resolve_instrument_type(self.configured_type, data),
        }

    @property
    def native_value(self) -> float | None:
        """Return total position value."""
        data = self.coordinator.data or {}
        price = _safe_float(data.get("price"))
        quantity = _get_quantity(self.entry)
        if price is None or quantity <= 0:
            return None
        return round(price * quantity, 2)


class INGStockLastUpdateSensor(INGStockBaseSensor):
    """Timestamp sensor of the last price update."""

    _attr_translation_key = "last_update"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:clock-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: INGStocksCoordinator,
        entry: INGStocksConfigEntry,
    ) -> None:
        """Initialize the last update sensor."""
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{DOMAIN}_{coordinator.isin}_last_update"

    @property
    def native_value(self) -> datetime | None:
        """Return UTC timestamp of last price update."""
        raw = (self.coordinator.data or {}).get("last_update")
        if not raw:
            return None
        parsed = dt_util.parse_datetime(raw)
        return dt_util.as_utc(parsed) if parsed else None
