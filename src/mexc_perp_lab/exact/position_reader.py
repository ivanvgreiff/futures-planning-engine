"""
Position reader for exact mode.

Reads open positions from MEXC and extracts liquidation price
as computed by the exchange engine.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from mexc_perp_lab.models import PositionInfo


class ExactModeError(RuntimeError):
    """Error in exact mode position reading."""
    pass


def _extract_liq_price(pos: Dict[str, Any]) -> Optional[float]:
    """
    Extract liquidation price from position payload.
    
    Field names vary across deployments/versions. Try common candidates.
    """
    candidates = [
        "liqPrice",
        "liquidationPrice", 
        "liquidatePrice",
        "estLiqPrice",
        "priceLiquidation",
        "liqPx",
    ]
    
    for k in candidates:
        if k in pos and pos[k] is not None:
            try:
                val = float(pos[k])
                if val > 0:
                    return val
            except (ValueError, TypeError):
                pass
    
    return None


def _extract_entry_price(pos: Dict[str, Any]) -> float:
    """
    Extract entry/average price from position payload.
    """
    candidates = [
        "openAvgPrice",
        "avgOpenPrice",
        "avgPrice",
        "openPrice",
        "holdAvgPrice",
        "entryPrice",
        "avgEntryPrice",
    ]
    
    for k in candidates:
        if k in pos and pos[k] is not None:
            try:
                return float(pos[k])
            except (ValueError, TypeError):
                pass
    
    raise ExactModeError(
        f"Could not find entry price field in position payload. "
        f"Available keys: {list(pos.keys())[:25]}"
    )


def _extract_size_contracts(pos: Dict[str, Any]) -> float:
    """
    Extract position size in contracts.
    """
    candidates = [
        "holdVol",
        "positionVol",
        "vol",
        "size",
        "openVol",
        "positionSize",
        "qty",
    ]
    
    for k in candidates:
        if k in pos and pos[k] is not None:
            try:
                return float(pos[k])
            except (ValueError, TypeError):
                pass
    
    return 0.0


def _extract_side(pos: Dict[str, Any]) -> str:
    """
    Extract position side (long/short) from payload.
    
    MEXC often uses numeric direction fields.
    """
    candidates = [
        "side",
        "posSide",
        "holdSide",
        "positionType",
        "positionSide",
        "direction",
    ]
    
    for k in candidates:
        if k in pos and pos[k] is not None:
            v = pos[k]
            
            # String value
            if isinstance(v, str):
                s = v.lower()
                if "long" in s or s == "buy":
                    return "long"
                if "short" in s or s == "sell":
                    return "short"
            
            # Numeric convention: 1=long, 2=short
            try:
                n = int(v)
                if n == 1:
                    return "long"
                if n == 2:
                    return "short"
            except (ValueError, TypeError):
                pass
    
    return "unknown"


def _extract_mark_price(pos: Dict[str, Any]) -> Optional[float]:
    """
    Extract mark/fair price from position payload.
    """
    candidates = [
        "fairPrice",
        "markPrice",
        "indexPrice",
        "markPx",
    ]
    
    for k in candidates:
        if k in pos and pos[k] is not None:
            try:
                return float(pos[k])
            except (ValueError, TypeError):
                pass
    
    return None


def _extract_pnl(pos: Dict[str, Any]) -> Optional[float]:
    """
    Extract unrealized PnL from position payload.
    """
    candidates = [
        "unrealizedPnl",
        "unRealizedProfit",
        "unrealisedPnl",
        "pnl",
        "holdFee",
    ]
    
    for k in candidates:
        if k in pos and pos[k] is not None:
            try:
                return float(pos[k])
            except (ValueError, TypeError):
                pass
    
    return None


def _extract_margin(pos: Dict[str, Any]) -> Optional[float]:
    """
    Extract position margin from payload.
    """
    candidates = [
        "margin",
        "imr",
        "initialMargin",
        "positionMargin",
        "holdMargin",
    ]
    
    for k in candidates:
        if k in pos and pos[k] is not None:
            try:
                return float(pos[k])
            except (ValueError, TypeError):
                pass
    
    return None


def _extract_leverage(pos: Dict[str, Any]) -> Optional[float]:
    """
    Extract leverage from position payload.
    """
    candidates = [
        "leverage",
        "lever",
        "lv",
    ]
    
    for k in candidates:
        if k in pos and pos[k] is not None:
            try:
                return float(pos[k])
            except (ValueError, TypeError):
                pass
    
    return None


def parse_position(pos: Dict[str, Any]) -> PositionInfo:
    """
    Parse a position payload into PositionInfo.
    
    Args:
        pos: Raw position dictionary from API
    
    Returns:
        Parsed PositionInfo
    """
    return PositionInfo(
        symbol=str(pos.get("symbol", "UNKNOWN")),
        side=_extract_side(pos),
        size_contracts=_extract_size_contracts(pos),
        entry_price=_extract_entry_price(pos),
        liq_price=_extract_liq_price(pos),
        mark_price=_extract_mark_price(pos),
        unrealized_pnl=_extract_pnl(pos),
        margin=_extract_margin(pos),
        leverage=_extract_leverage(pos),
    )


def get_exact_liquidation_for_symbol(
    client,  # MexcFuturesClient
    symbol: str,
) -> PositionInfo:
    """
    Get exact liquidation price from MEXC for an open position.
    
    This is the ground-truth liquidation price as computed by MEXC's engine.
    Requires an actual open position on the specified symbol.
    
    Args:
        client: Authenticated MexcFuturesClient
        symbol: Contract symbol (e.g., BTC_USDT)
    
    Returns:
        PositionInfo with liquidation price from exchange
    
    Raises:
        ExactModeError: If no position exists or parsing fails
    """
    positions = client.open_positions(symbol=symbol)
    
    if not positions:
        raise ExactModeError(
            f"No open positions for {symbol}. "
            "Exact mode requires an actual open position to read the exchange's "
            "computed liquidation price."
        )
    
    # Convert to list and find the largest position
    positions = list(positions)
    positions.sort(key=lambda p: abs(_extract_size_contracts(p)), reverse=True)
    pos = positions[0]
    
    info = parse_position(pos)
    
    # If mark price not in position payload, fetch separately
    if info.mark_price is None:
        try:
            fair, _ts = client.fair_price(symbol)
            info = PositionInfo(
                symbol=info.symbol,
                side=info.side,
                size_contracts=info.size_contracts,
                entry_price=info.entry_price,
                liq_price=info.liq_price,
                mark_price=fair,
                unrealized_pnl=info.unrealized_pnl,
                margin=info.margin,
                leverage=info.leverage,
            )
        except Exception:
            pass  # Keep None if fair price fetch fails
    
    return info


def get_all_positions(client) -> List[PositionInfo]:
    """
    Get all open positions.
    
    Args:
        client: Authenticated MexcFuturesClient
    
    Returns:
        List of PositionInfo for all open positions
    """
    positions = client.open_positions()
    
    if not positions:
        return []
    
    return [parse_position(p) for p in positions if _extract_size_contracts(p) > 0]
