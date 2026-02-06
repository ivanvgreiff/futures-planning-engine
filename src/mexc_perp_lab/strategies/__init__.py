"""
Strategy simulation subpackage.

Contains idealized strategy models for planning and analysis.
These are independent of the MEXC API and use simplified liquidation models.
"""

from mexc_perp_lab.strategies.doubling_short import (
    StrategyParams,
    StepResult,
    simulate_doubling_short,
    pnl_short_linear,
)

__all__ = [
    "StrategyParams",
    "StepResult",
    "simulate_doubling_short",
    "pnl_short_linear",
]
