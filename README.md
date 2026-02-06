# Futures Planning Engine

A research and strategy planning toolkit for **USDT-margined perpetual futures** on MEXC. This repository serves as both a **strategy laboratory** and a **precision toolkit** for analyzing liquidation mechanics, position sizing, and multi-step trading strategies.

## What This Repository Does

1. **Strategy Simulation** — Model idealized trading strategies with precise mathematical formulations
2. **Liquidation Analysis** — Calculate liquidation prices using both theoretical models and live exchange data
3. **Position Planning** — Plan entries, exits, and margin requirements before executing trades

---

# Strategy Catalog

This section documents the trading strategies implemented in this repository, their mathematical foundations, and numerical results.

---

## Strategy 1: Save-by-Doubling Short

A **martingale-like short strategy** that avoids liquidation by doubling position size at each liquidation boundary. This strategy exploits the mechanics of position merging on perpetual futures to systematically shift the liquidation price upward while building a large short position.

### Strategy Mechanics

1. **Open** an initial short position with fixed leverage and notional
2. **When price rises to liquidation**, open an additional short with notional equal to current total (doubling the position)
3. **Positions merge** — the exchange combines them, shifting average entry and liquidation upward
4. **Repeat** until price mean-reverts or capital is exhausted
5. **Close** when price drops to target (e.g., 50,000) for profit

### Key Insight

You never "top up" maintenance margin. Instead, you add a new short position which contributes fresh initial margin and shifts the composite average entry and liquidation level upward.

### Mathematical Model

The model uses an **idealized "equity = 0" liquidation** framework:

| Formula | Description |
|---------|-------------|
| `P_liq = P_avg × (1 + m)` | Liquidation price from average entry |
| `m = P_liq₁/P₀ - 1` | Effective margin fraction (calibrated from exchange) |
| `P_avg,new = 2 / (1/P_avg + 1/P_liq)` | Harmonic mean after doubling |
| `r = 2(1+m) / (2+m)` | Geometric growth ratio (~1.066 per step) |
| `N_k = N₀ × 2^(k-1)` | Total notional at step k |

**Calibration**: For MEXC with 7× leverage, calibrating `m` from observed liquidation (74,198.1 at entry 65,000) yields `m ≈ 0.1415`.

### Numerical Results

Parameters: Entry = 65,000 | Notional = 500 USDT | Leverage = 7× | Close = 50,000

| Step | Total Notional | Avg Entry | Liquidation | Margin Required | PnL @ Liq | PnL @ Close | Return |
|-----:|--------------:|----------:|------------:|----------------:|----------:|------------:|-------:|
| 1 | 500 | 65,000.00 | 74,198.10 | 70.75 | -70.75 | 115.38 | 163% |
| 2 | 1,000 | 69,295.15 | 79,101.05 | 141.51 | -141.51 | 278.45 | 197% |
| 3 | 2,000 | 73,874.12 | 84,327.99 | 283.02 | -283.02 | 646.35 | 228% |
| 4 | 4,000 | 78,755.66 | 89,900.31 | 566.04 | -566.04 | 1,460.50 | 258% |
| 5 | 8,000 | 83,959.77 | 95,840.85 | 1,132.07 | -1,132.07 | 3,235.81 | 286% |
| 6 | 16,000 | 89,507.77 | 102,173.94 | 2,264.15 | -2,264.15 | 7,062.23 | 312% |
| 7 | 32,000 | 95,422.37 | 108,925.51 | 4,528.30 | -4,528.30 | 15,232.44 | 336% |

### Key Observations

- **Notional doubles** each step (500 → 32,000 at step 7)
- **Liquidation rises ~6.6%** per step (not doubling — due to harmonic mean averaging)
- **At liquidation touch**, PnL equals negative margin committed (equity ≈ 0)
- **Return on margin improves** with each step (163% → 336%) if price mean-reverts
- **Capital requirement explodes** exponentially — step 7 requires 64× the initial margin

### Risk Profile

| Risk Factor | Description |
|-------------|-------------|
| **Capital requirement** | Doubles each step — 7 steps requires ~4,528 USDT |
| **Liquidation cascade** | If you can't add the next leg, the entire position liquidates |
| **Execution risk** | Must execute at exact liquidation price; slippage is fatal |
| **Path dependency** | Works only if price eventually drops to target |

### CLI Usage

```bash
# Default example (matches table above)
python -m mexc_perp_lab.cli doubling

# Custom parameters
python -m mexc_perp_lab.cli doubling \
    --entry 65000 \
    --notional 500 \
    --leverage 7 \
    --target-liq 74198.1 \
    --close-price 50000 \
    --steps 7
```

