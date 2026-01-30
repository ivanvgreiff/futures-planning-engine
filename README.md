# MEXC Perpetual Futures Lab

A research toolkit for **MEXC USDT-M perpetual futures** (e.g., `BTC_USDT`) that provides:

- **Simulator mode**: Estimate liquidation price and order-ticket fields from contract metadata (risk tiers, fees, tick sizes)
- **Exact mode**: Read the liquidation price and position fields **exactly** as computed by MEXC for an actual open isolated position

> **Goal**: Quickly test different parameters (side, leverage, margin, size) and see liquidation levels with maximum accuracy.

---

## Why Two Modes?

### Simulator Mode (Fast, Hypothetical)

Uses **public** contract metadata to calculate:
- Position size (contracts / notional / quantity)
- Max size constraints per leverage tier
- Fee assumptions (maker/taker)
- Estimated liquidation price (linear USDT-margined model)

Ideal for experimentation but may differ slightly from the app due to:
- Rounding rules
- Internal buffers
- Bankruptcy vs liquidation conventions
- Mark/fair price specifics

### Exact Mode (Ground Truth)

Reads MEXC's computed liquidation price and position fields from your **live open position** via signed private endpoints.

This is the **only way** to get 100% exact values that match the exchange engine.

---

## Installation

**Python 3.10+ recommended**

```bash
# Using pip with requirements.txt
pip install -r requirements.txt

# Or with pyproject.toml (editable install)
pip install -e .
```

---

## Configuration

Create a `.env` file in the project root (or export environment variables):

```bash
MEXC_ACCESS_KEY=your_access_key_here
MEXC_SECRET_KEY=your_secret_key_here
```

See `.env.example` for the template. **Never commit secrets.**

---

## Usage

All commands assume `BTC_USDT` unless you pass `--symbol`.

### 1) Simulator: Estimate Liquidation for an Isolated Ticket

```bash
python -m mexc_perp_lab.cli simulate \
    --symbol BTC_USDT \
    --side long \
    --entry 84659.4 \
    --leverage 50 \
    --margin 100
```

With explicit size:

```bash
python -m mexc_perp_lab.cli simulate \
    --side short \
    --entry 84659.4 \
    --leverage 20 \
    --margin 200 \
    --notional 5000
```

### 2) Max Size from Available Isolated Margin

```bash
python -m mexc_perp_lab.cli max \
    --entry 84659.4 \
    --leverage 50 \
    --available 250
```

### 3) Exact Mode: Read Liquidation from Your Open Position

> **Requires an actual open position on that symbol.**

```bash
python -m mexc_perp_lab.cli exact --symbol BTC_USDT
```

### 4) Show Contract Details

```bash
python -m mexc_perp_lab.cli contract --symbol BTC_USDT
```

---

## Understanding Linear (USDT-Margined) Perpetuals

This toolkit is designed for **linear** perpetuals where:

- Position size is in base coin (BTC)
- PnL is **linear in price** and settled in **USDT**:
  - Long PnL: `(mark_price - entry_price) × qty`
  - Short PnL: `(entry_price - mark_price) × qty`

This is the standard model for **BTCUSDT (USDT-margined)** perps on MEXC.

> **Inverse (coin-margined)** contracts use different math involving `1/price` and are not supported in this version.

---

## Accuracy Notes

### What Affects Liquidation Price?

1. **Risk tiers** (`riskLimitCustom`) - maintenance margin rate varies by position size
2. **Fee rates** - taker/maker fees, liquidation fee rate
3. **Mark/fair price** - liquidation is based on fair price, not last trade
4. **Rounding rules** - tick size, contract step, margin precision
5. **Bankruptcy vs liquidation conventions** - exchange-specific buffers

### Why 100% Accuracy Requires API Queries

Even with perfect parameter matching, exchanges may apply:
- Internal rounding rules
- Hidden buffers
- Real-time fair price updates
- Tier transitions during price movement

**Exact mode** queries MEXC directly for the ground-truth liquidation price.

---

## Project Structure

```
mexc-perp-lab/
├── README.md
├── pyproject.toml
├── requirements.txt
├── .env.example
├── src/
│   └── mexc_perp_lab/
│       ├── __init__.py
│       ├── cli.py              # CLI entry point
│       ├── config.py           # Environment and configuration
│       ├── models.py           # Data classes
│       ├── mexc_client.py      # MEXC API client with signing
│       ├── simulator/
│       │   ├── __init__.py
│       │   ├── ticket.py       # Order ticket building
│       │   ├── liquidation.py  # Liquidation calculations
│       │   └── formatting.py   # Output formatting
│       ├── exact/
│       │   ├── __init__.py
│       │   ├── position_reader.py   # Read open positions
│       │   └── reconciliation.py    # Compare simulator vs exact
│       └── utils/
│           ├── __init__.py
│           ├── rounding.py     # Precision utilities
│           └── time.py         # Time utilities
├── tests/
│   ├── __init__.py
│   ├── test_liquidation_math.py
│   ├── test_rounding.py
│   └── fixtures/
│       └── contract_detail_btc_usdt.json
└── notebooks/
    └── explore_liquidation.ipynb
```

---

## Roadmap

- [ ] Add "preview" command matching mobile app order ticket fields
- [ ] Add reconciliation report (simulator vs exact mode delta)
- [ ] Support funding accrual assumptions
- [ ] Cross-margin mode support
- [ ] Multiple position hedged mode support
- [ ] Historical liquidation analysis

---

## API Reference

### Key MEXC Endpoints Used

| Endpoint | Type | Purpose |
|----------|------|---------|
| `/api/v1/contract/detail` | Public | Contract specs, risk tiers, fees |
| `/api/v1/contract/fair_price/{symbol}` | Public | Current fair/mark price |
| `/api/v1/contract/funding_rate/{symbol}` | Public | Funding rate info |
| `/api/v1/private/position/open_positions` | Private | Your open positions with liquidation price |

---

## Legal / Risk Disclaimer

This is **research tooling** for educational and analytical purposes. 

- Trading derivatives is risky and can result in significant losses
- Always validate outputs against the exchange UI before making trading decisions
- The authors are not responsible for any financial losses

---

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Submit a pull request

---

## License

MIT License - see LICENSE file for details.
