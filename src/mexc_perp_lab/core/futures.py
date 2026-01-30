"""
Simple liquidation model for linear (USDT-margined) perpetual futures.

This is the standalone Futures class that can be used independently
of the MEXC API for general liquidation calculations.

Assumptions (customizable via parameters):
  - Position is linear: PnL = (mark - entry) * qty for long, (entry - mark) * qty for short
  - Initial margin = notional_entry / leverage
  - Liquidation trigger (isolated/cross) when:
        equity(mark) <= (maintenance_margin_rate(mark_notional) + close_fee_rate + liquidation_fee_rate) * mark_notional
    where mark_notional = abs(qty) * mark_price

Notes:
  - Real exchanges may include insurance buffers, different fee handling, 
    funding accrual, and tiered maintenance schedules.
  - You can provide a tiered maintenance schedule via mmr_schedule callable.
"""

from __future__ import annotations

from typing import Callable, Optional

import numpy as np


class Futures:
    """
    Simple liquidation model for linear (USDT-margined) perpetual futures.
    """

    def __init__(
        self,
        side: str,                    # "long" or "short"
        entry_price: float,
        notional: float,              # USDT notional at entry (abs)
        leverage: float,
        *,
        # margin/collateral
        extra_margin: float = 0.0,    # added isolated collateral (or extra collateral in cross)
        wallet_balance: float = 0.0,  # used only for cross mode (adds to equity)
        mode: str = "isolated",       # "isolated" or "cross"
        # maintenance + fees
        mmr: float = 0.005,           # constant maintenance margin rate if mmr_schedule not provided
        mmr_schedule: Optional[Callable[[float], float]] = None,  # callable: f(mark_notional)->mmr
        open_fee_rate: float = 0.0,   # fee rate paid on entry notional
        close_fee_rate: float = 0.0,  # fee rate assumed needed to close at liquidation
        liquidation_fee_rate: float = 0.0,  # extra liquidation fee buffer
        # funding (optional)
        funding_accrued: float = 0.0  # USDT, positive means you pay (reduces equity)
    ):
        self.side = side.lower().strip()
        if self.side not in ("long", "short"):
            raise ValueError("side must be 'long' or 'short'")

        self.entry_price = float(entry_price)
        self.notional = float(notional)
        self.leverage = float(leverage)

        if self.entry_price <= 0:
            raise ValueError("entry_price must be > 0")
        if self.notional <= 0:
            raise ValueError("notional must be > 0")
        if self.leverage <= 0:
            raise ValueError("leverage must be > 0")

        self.extra_margin = float(extra_margin)
        self.wallet_balance = float(wallet_balance)
        self.mode = mode.lower().strip()
        if self.mode not in ("isolated", "cross"):
            raise ValueError("mode must be 'isolated' or 'cross'")

        self.mmr = float(mmr)
        self.mmr_schedule = mmr_schedule

        self.open_fee_rate = float(open_fee_rate)
        self.close_fee_rate = float(close_fee_rate)
        self.liquidation_fee_rate = float(liquidation_fee_rate)

        self.funding_accrued = float(funding_accrued)

    # ---------- Core quantities ----------

    @property
    def qty(self) -> float:
        """Quantity in base coin (e.g., BTC for BTCUSDT linear perp)."""
        return self.notional / self.entry_price

    @property
    def initial_margin(self) -> float:
        """Initial margin required for the position."""
        return self.notional / self.leverage

    @property
    def open_fee_paid(self) -> float:
        """Fee paid on entry."""
        return self.open_fee_rate * self.notional

    def collateral(self) -> float:
        """
        Collateral contributing to equity.
        - isolated: initial_margin + extra_margin - open_fee_paid
        - cross: wallet_balance + initial_margin + extra_margin - open_fee_paid
        """
        base = self.initial_margin + self.extra_margin - self.open_fee_paid
        if self.mode == "cross":
            base += self.wallet_balance
        return base

    def pnl(self, mark_price: float) -> float:
        """Unrealized PnL at given mark price."""
        mark_price = float(mark_price)
        if mark_price <= 0:
            raise ValueError("mark_price must be > 0")
        q = self.qty
        if self.side == "long":
            return (mark_price - self.entry_price) * q
        else:
            return (self.entry_price - mark_price) * q

    def equity(self, mark_price: float) -> float:
        """
        Equity = collateral + unrealized PnL - funding_accrued
        """
        return self.collateral() + self.pnl(mark_price) - self.funding_accrued

    def maintenance_margin_rate(self, mark_notional: float) -> float:
        """Get maintenance margin rate for a given mark notional."""
        if self.mmr_schedule is not None:
            r = float(self.mmr_schedule(mark_notional))
        else:
            r = self.mmr
        if r < 0:
            raise ValueError("maintenance margin rate must be >= 0")
        return r

    def required_margin(self, mark_price: float) -> float:
        """
        Required margin at liquidation:
          (mmr(mark_notional) + close_fee_rate + liquidation_fee_rate) * mark_notional
        """
        mark_price = float(mark_price)
        mark_notional = abs(self.qty) * mark_price
        mmr = self.maintenance_margin_rate(mark_notional)
        buffer_rate = self.close_fee_rate + self.liquidation_fee_rate
        return (mmr + buffer_rate) * mark_notional

    # ---------- Liquidation price solvers ----------

    def liquidation_price_closed_form(self) -> float:
        """
        Closed-form liquidation price (only valid when mmr is constant).

        Solves: equity(P) = required_margin(P)

        For long:
          collateral + (P - entry)*qty - funding = (mm_total)*P*qty
        For short:
          collateral + (entry - P)*qty - funding = (mm_total)*P*qty

        where mm_total = mmr + close_fee_rate + liquidation_fee_rate
        """
        if self.mmr_schedule is not None:
            raise ValueError("Closed-form only works with constant mmr (no mmr_schedule).")

        mm_total = self.mmr + self.close_fee_rate + self.liquidation_fee_rate
        if mm_total < 0:
            raise ValueError("mm_total must be >= 0")

        q = self.qty
        coll = self.collateral()
        fund = self.funding_accrued

        if self.side == "long":
            denom = q * (1.0 - mm_total)
            if denom <= 0:
                raise ValueError("No valid liquidation price: (1 - mm_total) must be > 0 for long.")
            num = (self.entry_price * q) - coll + fund
            P = num / denom
        else:
            denom = q * (1.0 + mm_total)
            if denom <= 0:
                raise ValueError("No valid liquidation price: (1 + mm_total) must be > 0 for short.")
            num = coll + (self.entry_price * q) - fund
            P = num / denom

        if not np.isfinite(P) or P <= 0:
            raise ValueError("Computed liquidation price is not finite/positive; check inputs.")
        return float(P)

    def liquidation_price(self, *, use_closed_form_if_possible: bool = True) -> float:
        """
        Returns liquidation price using:
          - closed form if mmr is constant (and allowed), else
          - numeric bisection (supports tiered mmr_schedule)
        """
        if use_closed_form_if_possible and self.mmr_schedule is None:
            return self.liquidation_price_closed_form()
        return self._liquidation_price_bisect()

    def _f_liq(self, price: float) -> float:
        """f(price) = equity(price) - required_margin(price). Liquidation at f(price)=0."""
        return self.equity(price) - self.required_margin(price)

    def _liquidation_price_bisect(self) -> float:
        """
        Bisection solver for f(price)=0.
        Works with tiered mmr_schedule that depends on mark_notional.
        """
        entry = self.entry_price

        # Quick sanity: if already liquidated at entry
        f_entry = self._f_liq(entry)
        if f_entry <= 0:
            return float(entry)

        if self.side == "long":
            # bracket below entry
            lo = max(entry * 1e-6, 1e-12)
            hi = entry
            f_lo = self._f_liq(lo)
            if f_lo > 0:
                return float("nan")
        else:
            # bracket above entry
            lo = entry
            hi = entry * 1.5
            f_hi = self._f_liq(hi)
            steps = 0
            while f_hi > 0 and steps < 200:
                hi *= 1.5
                f_hi = self._f_liq(hi)
                steps += 1
            if f_hi > 0:
                return float("nan")

        # bisection
        if self.side == "long":
            lo = max(entry * 1e-6, 1e-12)
            hi = entry

        f_lo = self._f_liq(lo)
        f_hi = self._f_liq(hi)

        if f_lo == 0:
            return float(lo)
        if f_hi == 0:
            return float(hi)

        if np.sign(f_lo) == np.sign(f_hi):
            return float("nan")

        for _ in range(200):
            mid = 0.5 * (lo + hi)
            f_mid = self._f_liq(mid)
            if abs(f_mid) < 1e-10:
                return float(mid)
            if np.sign(f_mid) == np.sign(f_lo):
                lo, f_lo = mid, f_mid
            else:
                hi, f_hi = mid, f_mid

        return float(0.5 * (lo + hi))

    # ---------- Convenience ----------

    def liquidation_distance_pct(self) -> float:
        """
        Percentage move from entry to liquidation:
          (liq - entry)/entry * 100
        """
        liq = self.liquidation_price()
        if not np.isfinite(liq):
            return float("nan")
        return (liq - self.entry_price) / self.entry_price * 100.0


