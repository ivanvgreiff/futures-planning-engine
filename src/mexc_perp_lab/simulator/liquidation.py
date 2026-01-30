"""
Liquidation price calculation for simulator mode.

Implements both closed-form and numeric (bisection) solvers for
linear USDT-margined perpetuals.
"""

from __future__ import annotations

import numpy as np

from mexc_perp_lab.models import ContractSpec, OrderTicket


class SimulatorError(RuntimeError):
    """Error in liquidation simulation."""
    pass


def liquidation_price_estimate(
    spec: ContractSpec,
    ticket: OrderTicket,
    *,
    funding_accrued: float = 0.0,
) -> float:
    """
    Estimate liquidation price for an isolated position.
    
    Uses closed-form solution for linear USDT-margined perpetuals:
    
    Liquidation occurs when:
        equity(P) <= (mmr + close_fee + liquidation_fee) * mark_notional
    
    Where:
        equity(P) = collateral + PnL(P) - funding_accrued
        collateral = margin - open_fee_paid
        PnL(P) = (P - entry) * qty for long, (entry - P) * qty for short
    
    Args:
        spec: Contract specification (for liquidation_fee_rate)
        ticket: Order ticket with position parameters
        funding_accrued: Funding paid (positive reduces equity)
    
    Returns:
        Estimated liquidation price
    
    Raises:
        SimulatorError: If no valid liquidation price exists
    """
    qty = ticket.qty_base
    entry = ticket.entry_price
    
    # Collateral after open fee
    collateral = ticket.collateral
    
    # Total maintenance buffer rate
    mm_total = ticket.tier.mmr + ticket.close_fee_rate + spec.liquidation_fee_rate
    if mm_total < 0:
        raise SimulatorError("mm_total < 0; check fee inputs")
    
    # Solve: collateral + PnL(P) - funding = mm_total * P * qty
    
    if ticket.side == "long":
        # collateral + (P - entry) * qty - funding = mm_total * P * qty
        # collateral - entry * qty - funding = P * qty * (mm_total - 1)
        # P = (entry * qty - collateral + funding) / (qty * (1 - mm_total))
        denom = qty * (1.0 - mm_total)
        if denom <= 0:
            raise SimulatorError(
                "No valid liquidation price for long: (1 - mm_total) <= 0. "
                "This can happen with extremely high maintenance requirements."
            )
        P = (entry * qty - collateral + funding_accrued) / denom
    else:
        # collateral + (entry - P) * qty - funding = mm_total * P * qty
        # collateral + entry * qty - funding = P * qty * (1 + mm_total)
        # P = (collateral + entry * qty - funding) / (qty * (1 + mm_total))
        denom = qty * (1.0 + mm_total)
        if denom <= 0:
            raise SimulatorError(
                "No valid liquidation price for short: (1 + mm_total) <= 0."
            )
        P = (collateral + entry * qty - funding_accrued) / denom
    
    if not np.isfinite(P) or P <= 0:
        raise SimulatorError(
            f"Computed liquidation price ({P}) is not finite/positive; "
            "position may be over-collateralized or inputs invalid."
        )
    
    return float(P)


