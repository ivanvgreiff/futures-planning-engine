"""
Math utilities for high-precision decimal calculations.

Uses Python's Decimal for exact arithmetic in financial calculations,
avoiding floating-point precision issues.
"""

from __future__ import annotations

from decimal import Decimal, getcontext, ROUND_HALF_UP


def set_precision(places: int = 50) -> None:
    """
    Set global decimal precision.

    Args:
        places: Number of significant digits for Decimal operations
    """
    getcontext().prec = places


def quantize(x: Decimal, places: int = 4) -> Decimal:
    """
    Round decimal to specified decimal places for display.

    Args:
        x: Decimal value to round
        places: Number of decimal places

    Returns:
        Rounded Decimal value

    Example:
        >>> quantize(Decimal("74198.123456"), 2)
        Decimal('74198.12')
    """
    return x.quantize(Decimal(10) ** -places, rounding=ROUND_HALF_UP)
