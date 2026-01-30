"""
Rounding and precision utilities.

Handles the specific rounding rules used by MEXC for prices,
volumes, and amounts.
"""

from __future__ import annotations

import math
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP


def round_down(value: float, step: float) -> float:
    """
    Round value down to the nearest step.
    
    Used for contract volumes which must be multiples of vol_unit.
    
    Args:
        value: Value to round
        step: Step size (e.g., 1 for integer contracts)
    
    Returns:
        Rounded value
    
    Examples:
        >>> round_down(10.7, 1)
        10.0
        >>> round_down(0.0057, 0.001)
        0.005
    """
    if step <= 0:
        return value
    return math.floor(value / step) * step


def round_to_tick(price: float, tick_size: float) -> float:
    """
    Round price to the nearest tick.
    
    Used for order prices which must be multiples of price_unit.
    
    Args:
        price: Price to round
        tick_size: Tick size (e.g., 0.1 for BTC)
    
    Returns:
        Rounded price
    """
    if tick_size <= 0:
        return price
    return round(price / tick_size) * tick_size


def round_to_precision(value: float, precision: int) -> float:
    """
    Round value to a specific decimal precision.
    
    Args:
        value: Value to round
        precision: Number of decimal places
    
    Returns:
        Rounded value
    """
    if precision < 0:
        precision = 0
    factor = 10 ** precision
    return round(value * factor) / factor


def decimal_round_down(value: float, step: float) -> Decimal:
    """
    Precise decimal round-down for financial calculations.
    
    Args:
        value: Value to round
        step: Step size
    
    Returns:
        Rounded Decimal value
    """
    if step <= 0:
        return Decimal(str(value))
    
    d_value = Decimal(str(value))
    d_step = Decimal(str(step))
    
    return (d_value / d_step).to_integral_value(rounding=ROUND_DOWN) * d_step


def decimal_round_tick(price: float, tick_size: float) -> Decimal:
    """
    Precise decimal tick rounding for order prices.
    
    Args:
        price: Price to round
        tick_size: Tick size
    
    Returns:
        Rounded Decimal price
    """
    if tick_size <= 0:
        return Decimal(str(price))
    
    d_price = Decimal(str(price))
    d_tick = Decimal(str(tick_size))
    
    return (d_price / d_tick).to_integral_value(rounding=ROUND_HALF_UP) * d_tick


def get_decimal_places(step: float) -> int:
    """
    Determine number of decimal places from a step size.
    
    Args:
        step: Step size (e.g., 0.01 -> 2 decimal places)
    
    Returns:
        Number of decimal places
    """
    if step >= 1:
        return 0
    
    d = Decimal(str(step))
    return max(0, -d.as_tuple().exponent)


def format_with_precision(value: float, step: float) -> str:
    """
    Format a value with appropriate precision based on step size.
    
    Args:
        value: Value to format
        step: Step size determining precision
    
    Returns:
        Formatted string
    """
    places = get_decimal_places(step)
    return f"{value:.{places}f}"