if __name__ == "__main__":
    # Example: isolated long, 10x, 10,000 USDT notional, entry 50,000
    pos = Futures(
        side="long",
        entry_price=50_000,
        notional=10_000,
        leverage=10,
        mode="isolated",
        mmr=0.005,
        open_fee_rate=0.0004,
        close_fee_rate=0.0004,
        liquidation_fee_rate=0.001,
        extra_margin=0.0,
        funding_accrued=0.0,
    )

    liq = pos.liquidation_price()
    print("Qty (BTC):", pos.qty)
    print("Initial margin (USDT):", pos.initial_margin)
    print("Liquidation price:", liq)
    print("Distance from entry (%):", pos.liquidation_distance_pct())

    # Example tiered maintenance schedule (toy):
    def mmr_tier(mark_notional: float) -> float:
        return 0.005 if mark_notional <= 50_000 else 0.01

    pos2 = Futures(
        side="short",
        entry_price=50_000,
        notional=20_000,
        leverage=20,
        mode="cross",
        wallet_balance=2_000,
        mmr_schedule=mmr_tier,
        open_fee_rate=0.0004,
        close_fee_rate=0.0004,
        liquidation_fee_rate=0.001,
    )
    print("\nTiered MMR short liquidation:", pos2.liquidation_price(use_closed_form_if_possible=False))
