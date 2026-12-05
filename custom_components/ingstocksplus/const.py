"""Constants for the ING Stocks Plus integration."""
from __future__ import annotations

DOMAIN = "ingstocksplus"

CONF_ISIN = "isin"
CONF_NAME = "name"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_INSTRUMENT_TYPE = "instrument_type"
CONF_QUANTITY = "quantity"

DEFAULT_SCAN_INTERVAL = 15
DEFAULT_QUANTITY = 0.0

INSTRUMENT_TYPE_AUTO = "auto"
INSTRUMENT_TYPE_ETF = "etf"
INSTRUMENT_TYPE_STOCK = "stock"

INSTRUMENT_TYPE_OPTIONS = [
    INSTRUMENT_TYPE_AUTO,
    INSTRUMENT_TYPE_ETF,
    INSTRUMENT_TYPE_STOCK,
]

API_HEADER_URL = "https://component-api.wertpapiere.ing.de/api/v1/instrument-header?isinOrSearchTerm={isin}"
API_KEYFIGURES_URL = "https://component-api.wertpapiere.ing.de/api/v1/share-ng/keyfigures/{isin}"
API_FALLBACK_HEADER_URLS = [
    "https://component-api.wertpapiere.ing.de/api/v1/components/instrumentheader/{isin}",
    "https://component-api.wertpapiere.ing.de/api/v1/components/fondsheader/{isin}",
    "https://component-api.wertpapiere.ing.de/api/v1/components/etfheader/{isin}",
    "https://component-api.wertpapiere.ing.de/api/v1/components/shareheader/{isin}",
]