### Python API

```python
from decimal import Decimal
from mexc_perp_lab.strategies import StrategyParams, simulate_doubling_short

params = StrategyParams(
    entry_price=Decimal("65000"),
    initial_notional=Decimal("500"),
    leverage=Decimal("7"),
    target_first_liq=Decimal("74198.1"),  # Calibrate to exchange
)

results = simulate_doubling_short(params, steps=7, close_price=Decimal("50000"))

for step in results:
    print(f"Step {step.step}: Liq={step.liq_price:.2f}, PnL@close={step.pnl_at_close:.2f}")
```

---

# Tools

The following tools support strategy development and validation.

## Simulator Mode

Estimate liquidation prices from contract metadata without opening real positions.

```bash
python -m mexc_perp_lab.cli simulate \
    --side short \
    --entry 84659.4 \
    --leverage 50 \
    --margin 100
```

**Uses**: Public contract specs (risk tiers, fees, tick sizes)

**Limitations**: May differ slightly from exchange due to rounding, buffers, and mark price specifics

## Exact Mode

Read the **ground-truth liquidation price** directly from MEXC for your open positions.

```bash
python -m mexc_perp_lab.cli exact --symbol BTC_USDT
```

**Requires**: MEXC API credentials and an open position

**Returns**: Exact values matching the exchange engine

## Max Order Calculator

Calculate maximum position size from available margin.

```bash
python -m mexc_perp_lab.cli max \
    --entry 84659.4 \
    --leverage 50 \
    --available 250
```

## Contract Details

View contract specifications including risk tiers and fee rates.

```bash
python -m mexc_perp_lab.cli contract --symbol BTC_USDT --raw
```

---

# Installation

**Python 3.10+ required**

```bash
# Clone and install
git clone https://github.com/YOUR_USERNAME/futures-planning-engine.git
cd futures-planning-engine
pip install -e .

# Or just install dependencies
pip install -r requirements.txt
```

## Configuration

Create a `.env` file for MEXC API access (required for exact mode):

```bash
MEXC_ACCESS_KEY=your_access_key_here
MEXC_SECRET_KEY=your_secret_key_here
```

---

# Technical Reference

## Linear (USDT-Margined) Perpetuals

All strategies in this repository target **linear perpetuals** where:

- Position size is in base coin (BTC)
- PnL is linear in price, settled in USDT
- Long PnL: `(mark - entry) × qty`
- Short PnL: `(entry - mark) × qty`

> Inverse (coin-margined) contracts use different math and are not supported.

## Liquidation Mechanics

| Factor | Effect |
|--------|--------|
| **Risk tiers** | Maintenance margin rate varies by position size |
| **Fee rates** | Taker/maker fees, liquidation fee rate |
| **Mark price** | Liquidation based on fair price, not last trade |
| **Rounding** | Exchange-specific tick size and margin precision |

## Project Structure

```
futures-planning-engine/
├── src/mexc_perp_lab/
│   ├── cli.py                    # Command-line interface
│   ├── strategies/               # Strategy implementations
│   │   └── doubling_short/       # Save-by-doubling strategy
│   │       ├── params.py         # Strategy parameters
│   │       ├── core.py           # Simulation logic
│   │       └── pnl.py            # PnL calculations
│   ├── simulator/                # Single-position liquidation math
│   ├── exact/                    # MEXC API position reading
│   ├── core/                     # Standalone Futures model
│   └── utils/                    # Precision utilities
├── tests/
└── notebooks/
```

## MEXC API Endpoints

| Endpoint | Type | Purpose |
|----------|------|---------|
| `/api/v1/contract/detail` | Public | Contract specs, risk tiers |
| `/api/v1/contract/fair_price/{symbol}` | Public | Current mark price |
| `/api/v1/private/position/open_positions` | Private | Your positions with liquidation |

---

# Roadmap

## Strategies
- [x] Save-by-Doubling Short Strategy
- [ ] Grid-based position building
- [ ] Funding rate arbitrage planning
- [ ] Cross-margin position optimization

## Tools
- [ ] Reconciliation reports (simulator vs exact delta)
- [ ] Historical liquidation analysis
- [ ] Multi-position hedged mode support
- [ ] Real-time position monitoring

---

# Disclaimer

This is **research tooling** for educational and analytical purposes.

- Trading derivatives is risky and can result in significant losses
- Always validate outputs against the exchange UI before trading
- The authors are not responsible for any financial losses
- Past simulated performance does not guarantee future results

---

# License

MIT License — see LICENSE file for details.
