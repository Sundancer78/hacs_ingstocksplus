# ING Stocks Plus

**ING Stocks Plus** is a custom Home Assistant integration to fetch **stock and ETF data by ISIN**
using ING’s public instrument API.

The integration is inspired by the original *ING Stocks* integration by **RalfEs73**,
but has been **completely rebuilt and extended** with modern Home Assistant best practices
(`DataUpdateCoordinator`, `runtime_data`, `SensorEntityDescription`, Options Flow, full DE/EN localization).

---

## ✨ Features

- 📈 Fetch **stock & ETF prices** by ISIN with automatic ISIN & API validation
- 💼 **Position value calculation** (`price × quantity`) when shares/units > 0
- 🔄 **Configurable scan interval per instrument** (changeable anytime via Options)
- 🧠 Automatic or manual **instrument type selection** (`auto` / `ETF` / `Stock`)
- 💱 **Dynamic currency support** based on ING API (`€`, `$`, etc.)
- 📊 **Entity-stable key figures** (values become `unavailable`/`unknown` instead of removing entities when unavailable):
  - Dividend yield & dividend per share
  - P/E ratio
  - Market capitalization & currency
  - 52-week high / low
- 🌍 **Full German & English translations** for UI and sensor names
- ⚡ Concurrent API polling using `asyncio.TaskGroup` & `DataUpdateCoordinator`
- 🧩 HACS-ready

---

## 📦 Installation (via HACS – Custom Repository)

1. Open **HACS**
2. Go to **Integrations**
3. Click **⋮ → Custom repositories**
4. Add:
   - **Repository:** `https://github.com/Sundancer78/hacs_ingstocksplus`
   - **Type:** Integration
5. Install **ING Stocks Plus**
6. **Restart Home Assistant**

---

## ⚙️ Configuration & Options

1. Go to **Settings → Devices & Services → Add Integration**
2. Search for **ING Stocks Plus**
3. Enter:
   - **ISIN** (required, validated via check digit & ING API)
   - **Display name** (optional, defaults to instrument name from ING)
   - **Update interval** (1–360 minutes, default: 15)
   - **Instrument type** (`Automatic detection`, `ETF / Fund`, `Stock / Share`)
   - **Quantity** (optional, e.g., `12.5` shares; `0` disables the position value sensor)

All settings except the ISIN can be adjusted later via **Configure (⚙️)** and take effect immediately.

---

## 🧪 Sensors Created

| Sensor Key | Description | Category |
|---|---|---|
| `price` | Last traded price (with full instrument attributes) | Primary |
| `change_percent` | Price change in percent | Primary |
| `change_absolute` | Absolute price change | Primary |
| `position_value` | Total position value (`price × quantity`, if `quantity > 0`) | Primary |
| `dividend_yield` | Dividend yield *(if provided by ING)* | Primary |
| `dividend_per_share` | Dividend per share *(if provided by ING)* | Primary |
| `price_earnings_ratio` | P/E ratio *(if provided by ING)* | Primary |
| `market_capitalization` | Market capitalization *(if provided by ING)* | Primary |
| `52w_low` | 52-week low *(if provided by ING)* | Primary |
| `52w_high` | 52-week high *(if provided by ING)* | Primary |
| `last_update` | Timestamp of last price update | Diagnostic |
| `market_cap_currency` | Currency ISO code of market capitalization | Diagnostic |

---

## 📊 Example: ApexCharts Card

```yaml
type: custom:apexcharts-card
header:
  show: true
  title: Vanguard FTSE All-World UCITS ETF
  show_states: true
  colorize_states: true

graph_span: 1d

series:
  - entity: sensor.vanguard_ftse_all_world_ucits_etf_preis
    name: Price
    type: line
    extend_to: false
    group_by:
      duration: 5min
      func: last
      fill: last
```

---

## ⚠️ Notes & Limitations

- Not all instruments (especially ETFs) provide fundamental key figures
- Scan intervals should be chosen responsibly (recommended: **5–30 minutes**)
- Uses ING’s public API and is **not affiliated with ING**

---

## Changelog

### 1.3.1
- Fixed polling interval bug (#2) by migrating sensors to `CoordinatorEntity` (`should_poll = False`)
- Updated primary ING API endpoint to `/api/v1/instrument-header?isinOrSearchTerm={isin}` with payload normalization and ETF/fund fallback endpoints (#3, #6)
- Added high-contrast dark-mode-friendly `icon.png` and `logo.png` (#7)

### 1.3.0
- Migrated to modern Home Assistant `entry.runtime_data` pattern & `SensorEntityDescription`
- Added full German & English entity translations (`translation_key`)
- Added ISIN format/checksum validation and live API check in Config Flow
- Added missing `quantity` translations in `de.json` and `en.json`
- Fixed `OptionsFlow` deprecation (`self.config_entry` property instead of manual `__init__`)
- Parallelized `instrumentheader` and `keyfigures` API requests via `asyncio.TaskGroup`
- Added dynamic currency handling from API instead of hardcoded `€`
- Implemented actual `auto` instrument type detection
- Reduced attribute duplication on secondary sensors (full attributes retained on `price` sensor)
- Cleaned up `hacs.json` (removed unsupported `domain` key)

### 1.2.1
- Fixed entity registry stability for optional key figures

### 1.2.0
- Added quantity option (float)
- Added calculated position value sensor

### 1.1.1
- Bugfix: attribute handling aligned with original ING Stocks integration
