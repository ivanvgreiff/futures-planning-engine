"""
Configuration management for MEXC Perpetual Lab.

Loads settings from environment variables or .env file.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

# Try to load dotenv if available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


@dataclass
class MexcConfig:
    """Configuration for MEXC API client."""
    
    access_key: Optional[str] = None
    secret_key: Optional[str] = None
    base_url: str = "https://contract.mexc.com"
    timeout_s: float = 10.0
    recv_window_ms: int = 10000
    
    @classmethod
    def from_env(cls) -> "MexcConfig":
        """Load configuration from environment variables."""
        return cls(
            access_key=os.getenv("MEXC_ACCESS_KEY"),
            secret_key=os.getenv("MEXC_SECRET_KEY"),
            base_url=os.getenv("MEXC_BASE_URL", "https://contract.mexc.com"),
            timeout_s=float(os.getenv("MEXC_TIMEOUT", "10")),
            recv_window_ms=int(os.getenv("MEXC_RECV_WINDOW", "10000")),
        )
    
    @property
    def has_credentials(self) -> bool:
        """Check if API credentials are configured."""
        return bool(self.access_key and self.secret_key)


# Symbol mapping: user-friendly -> MEXC format
SYMBOL_MAP = {
    "BTCUSDT": "BTC_USDT",
    "ETHUSDT": "ETH_USDT",
    "SOLUSDT": "SOL_USDT",
    "XRPUSDT": "XRP_USDT",
    "DOGEUSDT": "DOGE_USDT",
    "ADAUSDT": "ADA_USDT",
    "AVAXUSDT": "AVAX_USDT",
    "DOTUSDT": "DOT_USDT",
    "LINKUSDT": "LINK_USDT",
    "MATICUSDT": "MATIC_USDT",
}


def normalize_symbol(symbol: str) -> str:
    """
    Normalize symbol to MEXC format (e.g., BTCUSDT -> BTC_USDT).
    
    Args:
        symbol: Symbol in any format (BTCUSDT, BTC_USDT, btcusdt)
    
    Returns:
        Symbol in MEXC format (BTC_USDT)
    """
    symbol = symbol.upper().strip()
    
    # If already in MEXC format
    if "_" in symbol:
        return symbol
    
    # Check mapping
    if symbol in SYMBOL_MAP:
        return SYMBOL_MAP[symbol]
    
    # Try to auto-convert (assumes USDT suffix)
    if symbol.endswith("USDT"):
        base = symbol[:-4]
        return f"{base}_USDT"
    
    # Return as-is if no conversion found
    return symbol


# Default configuration instance
default_config = MexcConfig.from_env()
