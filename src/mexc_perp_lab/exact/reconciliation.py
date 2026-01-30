"""
Reconciliation between simulator and exact mode.

Compares simulator estimates to actual exchange values to
validate accuracy and identify discrepancies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from mexc_perp_lab.models import ContractSpec, OrderTicket, PositionInfo


@dataclass
class ReconciliationReport:
    """
    Report comparing simulator vs exact (exchange) values.
    """
    
    symbol: str
    side: str
    
    # Entry comparison
    entry_price: float
    
    # Liquidation comparison
    simulator_liq_price: Optional[float]
    exact_liq_price: Optional[float]
    liq_price_delta: Optional[float]
    liq_price_delta_pct: Optional[float]
    
    # Position size comparison
    simulator_contracts: Optional[float]
    exact_contracts: Optional[float]
    contracts_delta: Optional[float]
    
    # Mark price at comparison time
    mark_price: Optional[float]
    
    # Assessment
    is_match: bool
    match_threshold_pct: float
    notes: str
    
    def __str__(self) -> str:
        lines = [
            f"═══════════════════════════════════════════════════",
            f"  RECONCILIATION REPORT: {self.symbol} {self.side.upper()}",
            f"═══════════════════════════════════════════════════",
            f"",
            f"  Entry Price:          {self.entry_price:,.2f}",
            f"  Mark Price:           {self.mark_price:,.2f}" if self.mark_price else "  Mark Price:           N/A",
            f"",
            f"  ─────────────────────────────────────────────────",
            f"  Liquidation Price Comparison",
            f"  ─────────────────────────────────────────────────",
            f"  Simulator:            {self.simulator_liq_price:,.2f}" if self.simulator_liq_price else "  Simulator:            N/A",
            f"  Exchange (exact):     {self.exact_liq_price:,.2f}" if self.exact_liq_price else "  Exchange (exact):     N/A",
        ]
        
        if self.liq_price_delta is not None:
            lines.append(f"  Delta:                {self.liq_price_delta:+,.2f} ({self.liq_price_delta_pct:+.4f}%)")
        
        lines.extend([
            f"",
            f"  ─────────────────────────────────────────────────",
            f"  Position Size Comparison",
            f"  ─────────────────────────────────────────────────",
        ])
        
        if self.simulator_contracts is not None:
            lines.append(f"  Simulator:            {self.simulator_contracts:,.0f} contracts")
        if self.exact_contracts is not None:
            lines.append(f"  Exchange:             {self.exact_contracts:,.0f} contracts")
        if self.contracts_delta is not None:
            lines.append(f"  Delta:                {self.contracts_delta:+,.0f}")
        
        lines.extend([
            f"",
            f"  ─────────────────────────────────────────────────",
            f"  Assessment",
            f"  ─────────────────────────────────────────────────",
            f"  Match (within {self.match_threshold_pct}%): {'✓ YES' if self.is_match else '✗ NO'}",
            f"  Notes: {self.notes}",
            f"",
            f"═══════════════════════════════════════════════════",
        ])
        
        return "\n".join(lines)


def compare_simulator_vs_exact(
    *,
    simulator_liq_price: Optional[float],
    exact_position: PositionInfo,
    simulator_ticket: Optional[OrderTicket] = None,
    match_threshold_pct: float = 0.1,
) -> ReconciliationReport:
    """
    Compare simulator estimate to exact exchange value.
    
    Args:
        simulator_liq_price: Liquidation price from simulator
        exact_position: Position info from exchange (exact mode)
        simulator_ticket: Optional ticket for size comparison
        match_threshold_pct: Percentage threshold for "match" (default 0.1%)
    
    Returns:
        ReconciliationReport with comparison details
    """
    exact_liq = exact_position.liq_price
    
    # Calculate deltas
    liq_delta: Optional[float] = None
    liq_delta_pct: Optional[float] = None
    
    if simulator_liq_price is not None and exact_liq is not None and exact_liq > 0:
        liq_delta = simulator_liq_price - exact_liq
        liq_delta_pct = (liq_delta / exact_liq) * 100
    
    # Size comparison
    simulator_contracts: Optional[float] = None
    contracts_delta: Optional[float] = None
    
    if simulator_ticket is not None:
        simulator_contracts = simulator_ticket.vol_contracts
        if exact_position.size_contracts > 0:
            contracts_delta = simulator_contracts - exact_position.size_contracts
    
    # Determine match
    is_match = False
    notes = ""
    
    if liq_delta_pct is not None:
        is_match = abs(liq_delta_pct) <= match_threshold_pct
        if is_match:
            notes = f"Simulator within {match_threshold_pct}% of exchange value"
        else:
            notes = f"Simulator differs by {liq_delta_pct:+.4f}% from exchange"
    elif exact_liq is None:
        notes = "Exchange did not return liquidation price"
    elif simulator_liq_price is None:
        notes = "Simulator could not calculate liquidation price"
    
    return ReconciliationReport(
        symbol=exact_position.symbol,
        side=exact_position.side,
        entry_price=exact_position.entry_price,
        simulator_liq_price=simulator_liq_price,
        exact_liq_price=exact_liq,
        liq_price_delta=liq_delta,
        liq_price_delta_pct=liq_delta_pct,
        simulator_contracts=simulator_contracts,
        exact_contracts=exact_position.size_contracts if exact_position.size_contracts > 0 else None,
        contracts_delta=contracts_delta,
        mark_price=exact_position.mark_price,
        is_match=is_match,
        match_threshold_pct=match_threshold_pct,
        notes=notes,
    )


def validate_simulator_accuracy(
    spec: ContractSpec,
    positions: list,  # List[PositionInfo]
    match_threshold_pct: float = 0.1,
) -> list:  # List[ReconciliationReport]
    """
    Validate simulator accuracy against multiple positions.
    
    Args:
        spec: Contract specification
        positions: List of exact positions to validate against
        match_threshold_pct: Threshold for match determination
    
    Returns:
        List of ReconciliationReports
    """
    from mexc_perp_lab.simulator.ticket import build_ticket_from_margin, pick_tier_for_volume
    from mexc_perp_lab.simulator.liquidation import liquidation_price_estimate
    
    reports = []
    
    for pos in positions:
        # Try to reconstruct a ticket from the position
        try:
            # We need to estimate margin from position data
            tier = pick_tier_for_volume(spec, pos.size_contracts)
            qty = pos.size_contracts * spec.contract_size
            notional = qty * pos.entry_price
            
            # Estimate margin (this is approximate)
            margin_est = pos.margin if pos.margin else (notional / (pos.leverage or 10))
            
            ticket = build_ticket_from_margin(
                spec,
                side=pos.side,
                entry_price=pos.entry_price,
                leverage=pos.leverage or 10,
                margin_usdt=margin_est,
                vol_contracts=pos.size_contracts,
            )
            
            sim_liq = liquidation_price_estimate(spec, ticket)
        except Exception as e:
            sim_liq = None
            ticket = None
        
        report = compare_simulator_vs_exact(
            simulator_liq_price=sim_liq,
            exact_position=pos,
            simulator_ticket=ticket,
            match_threshold_pct=match_threshold_pct,
        )
        reports.append(report)
    
    return reports
