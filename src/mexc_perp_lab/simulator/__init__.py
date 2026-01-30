"""
Simulator subpackage for order ticket building and liquidation estimation.
"""

from mexc_perp_lab.simulator.ticket import (
    build_ticket_from_margin,
    max_order_from_balance,
    parse_contract_detail,
    pick_tier_for_volume,
    max_volume_for_leverage,
)
from mexc_perp_lab.simulator.liquidation import (
    liquidation_price_estimate,
    liquidation_price_bisect,
    SimulatorError,
)

__all__ = [
    "build_ticket_from_margin",
    "max_order_from_balance",
    "parse_contract_detail",
    "pick_tier_for_volume",
    "max_volume_for_leverage",
    "liquidation_price_estimate",
    "liquidation_price_bisect",
    "SimulatorError",
]
