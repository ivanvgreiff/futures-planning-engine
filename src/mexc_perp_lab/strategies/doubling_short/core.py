"""
Core simulation logic for the Save-by-Doubling short strategy.

Implements the recursive position merging and liquidation calculations
for the martingale-like "save" strategy.

Key formulas:
- Liquidation: P_liq = P_avg × (1 + m)
- Merged average entry: P_avg = N_tot / q_tot (harmonic mean)
- Geometric ratio: r = 2(1+m)/(2+m) ≈ 1.066 for m ≈ 0.1415
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import List, Tuple, Optional

from mexc_perp_lab.strategies.doubling_short.params import StrategyParams
from mexc_perp_lab.strategies.doubling_short.pnl import pnl_short_linear


@dataclass(frozen=True)
class StepResult:
    """
    Result for one step of the doubling strategy simulation.

    Each step represents the state after opening/merging a position,
    just before price potentially rises to the next liquidation level.

    Attributes:
        step: Step number (1-indexed)
        total_notional: Total position notional N_tot (USDT)
        btc_qty: Total BTC quantity q_tot
        avg_entry: Merged average entry price P_avg
        liq_price: Liquidation price P_liq = P_avg × (1 + m)
        cum_initial_margin: Cumulative initial margin committed IM_tot = m × N_tot
        added_notional: Notional added at this step
        added_initial_margin: Initial margin added at this step
        pnl_at_liq_touch: PnL if price reaches this step's liquidation (should ≈ -IM_tot)
        pnl_at_close: PnL if position closed at target close price
        pnl_over_im: Ratio of PnL at close to cumulative margin (return on capital)
    """

    step: int
    total_notional: Decimal
    btc_qty: Decimal
    avg_entry: Decimal
    liq_price: Decimal
    cum_initial_margin: Decimal
    added_notional: Decimal
    added_initial_margin: Decimal
    pnl_at_liq_touch: Decimal
    pnl_at_close: Decimal
    pnl_over_im: Decimal

    def equity_at_close(self) -> Decimal:
        """
        Calculate equity (account value) if closed at target price.

        Equity = Initial Margin + PnL
        """
        return self.cum_initial_margin + self.pnl_at_close


def avg_entry_from_entries(
    entries: List[Tuple[Decimal, Decimal]]
) -> Tuple[Decimal, Decimal, Decimal]:
    """
    Calculate merged position parameters from a list of entry lots.

    For a linear contract, positions merge by BTC quantity:
        q_tot = Σ (N_i / P_i)
        P_avg = N_tot / q_tot

    Args:
        entries: List of (notional_usdt, entry_price) tuples

    Returns:
        Tuple of (N_tot, q_tot, P_avg)

    Example:
        Two entries: 500 USDT at 65000, 500 USDT at 74198:
        >>> entries = [(Decimal("500"), Decimal("65000")),
        ...            (Decimal("500"), Decimal("74198.1"))]
        >>> n, q, p = avg_entry_from_entries(entries)
        >>> p  # Harmonic mean of entry prices
        Decimal('69295.148...')
    """
    n_tot = sum(n for n, _ in entries)
    q_tot = sum((n / p) for n, p in entries)
    p_avg = n_tot / q_tot
    return n_tot, q_tot, p_avg


def liq_from_avg(avg_entry: Decimal, m: Decimal) -> Decimal:
    """
    Calculate liquidation price from average entry.

    In the equity=0 initial-margin-only model:
        P_liq = P_avg × (1 + m)

    Args:
        avg_entry: Average entry price
        m: Effective margin fraction

    Returns:
        Liquidation price
    """
    return avg_entry * (Decimal(1) + m)


def closed_form_ratio(m: Decimal) -> Decimal:
    """
    Calculate the geometric growth ratio for average entry.

    When doubling notional at each liquidation:
        P_avg,k = P_0 × r^(k-1)
        P_liq,k = P_0 × (1+m) × r^(k-1)

    Where:
        r = 2(1+m) / (2+m)

    For m ≈ 0.1415 (calibrated from MEXC example):
        r ≈ 1.06608

    This means average entry grows ~6.6% per "save" step.

    Args:
        m: Effective margin fraction

    Returns:
        Geometric ratio r
    """
    return (Decimal(2) * (Decimal(1) + m)) / (Decimal(2) + m)


def simulate_doubling_short(
    params: StrategyParams,
    steps: int,
    close_price: Decimal,
) -> List[StepResult]:
    """
    Simulate the save-by-doubling short strategy.

    Strategy rule:
    1. Step 1: Open short with notional N_0 at price P_0
    2. When price rises to liquidation P_liq:
       - Open additional short with notional = current total notional
       - Entry price for new leg = P_liq
       - Positions merge: total notional doubles
    3. Repeat for specified number of steps
    4. Calculate PnL at each step's liquidation touch and at close_price

    Args:
        params: Strategy parameters (entry, notional, leverage, calibration)
        steps: Number of steps to simulate
        close_price: Target price to calculate close PnL (e.g., 50000 for mean reversion)

    Returns:
        List of StepResult for each step

    Example:
        >>> from decimal import Decimal
        >>> params = StrategyParams(
        ...     entry_price=Decimal("65000"),
        ...     initial_notional=Decimal("500"),
        ...     leverage=Decimal("7"),
        ...     target_first_liq=Decimal("74198.1"),
        ... )
        >>> results = simulate_doubling_short(params, steps=7, close_price=Decimal("50000"))
        >>> results[0].liq_price
        Decimal('74198.1...')
        >>> results[6].total_notional
        Decimal('32000')
    """
    m = params.margin_fraction()

    # Track all entry lots: (notional, entry_price)
    entries: List[Tuple[Decimal, Decimal]] = [
        (params.initial_notional, params.entry_price)
    ]
    results: List[StepResult] = []

    for step in range(1, steps + 1):
        # Calculate merged position state
        total_notional, q_tot, avg_entry = avg_entry_from_entries(entries)
        liq_price = liq_from_avg(avg_entry, m)

        # Margin calculations
        cum_im = m * total_notional

        if step == 1:
            added_notional = params.initial_notional
        else:
            # Each save adds previous total notional
            added_notional = results[-1].total_notional

        added_im = m * added_notional

        # PnL calculations
        pnl_liq = pnl_short_linear(q_tot, avg_entry, liq_price)
        pnl_close = pnl_short_linear(q_tot, avg_entry, close_price)

        pnl_over_im = (pnl_close / cum_im) if cum_im != 0 else Decimal(0)

        results.append(
            StepResult(
                step=step,
                total_notional=total_notional,
                btc_qty=q_tot,
                avg_entry=avg_entry,
                liq_price=liq_price,
                cum_initial_margin=cum_im,
                added_notional=added_notional,
                added_initial_margin=added_im,
                pnl_at_liq_touch=pnl_liq,
                pnl_at_close=pnl_close,
                pnl_over_im=pnl_over_im,
            )
        )

        if step < steps:
            # Add the "save" order for next iteration
            # New leg: notional = current total, price = current liquidation
            entries.append((total_notional, liq_price))

    return results


def find_max_steps_for_capital(
    params: StrategyParams,
    max_capital: Decimal,
) -> int:
    """
    Find maximum steps possible given a capital limit.

    Capital requirement at step k:
        IM_k = m × N_0 × 2^(k-1)

    Args:
        params: Strategy parameters
        max_capital: Maximum capital available (USDT)

    Returns:
        Maximum number of steps achievable
    """
    m = params.margin_fraction()
    n0 = params.initial_notional

    step = 0
    cum_margin = Decimal(0)

    while True:
        step += 1
        step_margin = m * n0 * (Decimal(2) ** (step - 1))
        if cum_margin + step_margin > max_capital:
            return step - 1 if step > 1 else 0
        cum_margin = step_margin  # Cumulative = current step's total


def capital_required_for_steps(params: StrategyParams, steps: int) -> Decimal:
    """
    Calculate total capital required for a given number of steps.

    Args:
        params: Strategy parameters
        steps: Number of steps

    Returns:
        Total initial margin required (USDT)
    """
    m = params.margin_fraction()
    n0 = params.initial_notional

    # IM_k = m × N_0 × 2^(k-1)
    return m * n0 * (Decimal(2) ** (steps - 1))
