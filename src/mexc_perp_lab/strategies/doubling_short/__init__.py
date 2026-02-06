"""
Save-by-Doubling Short Strategy Simulator.

An idealized model for a martingale-like short strategy on USDT-margined
linear perpetuals (e.g., BTCUSDT).

Strategy mechanics:
1. Open an initial short position with fixed leverage and notional
2. When price rises to liquidation, "save" by opening an additional short
   with notional equal to current total (doubling the position)
3. The exchange merges positions, shifting average entry and liquidation upward
4. Repeat until price mean-reverts or capital is exhausted

Key assumptions (idealized):
- Liquidation occurs at equity = 0 (no maintenance margin top-ups)
- No fees, funding, or slippage
- Positions merge instantly at exact liquidation price
- Margin fraction `m` can be calibrated to match observed exchange behavior

Mathematical foundation:
- Liquidation: P_liq = P_avg × (1 + m)
- Average entry updates via harmonic mean when doubling
- Notional doubles each step: N_k = N_0 × 2^(k-1)
"""

from mexc_perp_lab.strategies.doubling_short.params import StrategyParams
from mexc_perp_lab.strategies.doubling_short.core import (
    StepResult,
    simulate_doubling_short,
    closed_form_ratio,
    avg_entry_from_entries,
    liq_from_avg,
)
from mexc_perp_lab.strategies.doubling_short.pnl import pnl_short_linear
from mexc_perp_lab.strategies.doubling_short.math_utils import set_precision, quantize

__all__ = [
    "StrategyParams",
    "StepResult",
    "simulate_doubling_short",
    "closed_form_ratio",
    "avg_entry_from_entries",
    "liq_from_avg",
    "pnl_short_linear",
    "set_precision",
    "quantize",
]
