"""
MEXC Perpetual Futures Lab

A research toolkit for MEXC USDT-M perpetual futures liquidation analysis.
Supports both simulator mode (estimate from contract params) and exact mode
(read from actual open positions).

Also includes strategy planning tools for idealized position simulations.
"""

__version__ = "0.1.0"

from mexc_perp_lab.models import (
    ContractSpec,
    RiskTier,
    OrderTicket,
    PositionInfo,
)
from mexc_perp_lab.mexc_client import MexcFuturesClient, MexcApiError
from mexc_perp_lab.simulator import (
    build_ticket_from_margin,
    liquidation_price_estimate,
    max_order_from_balance,
    parse_contract_detail,
)
from mexc_perp_lab.exact import get_exact_liquidation_for_symbol
from mexc_perp_lab.core import Futures
from mexc_perp_lab.strategies import (
    StrategyParams,
    StepResult,
    simulate_doubling_short,
)

__all__ = [
    # Version
    "__version__",
    # Core
    "Futures",
    # Models
    "ContractSpec",
    "RiskTier",
    "OrderTicket",
    "PositionInfo",
    # Client
    "MexcFuturesClient",
    "MexcApiError",
    # Simulator
    "build_ticket_from_margin",
    "liquidation_price_estimate",
    "max_order_from_balance",
    "parse_contract_detail",
    # Exact
    "get_exact_liquidation_for_symbol",
    # Strategies
    "StrategyParams",
    "StepResult",
    "simulate_doubling_short",
]