def liquidation_price_bisect(
    spec: ContractSpec,
    ticket: OrderTicket,
    *,
    funding_accrued: float = 0.0,
    tolerance: float = 1e-10,
    max_iterations: int = 200,
) -> float:
    """
    Calculate liquidation price using bisection method.
    
    Useful when maintenance margin rate varies with mark price (tiered schedules).
    Finds the price where equity = required margin.
    
    Args:
        spec: Contract specification
        ticket: Order ticket
        funding_accrued: Funding paid
        tolerance: Convergence tolerance
        max_iterations: Maximum bisection iterations
    
    Returns:
        Liquidation price
    
    Note:
        Returns float("nan") if no root found in searched range.
    """
    entry = ticket.entry_price
    qty = ticket.qty_base
    collateral = ticket.collateral
    
    def f_liq(price: float) -> float:
        """
        f(price) = equity(price) - required_margin(price)
        Liquidation at f(price) = 0
        """
        if price <= 0:
            return float("-inf")
        
        # PnL
        if ticket.side == "long":
            pnl = (price - entry) * qty
        else:
            pnl = (entry - price) * qty
        
        equity = collateral + pnl - funding_accrued
        
        # Required margin at this price
        mark_notional = qty * price
        mm_total = ticket.tier.mmr + ticket.close_fee_rate + spec.liquidation_fee_rate
        required = mm_total * mark_notional
        
        return equity - required
    
    # Check if liquidated at entry
    f_entry = f_liq(entry)
    if f_entry <= 0:
        return float(entry)
    
    # Set up bracket
    if ticket.side == "long":
        # Liquidation below entry
        lo = max(entry * 1e-6, 1e-12)
        hi = entry
        f_lo = f_liq(lo)
        if f_lo > 0:
            # Not liquidating even near 0 (extreme collateral)
            return float("nan")
    else:
        # Liquidation above entry
        lo = entry
        hi = entry * 1.5
        f_hi = f_liq(hi)
        
        # Expand hi until we find bracket
        for _ in range(max_iterations):
            if f_hi <= 0:
                break
            hi *= 1.5
            f_hi = f_liq(hi)
        
        if f_hi > 0:
            # Could not find bracket
            return float("nan")
    
    # Bisection
    f_lo = f_liq(lo)
    f_hi = f_liq(hi)
    
    if f_lo == 0:
        return float(lo)
    if f_hi == 0:
        return float(hi)
    
    if np.sign(f_lo) == np.sign(f_hi):
        # No sign change
        return float("nan")
    
    for _ in range(max_iterations):
        mid = 0.5 * (lo + hi)
        f_mid = f_liq(mid)
        
        if abs(f_mid) < tolerance:
            return float(mid)
        
        if np.sign(f_mid) == np.sign(f_lo):
            lo, f_lo = mid, f_mid
        else:
            hi, f_hi = mid, f_mid
    
    return float(0.5 * (lo + hi))


def liquidation_distance_pct(entry_price: float, liq_price: float) -> float:
    """
    Calculate percentage distance from entry to liquidation.
    
    Args:
        entry_price: Entry price
        liq_price: Liquidation price
    
    Returns:
        Percentage distance (negative for long, positive for short)
    """
    if not np.isfinite(liq_price) or entry_price <= 0:
        return float("nan")
    return (liq_price - entry_price) / entry_price * 100.0


def margin_for_liq_price(
    spec: ContractSpec,
    *,
    side: str,
    entry_price: float,
    target_liq_price: float,
    vol_contracts: float,
    open_fee_rate: float,
    close_fee_rate: float,
) -> float:
    """
    Calculate margin needed to achieve a specific liquidation price.
    
    Inverse of liquidation_price_estimate: given a target liq price,
    what margin is required?
    
    Args:
        spec: Contract specification
        side: "long" or "short"
        entry_price: Entry price
        target_liq_price: Desired liquidation price
        vol_contracts: Position size in contracts
        open_fee_rate: Fee rate on entry
        close_fee_rate: Fee rate for liquidation close
    
    Returns:
        Required margin in USDT
    """
    qty = vol_contracts * spec.contract_size
    notional = qty * entry_price
    
    # Get tier for this volume
    tier = spec.get_tier_for_volume(vol_contracts)
    mm_total = tier.mmr + close_fee_rate + spec.liquidation_fee_rate
    
    P = target_liq_price
    
    if side.lower() == "long":
        # P = (entry * qty - collateral) / (qty * (1 - mm_total))
        # collateral = entry * qty - P * qty * (1 - mm_total)
        collateral = entry_price * qty - P * qty * (1.0 - mm_total)
    else:
        # P = (collateral + entry * qty) / (qty * (1 + mm_total))
        # collateral = P * qty * (1 + mm_total) - entry * qty
        collateral = P * qty * (1.0 + mm_total) - entry_price * qty
    
    # margin = collateral + open_fee_paid
    open_fee_paid = open_fee_rate * notional
    margin = collateral + open_fee_paid
    
    return max(0.0, float(margin))
