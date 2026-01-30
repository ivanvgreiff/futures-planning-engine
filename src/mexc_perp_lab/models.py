"""
Data models for MEXC Perpetual Lab.

Contains dataclasses for contract specifications, risk tiers,
order tickets, and position information.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass(frozen=True)
class RiskTier:
    """
    Risk limit tier from MEXC contract metadata.
    
    Each tier defines maintenance margin rate (MMR), initial margin rate (IMR),
    and maximum leverage allowed for positions up to max_vol_contracts.
    """
    
    level: int
    max_vol_contracts: float
    mmr: float  # Maintenance margin rate
    imr: float  # Initial margin rate
    max_leverage: float
    
    def __str__(self) -> str:
        return (
            f"Tier {self.level}: max_vol={self.max_vol_contracts:,.0f}, "
            f"mmr={self.mmr:.4%}, imr={self.imr:.4%}, max_lev={self.max_leverage:.0f}x"
        )


@dataclass(frozen=True)
class ContractSpec:
    """
    Contract specification from MEXC contract/detail endpoint.
    
    Contains all parameters needed for liquidation calculations:
    - contract_size: BTC per contract (e.g., 0.0001)
    - price_unit: minimum price tick
    - vol_unit: minimum contract step
    - fee rates and risk tiers
    """
    
    symbol: str
    contract_size: float  # BTC per contract (e.g., 0.0001 BTC)
    price_unit: float  # Tick size
    vol_unit: float  # Min contract step
    amount_scale: int  # Display precision (USDT)
    taker_fee_rate: float
    maker_fee_rate: float
    liquidation_fee_rate: float
    risk_tiers: List[RiskTier] = field(default_factory=list)
    
    # Additional metadata
    min_vol: float = 1.0
    max_vol: float = 1_000_000.0
    settle_coin: str = "USDT"
    
    def get_tier_for_volume(self, vol_contracts: float) -> RiskTier:
        """Get the risk tier for a given volume in contracts."""
        for tier in self.risk_tiers:
            if vol_contracts <= tier.max_vol_contracts:
                return tier
        # Return last tier if volume exceeds all
        if self.risk_tiers:
            return self.risk_tiers[-1]
        raise ValueError(f"No risk tiers defined for {self.symbol}")
    
    def get_max_volume_for_leverage(self, leverage: float) -> float:
        """Get maximum volume allowed for a given leverage."""
        eligible = [t for t in self.risk_tiers if leverage <= t.max_leverage]
        if not eligible:
            raise ValueError(f"Leverage {leverage}x exceeds all tier limits for {self.symbol}")
        return max(t.max_vol_contracts for t in eligible)


@dataclass
class OrderTicket:
    """
    Order ticket representing a hypothetical or planned position.
    
    Built from user inputs (side, entry, leverage, margin) and contract spec.
    Used by simulator to calculate estimated liquidation.
    """
    
    side: str  # "long" or "short"
    entry_price: float
    leverage: float
    margin_usdt: float  # Isolated margin allocated
    vol_contracts: float  # Number of contracts
    qty_base: float  # Quantity in base coin (BTC)
    notional_usdt: float  # Entry notional in USDT
    tier: RiskTier
    
    # Fee assumptions
    open_fee_rate: float
    close_fee_rate: float
    
    @property
    def open_fee_paid(self) -> float:
        """Fee paid on entry."""
        return self.open_fee_rate * self.notional_usdt
    
    @property
    def collateral(self) -> float:
        """Effective collateral after open fee."""
        return self.margin_usdt - self.open_fee_paid
    
    def pnl(self, mark_price: float) -> float:
        """Unrealized PnL at given mark price."""
        if self.side == "long":
            return (mark_price - self.entry_price) * self.qty_base
        else:
            return (self.entry_price - mark_price) * self.qty_base
    
    def equity(self, mark_price: float) -> float:
        """Equity at given mark price."""
        return self.collateral + self.pnl(mark_price)


@dataclass
class PositionInfo:
    """
    Position information from MEXC open_positions endpoint (exact mode).
    
    Contains the actual liquidation price as computed by MEXC's engine.
    """
    
    symbol: str
    side: str  # "long", "short", or "unknown"
    size_contracts: float
    entry_price: float
    liq_price: Optional[float]
    mark_price: Optional[float]
    
    # Additional fields if available
    unrealized_pnl: Optional[float] = None
    margin: Optional[float] = None
    leverage: Optional[float] = None
    
    def __str__(self) -> str:
        liq_str = f"{self.liq_price:,.2f}" if self.liq_price else "N/A"
        return (
            f"{self.symbol} {self.side.upper()} | "
            f"Size: {self.size_contracts:,.0f} contracts | "
            f"Entry: {self.entry_price:,.2f} | "
            f"Liq: {liq_str}"
        )


@dataclass
class MaxOrderInfo:
    """Result of max order calculation."""
    
    max_vol_contracts: float
    max_qty_base: float
    max_notional_usdt: float
    tier: RiskTier
    leverage: float
    available_margin: float
