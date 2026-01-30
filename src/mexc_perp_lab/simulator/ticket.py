"""
Order ticket building and contract parsing for simulator mode.

Handles conversion from user inputs (margin, leverage, side) to
position parameters (contracts, notional, qty) using contract specs.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from mexc_perp_lab.models import ContractSpec, OrderTicket, RiskTier, MaxOrderInfo
from mexc_perp_lab.utils.rounding import round_down


class TicketError(RuntimeError):
    """Error building order ticket."""
    pass


def parse_contract_detail(detail: Dict[str, Any]) -> ContractSpec:
    """
    Parse MEXC contract/detail response into ContractSpec.
    
    Args:
        detail: Raw response from contract_detail endpoint
    
    Returns:
        Parsed ContractSpec with risk tiers
    """
    # Parse risk tiers
    tiers: List[RiskTier] = []
    for t in detail.get("riskLimitCustom", []) or []:
        tiers.append(
            RiskTier(
                level=int(t["level"]),
                max_vol_contracts=float(t["maxVol"]),
                mmr=float(t["mmr"]),
                imr=float(t["imr"]),
                max_leverage=float(t["maxLeverage"]),
            )
        )
    
    # Fallback to single-tier if no custom tiers
    if not tiers:
        tiers = [
            RiskTier(
                level=1,
                max_vol_contracts=float(detail.get("maxVol", 0) or float("inf")),
                mmr=float(detail.get("maintenanceMarginRate", 0.005)),
                imr=float(detail.get("initialMarginRate", 0.01)),
                max_leverage=float(detail.get("maxLeverage", 125)),
            )
        ]
    
    # Sort by level
    tiers = sorted(tiers, key=lambda x: x.level)
    
    return ContractSpec(
        symbol=str(detail["symbol"]),
        contract_size=float(detail["contractSize"]),
        price_unit=float(detail["priceUnit"]),
        vol_unit=float(detail["volUnit"]),
        amount_scale=int(detail.get("amountScale", 4)),
        taker_fee_rate=float(detail["takerFeeRate"]),
        maker_fee_rate=float(detail["makerFeeRate"]),
        liquidation_fee_rate=float(detail.get("liquidationFeeRate", 0.0)),
        risk_tiers=tiers,
        min_vol=float(detail.get("minVol", 1)),
        max_vol=float(detail.get("maxVol", 1_000_000)),
        settle_coin=str(detail.get("settleCoin", "USDT")),
    )


def pick_tier_for_volume(spec: ContractSpec, vol_contracts: float) -> RiskTier:
    """
    Select the appropriate risk tier for a given volume.
    
    Args:
        spec: Contract specification
        vol_contracts: Position size in contracts
    
    Returns:
        Applicable RiskTier
    
    Raises:
        TicketError: If volume exceeds all tier limits
    """
    for t in spec.risk_tiers:
        if vol_contracts <= t.max_vol_contracts:
            return t
    raise TicketError(
        f"Volume {vol_contracts:,.0f} exceeds max tier volume on {spec.symbol}"
    )


def max_volume_for_leverage(spec: ContractSpec, leverage: float) -> float:
    """
    Get maximum contract volume allowed for a given leverage.
    
    Higher leverage restricts you to lower tiers with smaller position limits.
    
    Args:
        spec: Contract specification
        leverage: Desired leverage multiplier
    
    Returns:
        Maximum contracts allowed
    
    Raises:
        TicketError: If leverage exceeds all tier limits
    """
    eligible = [t for t in spec.risk_tiers if leverage <= t.max_leverage]
    if not eligible:
        max_lev = max(t.max_leverage for t in spec.risk_tiers) if spec.risk_tiers else 1
        raise TicketError(
            f"Leverage {leverage}x exceeds max tier leverage ({max_lev}x) on {spec.symbol}"
        )
    return max(t.max_vol_contracts for t in eligible)


def build_ticket_from_margin(
    spec: ContractSpec,
    *,
    side: str,
    entry_price: float,
    leverage: float,
    margin_usdt: float,
    vol_contracts: Optional[float] = None,
    notional_usdt: Optional[float] = None,
    fee_mode_open: str = "taker",
    fee_mode_close: str = "taker",
) -> OrderTicket:
    """
    Build an order ticket from margin allocation.
    
    This replicates the MEXC app's order entry behavior:
    - User specifies margin, leverage, and optionally size
    - System calculates position parameters
    
    Args:
        spec: Contract specification
        side: "long" or "short"
        entry_price: Expected entry price
        leverage: Leverage multiplier
        margin_usdt: Isolated margin in USDT
        vol_contracts: Optional explicit contract count
        notional_usdt: Optional explicit notional (alternative to vol)
        fee_mode_open: "maker" or "taker" for entry fee
        fee_mode_close: "maker" or "taker" for exit fee (liquidation)
    
    Returns:
        OrderTicket ready for liquidation calculation
    
    Raises:
        TicketError: If inputs are invalid or exceed limits
    """
    side = side.lower().strip()
    if side not in ("long", "short"):
        raise TicketError("side must be 'long' or 'short'")
    
    if entry_price <= 0:
        raise TicketError("entry_price must be > 0")
    if leverage <= 0:
        raise TicketError("leverage must be > 0")
    if margin_usdt <= 0:
        raise TicketError("margin_usdt must be > 0")
    
    # Fee rates
    open_fee = spec.taker_fee_rate if fee_mode_open == "taker" else spec.maker_fee_rate
    close_fee = spec.taker_fee_rate if fee_mode_close == "taker" else spec.maker_fee_rate
    
    # Max volume constrained by leverage tier
    vol_cap_by_leverage = max_volume_for_leverage(spec, leverage)
    
    # Max notional from margin
    max_notional_by_margin = margin_usdt * leverage
    
    # Determine position size
    if vol_contracts is None and notional_usdt is None:
        # Default: max size from margin/leverage, capped by tier
        vol_from_margin = max_notional_by_margin / (entry_price * spec.contract_size)
        vol_contracts = min(vol_from_margin, vol_cap_by_leverage)
    elif vol_contracts is None and notional_usdt is not None:
        vol_contracts = notional_usdt / (entry_price * spec.contract_size)
        vol_contracts = min(vol_contracts, vol_cap_by_leverage)
    else:
        # vol_contracts explicitly provided
        vol_contracts = min(float(vol_contracts), vol_cap_by_leverage)
    
    # Round down to valid contract step
    vol_contracts = round_down(vol_contracts, spec.vol_unit)
    
    if vol_contracts < spec.min_vol:
        raise TicketError(
            f"Position size {vol_contracts:.0f} below minimum {spec.min_vol:.0f} contracts; "
            f"increase margin or leverage"
        )
    
    # Calculate derived values
    qty_base = vol_contracts * spec.contract_size
    notional = qty_base * entry_price
    
    # Verify tier allows this leverage
    tier = pick_tier_for_volume(spec, vol_contracts)
    if leverage > tier.max_leverage:
        raise TicketError(
            f"Leverage {leverage}x not allowed for size {vol_contracts:.0f} contracts. "
            f"Tier {tier.level} max_leverage={tier.max_leverage}x. "
            f"Reduce leverage or position size."
        )
    
    return OrderTicket(
        side=side,
        entry_price=float(entry_price),
        leverage=float(leverage),
        margin_usdt=float(margin_usdt),
        vol_contracts=float(vol_contracts),
        qty_base=float(qty_base),
        notional_usdt=float(notional),
        tier=tier,
        open_fee_rate=float(open_fee),
        close_fee_rate=float(close_fee),
    )


def max_order_from_balance(
    spec: ContractSpec,
    *,
    entry_price: float,
    leverage: float,
    available_margin_usdt: float,
) -> MaxOrderInfo:
    """
    Calculate maximum order size from available margin.
    
    Approximates the app's "Max Long/Max Short" for isolated mode.
    
    Args:
        spec: Contract specification
        entry_price: Expected entry price
        leverage: Desired leverage
        available_margin_usdt: Available USDT for margin
    
    Returns:
        MaxOrderInfo with max contracts, qty, and notional
    """
    vol_cap_by_leverage = max_volume_for_leverage(spec, leverage)
    vol_cap_by_margin = (available_margin_usdt * leverage) / (entry_price * spec.contract_size)
    
    vol_max = round_down(min(vol_cap_by_leverage, vol_cap_by_margin), spec.vol_unit)
    vol_max = max(vol_max, 0)  # Ensure non-negative
    
    qty_max = vol_max * spec.contract_size
    notional_max = qty_max * entry_price
    
    tier = pick_tier_for_volume(spec, vol_max) if vol_max > 0 else spec.risk_tiers[0]
    
    return MaxOrderInfo(
        max_vol_contracts=float(vol_max),
        max_qty_base=float(qty_max),
        max_notional_usdt=float(notional_max),
        tier=tier,
        leverage=float(leverage),
        available_margin=float(available_margin_usdt),
    )
