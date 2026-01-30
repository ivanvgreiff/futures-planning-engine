"""
Output formatting utilities for simulator results.

Formats data to match the visual style of the MEXC app.
"""

from __future__ import annotations

from typing import Optional

from mexc_perp_lab.models import ContractSpec, OrderTicket, MaxOrderInfo


def format_price(price: float, price_unit: float = 0.1) -> str:
    """Format price with appropriate precision."""
    if price_unit >= 1:
        return f"{price:,.0f}"
    elif price_unit >= 0.1:
        return f"{price:,.1f}"
    elif price_unit >= 0.01:
        return f"{price:,.2f}"
    elif price_unit >= 0.001:
        return f"{price:,.3f}"
    else:
        return f"{price:,.4f}"


def format_usdt(amount: float) -> str:
    """Format USDT amount."""
    if abs(amount) >= 1000:
        return f"{amount:,.2f}"
    elif abs(amount) >= 1:
        return f"{amount:.2f}"
    else:
        return f"{amount:.4f}"


def format_contracts(vol: float) -> str:
    """Format contract volume."""
    return f"{vol:,.0f}"


def format_qty(qty: float, symbol: str = "BTC") -> str:
    """Format base quantity."""
    return f"{qty:.6f} {symbol}"


def format_percentage(pct: float) -> str:
    """Format percentage with sign."""
    if pct >= 0:
        return f"+{pct:.2f}%"
    else:
        return f"{pct:.2f}%"


def format_leverage(leverage: float) -> str:
    """Format leverage."""
    return f"{leverage:.0f}x"


def format_ticket_summary(
    ticket: OrderTicket,
    spec: ContractSpec,
    liq_price: float,
    fair_price: Optional[float] = None,
) -> str:
    """
    Format order ticket as a summary string similar to app display.
    
    Args:
        ticket: Order ticket
        spec: Contract specification
        liq_price: Calculated liquidation price
        fair_price: Current fair/mark price (optional)
    
    Returns:
        Formatted multi-line summary
    """
    lines = [
        f"═══════════════════════════════════════",
        f"  {spec.symbol}  {ticket.side.upper()}  {format_leverage(ticket.leverage)}",
        f"═══════════════════════════════════════",
        f"",
        f"  Entry Price:      {format_price(ticket.entry_price, spec.price_unit)}",
    ]
    
    if fair_price:
        lines.append(f"  Fair Price:       {format_price(fair_price, spec.price_unit)}")
    
    liq_dist = (liq_price - ticket.entry_price) / ticket.entry_price * 100
    
    lines.extend([
        f"  Liquidation:      {format_price(liq_price, spec.price_unit)} ({format_percentage(liq_dist)})",
        f"",
        f"  ─────────────────────────────────────",
        f"  Position Size",
        f"  ─────────────────────────────────────",
        f"  Contracts:        {format_contracts(ticket.vol_contracts)}",
        f"  Quantity:         {format_qty(ticket.qty_base)}",
        f"  Notional:         {format_usdt(ticket.notional_usdt)} USDT",
        f"",
        f"  ─────────────────────────────────────",
        f"  Margin & Fees",
        f"  ─────────────────────────────────────",
        f"  Isolated Margin:  {format_usdt(ticket.margin_usdt)} USDT",
        f"  Open Fee:         {format_usdt(ticket.open_fee_paid)} USDT ({ticket.open_fee_rate:.4%})",
        f"  Collateral:       {format_usdt(ticket.collateral)} USDT",
        f"",
        f"  ─────────────────────────────────────",
        f"  Risk Tier",
        f"  ─────────────────────────────────────",
        f"  Tier Level:       {ticket.tier.level}",
        f"  MMR:              {ticket.tier.mmr:.4%}",
        f"  Max Leverage:     {format_leverage(ticket.tier.max_leverage)}",
        f"  Liq Fee Rate:     {spec.liquidation_fee_rate:.4%}",
        f"",
        f"═══════════════════════════════════════",
    ])
    
    return "\n".join(lines)


def format_max_order_summary(info: MaxOrderInfo, spec: ContractSpec) -> str:
    """
    Format max order info as a summary string.
    
    Args:
        info: Max order calculation result
        spec: Contract specification
    
    Returns:
        Formatted summary
    """
    lines = [
        f"═══════════════════════════════════════",
        f"  MAX ORDER @ {format_leverage(info.leverage)}",
        f"═══════════════════════════════════════",
        f"",
        f"  Available Margin: {format_usdt(info.available_margin)} USDT",
        f"",
        f"  Max Contracts:    {format_contracts(info.max_vol_contracts)}",
        f"  Max Quantity:     {format_qty(info.max_qty_base)}",
        f"  Max Notional:     {format_usdt(info.max_notional_usdt)} USDT",
        f"",
        f"  Risk Tier:        {info.tier.level}",
        f"  Tier Max Vol:     {format_contracts(info.tier.max_vol_contracts)}",
        f"",
        f"═══════════════════════════════════════",
    ]
    
    return "\n".join(lines)


def format_contract_spec(spec: ContractSpec) -> str:
    """
    Format contract specification as a summary.
    
    Args:
        spec: Contract specification
    
    Returns:
        Formatted summary
    """
    lines = [
        f"═══════════════════════════════════════",
        f"  CONTRACT: {spec.symbol}",
        f"═══════════════════════════════════════",
        f"",
        f"  Contract Size:    {spec.contract_size}",
        f"  Price Unit:       {spec.price_unit}",
        f"  Vol Unit:         {spec.vol_unit}",
        f"  Min Vol:          {format_contracts(spec.min_vol)}",
        f"  Max Vol:          {format_contracts(spec.max_vol)}",
        f"  Settle Coin:      {spec.settle_coin}",
        f"",
        f"  ─────────────────────────────────────",
        f"  Fee Rates",
        f"  ─────────────────────────────────────",
        f"  Taker Fee:        {spec.taker_fee_rate:.4%}",
        f"  Maker Fee:        {spec.maker_fee_rate:.4%}",
        f"  Liquidation Fee:  {spec.liquidation_fee_rate:.4%}",
        f"",
        f"  ─────────────────────────────────────",
        f"  Risk Tiers ({len(spec.risk_tiers)} levels)",
        f"  ─────────────────────────────────────",
    ]
    
    for tier in spec.risk_tiers[:10]:  # Show first 10 tiers
        lines.append(
            f"  Tier {tier.level:2d}: "
            f"vol≤{tier.max_vol_contracts:>12,.0f}  "
            f"mmr={tier.mmr:.4%}  "
            f"max={tier.max_leverage:.0f}x"
        )
    
    if len(spec.risk_tiers) > 10:
        lines.append(f"  ... and {len(spec.risk_tiers) - 10} more tiers")
    
    lines.extend([
        f"",
        f"═══════════════════════════════════════",
    ])
    
    return "\n".join(lines)
