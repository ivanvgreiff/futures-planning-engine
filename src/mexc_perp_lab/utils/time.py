"""
Time utilities for MEXC API interactions.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone


def now_ms() -> int:
    """
    Get current time in milliseconds.
    
    Used for API request timestamps.
    """
    return int(time.time() * 1000)


def now_s() -> int:
    """
    Get current time in seconds.
    """
    return int(time.time())


def format_timestamp(ts_ms: int, include_ms: bool = False) -> str:
    """
    Format a millisecond timestamp as human-readable string.
    
    Args:
        ts_ms: Timestamp in milliseconds
        include_ms: Whether to include milliseconds in output
    
    Returns:
        Formatted datetime string
    """
    dt = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
    
    if include_ms:
        return dt.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] + " UTC"
    return dt.strftime("%Y-%m-%d %H:%M:%S UTC")


def format_timestamp_local(ts_ms: int) -> str:
    """
    Format a timestamp in local timezone.
    
    Args:
        ts_ms: Timestamp in milliseconds
    
    Returns:
        Formatted datetime string in local time
    """
    dt = datetime.fromtimestamp(ts_ms / 1000)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def ms_to_seconds(ts_ms: int) -> float:
    """Convert milliseconds to seconds."""
    return ts_ms / 1000


def seconds_to_ms(ts_s: float) -> int:
    """Convert seconds to milliseconds."""
    return int(ts_s * 1000)


def format_duration(ms: int) -> str:
    """
    Format a duration in milliseconds as human-readable string.
    
    Args:
        ms: Duration in milliseconds
    
    Returns:
        Formatted duration (e.g., "2h 30m 15s")
    """
    seconds = ms // 1000
    minutes = seconds // 60
    hours = minutes // 60
    
    seconds = seconds % 60
    minutes = minutes % 60
    
    parts = []
    if hours > 0:
        parts.append(f"{hours}h")
    if minutes > 0:
        parts.append(f"{minutes}m")
    if seconds > 0 or not parts:
        parts.append(f"{seconds}s")
    
    return " ".join(parts)


def format_countdown(target_ms: int) -> str:
    """
    Format time remaining until a target timestamp.
    
    Args:
        target_ms: Target timestamp in milliseconds
    
    Returns:
        Formatted countdown string
    """
    remaining = target_ms - now_ms()
    
    if remaining <= 0:
        return "00:00:00"
    
    seconds = remaining // 1000
    minutes = seconds // 60
    hours = minutes // 60
    
    seconds = seconds % 60
    minutes = minutes % 60
    
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
