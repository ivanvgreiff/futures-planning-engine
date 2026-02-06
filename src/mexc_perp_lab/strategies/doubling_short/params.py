"""
Strategy parameters for the Save-by-Doubling short strategy.

Supports three modes for determining the effective margin fraction `m`:
1. Calibrate from observed first-step liquidation price (most accurate)
2. Use explicit margin fraction override
3. Fall back to textbook formula: m = 1/L
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional


@dataclass(frozen=True)
class StrategyParams:
    """
    Parameters for the idealized 'initial margin only' liquidation model.

    The effective margin fraction `m` determines liquidation via:
        P_liq = P_avg × (1 + m)

    Attributes:
        entry_price: Initial entry price P₀ (USDT)
        initial_notional: Initial position notional N₀ (USDT)
        leverage: Leverage L (used for fallback m = 1/L)
        target_first_liq: If set, calibrates m so step-1 liquidation matches exactly
        margin_fraction_override: If set, uses this m directly (overrides all)

    Example calibration:
        If MEXC shows liquidation at 74198.1 for entry at 65000:
        >>> params = StrategyParams(
        ...     entry_price=Decimal("65000"),
        ...     initial_notional=Decimal("500"),
        ...     leverage=Decimal("7"),
        ...     target_first_liq=Decimal("74198.1"),
        ... )
        >>> params.margin_fraction()
        Decimal('0.141509230769...')
    """

    entry_price: Decimal
    initial_notional: Decimal
    leverage: Decimal
    target_first_liq: Optional[Decimal] = None
    margin_fraction_override: Optional[Decimal] = None

    def margin_fraction(self) -> Decimal:
        """
        Compute effective margin fraction `m`.

        Priority:
        1. margin_fraction_override (if set)
        2. Calibrated from target_first_liq (if set)
        3. Textbook formula: m = 1/L

        Returns:
            Effective margin fraction m where P_liq = P_avg × (1 + m)
        """
        if self.margin_fraction_override is not None:
            return self.margin_fraction_override

        if self.target_first_liq is not None:
            # Calibrate m from P_liq1 = P0 × (1 + m)
            # => m = P_liq1/P0 - 1
            return (self.target_first_liq / self.entry_price) - Decimal(1)

        # Textbook "initial margin only": m = 1/L
        return Decimal(1) / self.leverage

    def __post_init__(self) -> None:
        """Validate parameters."""
        if self.entry_price <= 0:
            raise ValueError("entry_price must be > 0")
        if self.initial_notional <= 0:
            raise ValueError("initial_notional must be > 0")
        if self.leverage <= 0:
            raise ValueError("leverage must be > 0")
