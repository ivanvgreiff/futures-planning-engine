"""
PnL calculations for linear USDT-margined perpetual positions.

For a linear contract:
- Position size is in base coin (BTC)
- PnL is linear in price and settled in USDT
"""

from __future__ import annotations

from decimal import Decimal


def pnl_short_linear(q_btc: Decimal, avg_entry: Decimal, price: Decimal) -> Decimal:
    """
    Calculate PnL for a short position on a linear USDT-margined perpetual.

    Formula:
        PnL(P) = q × (P_avg - P)

    Where:
        q = BTC quantity (positive)
        P_avg = average entry price
        P = current/mark price

    Args:
        q_btc: Position size in BTC (positive for short)
        avg_entry: Average entry price (USDT)
        price: Current price to calculate PnL at (USDT)

    Returns:
        PnL in USDT (positive = profit, negative = loss)

    Example:
        Short 0.01 BTC at 65000, price drops to 60000:
        >>> pnl_short_linear(Decimal("0.01"), Decimal("65000"), Decimal("60000"))
        Decimal('50')  # Profit of 50 USDT
    """
    return q_btc * (avg_entry - price)


def pnl_long_linear(q_btc: Decimal, avg_entry: Decimal, price: Decimal) -> Decimal:
    """
    Calculate PnL for a long position on a linear USDT-margined perpetual.

    Formula:
        PnL(P) = q × (P - P_avg)

    Args:
        q_btc: Position size in BTC (positive for long)
        avg_entry: Average entry price (USDT)
        price: Current price to calculate PnL at (USDT)

    Returns:
        PnL in USDT (positive = profit, negative = loss)
    """
    return q_btc * (price - avg_entry)
