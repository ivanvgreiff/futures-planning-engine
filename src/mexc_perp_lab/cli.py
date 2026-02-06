"""
Command-line interface for MEXC Perpetual Lab.

Provides commands for:
- simulate: Estimate liquidation for hypothetical positions
- exact: Read liquidation from actual open positions
- max: Calculate maximum order size
- contract: Show contract specifications
- reconcile: Compare simulator vs exchange
- doubling: Simulate save-by-doubling short strategy
"""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from typing import Optional

from mexc_perp_lab.config import MexcConfig, normalize_symbol
from mexc_perp_lab.mexc_client import MexcFuturesClient, MexcApiError
from mexc_perp_lab.simulator.ticket import (
    build_ticket_from_margin,
    max_order_from_balance,
    parse_contract_detail,
    TicketError,
)
from mexc_perp_lab.simulator.liquidation import (
    liquidation_price_estimate,
    liquidation_distance_pct,
    SimulatorError,
)
from mexc_perp_lab.simulator.formatting import (
    format_ticket_summary,
    format_max_order_summary,
    format_contract_spec,
)
from mexc_perp_lab.exact.position_reader import (
    get_exact_liquidation_for_symbol,
    get_all_positions,
    ExactModeError,
)
from mexc_perp_lab.exact.reconciliation import compare_simulator_vs_exact
from mexc_perp_lab.strategies.doubling_short import (
    StrategyParams,
    simulate_doubling_short,
    closed_form_ratio,
    set_precision,
    quantize,
)


def create_client() -> MexcFuturesClient:
    """Create MEXC client from environment configuration."""
    config = MexcConfig.from_env()
    return MexcFuturesClient.from_config(config)


def cmd_simulate(args: argparse.Namespace) -> int:
    """Simulate liquidation price for a hypothetical position."""
    client = create_client()
    symbol = normalize_symbol(args.symbol)
    
    try:
        # Fetch contract details
        print(f"Fetching contract details for {symbol}...")
        detail = client.contract_detail(symbol)
        spec = parse_contract_detail(detail)
        
        # Fetch current fair price
        fair_price, ts = client.fair_price(symbol)
        print(f"Fair price: {fair_price:,.2f} (ts: {ts})")
        
        # Use provided entry or fair price
        entry = args.entry if args.entry else fair_price
        
        # Build order ticket
        ticket = build_ticket_from_margin(
            spec,
            side=args.side,
            entry_price=entry,
            leverage=args.leverage,
            margin_usdt=args.margin,
            vol_contracts=args.vol,
            notional_usdt=args.notional,
            fee_mode_open=args.fee_mode,
            fee_mode_close="taker",
        )
        
        # Calculate liquidation
        liq_price = liquidation_price_estimate(spec, ticket)
        
        # Display results
        print()
        print(format_ticket_summary(ticket, spec, liq_price, fair_price))
        
        return 0
        
    except (MexcApiError, TicketError, SimulatorError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def cmd_exact(args: argparse.Namespace) -> int:
    """Read exact liquidation from open position."""
    config = MexcConfig.from_env()
    
    if not config.has_credentials:
        print("Error: MEXC_ACCESS_KEY and MEXC_SECRET_KEY required for exact mode.", file=sys.stderr)
        print("Set these environment variables or create a .env file.", file=sys.stderr)
        return 1
    
    client = MexcFuturesClient.from_config(config)
    symbol = normalize_symbol(args.symbol)
    
    try:
        print(f"Fetching open position for {symbol}...")
        info = get_exact_liquidation_for_symbol(client, symbol)
        
        print()
        print("═══════════════════════════════════════")
        print(f"  EXACT MODE: {info.symbol}")
        print("═══════════════════════════════════════")
        print()
        print(f"  Side:             {info.side.upper()}")
        print(f"  Size:             {info.size_contracts:,.0f} contracts")
        print(f"  Entry Price:      {info.entry_price:,.2f}")
        
        if info.liq_price:
            dist = liquidation_distance_pct(info.entry_price, info.liq_price)
            print(f"  Liquidation:      {info.liq_price:,.2f} ({dist:+.2f}%)")
        else:
            print(f"  Liquidation:      N/A")
        
        if info.mark_price:
            print(f"  Mark Price:       {info.mark_price:,.2f}")
        if info.unrealized_pnl is not None:
            print(f"  Unrealized PnL:   {info.unrealized_pnl:+,.2f} USDT")
        if info.margin is not None:
            print(f"  Margin:           {info.margin:,.2f} USDT")
        if info.leverage is not None:
            print(f"  Leverage:         {info.leverage:.0f}x")
        
        print()
        print("═══════════════════════════════════════")
        
        return 0
        
    except (MexcApiError, ExactModeError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def cmd_max(args: argparse.Namespace) -> int:
    """Calculate maximum order size."""
    client = create_client()
    symbol = normalize_symbol(args.symbol)
    
    try:
        print(f"Fetching contract details for {symbol}...")
        detail = client.contract_detail(symbol)
        spec = parse_contract_detail(detail)
        
        # Fetch current fair price if entry not provided
        entry = args.entry
        if entry is None:
            fair_price, _ = client.fair_price(symbol)
            entry = fair_price
            print(f"Using fair price: {entry:,.2f}")
        
        # Calculate max order
        info = max_order_from_balance(
            spec,
            entry_price=entry,
            leverage=args.leverage,
            available_margin_usdt=args.available,
        )
        
        print()
        print(format_max_order_summary(info, spec))
        
        return 0
        
    except (MexcApiError, TicketError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def cmd_contract(args: argparse.Namespace) -> int:
    """Show contract specification."""
    client = create_client()
    symbol = normalize_symbol(args.symbol)
    
    try:
        print(f"Fetching contract details for {symbol}...")
        detail = client.contract_detail(symbol)
        spec = parse_contract_detail(detail)
        
        print()
        print(format_contract_spec(spec))
        
        if args.raw:
            print()
            print("Raw API response:")
            import json
            print(json.dumps(detail, indent=2))
        
        return 0
        
    except MexcApiError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def cmd_positions(args: argparse.Namespace) -> int:
    """List all open positions."""
    config = MexcConfig.from_env()
    
    if not config.has_credentials:
        print("Error: MEXC_ACCESS_KEY and MEXC_SECRET_KEY required.", file=sys.stderr)
        return 1
    
    client = MexcFuturesClient.from_config(config)
    
    try:
        positions = get_all_positions(client)
        
        if not positions:
            print("No open positions.")
            return 0
        
        print()
        print("═══════════════════════════════════════")
        print(f"  OPEN POSITIONS ({len(positions)})")
        print("═══════════════════════════════════════")
        
        for pos in positions:
            print()
            print(f"  {pos}")
        
        print()
        print("═══════════════════════════════════════")
        
        return 0
        
    except MexcApiError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def cmd_reconcile(args: argparse.Namespace) -> int:
    """Compare simulator to exact exchange value."""
    config = MexcConfig.from_env()
    
    if not config.has_credentials:
        print("Error: MEXC_ACCESS_KEY and MEXC_SECRET_KEY required.", file=sys.stderr)
        return 1
    
    client = MexcFuturesClient.from_config(config)
    symbol = normalize_symbol(args.symbol)
    
    try:
        # Get exact position
        print(f"Fetching open position for {symbol}...")
        exact_pos = get_exact_liquidation_for_symbol(client, symbol)
        
        # Get contract spec
        detail = client.contract_detail(symbol)
        spec = parse_contract_detail(detail)
        
        # Build simulator ticket to match the position
        # This is approximate since we don't know exact original margin
        margin_est = exact_pos.margin if exact_pos.margin else (
            (exact_pos.size_contracts * spec.contract_size * exact_pos.entry_price) 
            / (exact_pos.leverage or 10)
        )
        
        try:
            ticket = build_ticket_from_margin(
                spec,
                side=exact_pos.side,
                entry_price=exact_pos.entry_price,
                leverage=exact_pos.leverage or 10,
                margin_usdt=margin_est,
                vol_contracts=exact_pos.size_contracts,
            )
            sim_liq = liquidation_price_estimate(spec, ticket)
        except Exception as e:
            print(f"Warning: Could not simulate position: {e}")
            sim_liq = None
            ticket = None
        
        # Generate report
        report = compare_simulator_vs_exact(
            simulator_liq_price=sim_liq,
            exact_position=exact_pos,
            simulator_ticket=ticket,
            match_threshold_pct=args.threshold,
        )
        
        print()
        print(report)
        
        return 0 if report.is_match else 1
        
    except (MexcApiError, ExactModeError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def cmd_ping(args: argparse.Namespace) -> int:
    """Test API connectivity."""
    client = create_client()
    
    try:
        ts = client.ping()
        print(f"MEXC API is reachable. Server time: {ts}")
        return 0
    except MexcApiError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def cmd_doubling(args: argparse.Namespace) -> int:
    """Simulate save-by-doubling short strategy."""
    set_precision(60)
    
    # Build params
    entry = Decimal(str(args.entry))
    notional = Decimal(str(args.notional))
    leverage = Decimal(str(args.leverage))
    close_price = Decimal(str(args.close_price))
    
    target_liq = Decimal(str(args.target_liq)) if args.target_liq else None
    
    params = StrategyParams(
        entry_price=entry,
        initial_notional=notional,
        leverage=leverage,
        target_first_liq=target_liq,
    )
    
    m = params.margin_fraction()
    r = closed_form_ratio(m)
    
    results = simulate_doubling_short(params, steps=args.steps, close_price=close_price)
    
    # Print header (using ASCII for Windows compatibility)
    print()
    print("=" * 91)
    print("  SAVE-BY-DOUBLING SHORT STRATEGY SIMULATION")
    print("=" * 91)
    print()
    print(f"  Entry Price (P0):      {entry:,.2f}")
    print(f"  Initial Notional (N0): {notional:,.2f} USDT")
    print(f"  Leverage:              {leverage}x")
    print(f"  Close Price:           {close_price:,.2f}")
    print()
    print(f"  Calibrated m:          {float(m):.10f}")
    if target_liq:
        print(f"  (calibrated from target liq: {target_liq:,.2f})")
    else:
        print(f"  (using textbook m = 1/L)")
    print(f"  Geometric ratio r:     {float(r):.10f}")
    print()
    print("-" * 91)
    print(f"{'Step':>4} | {'N_tot':>10} | {'P_avg':>12} | {'P_liq':>12} | {'IM_cum':>10} | {'PnL@liq':>10} | {'PnL@close':>12} | {'PnL/IM':>7}")
    print("-" * 91)
    
    for s in results:
        print(
            f"{s.step:>4} | "
            f"{float(s.total_notional):>10,.0f} | "
            f"{float(quantize(s.avg_entry, 4)):>12,.4f} | "
            f"{float(quantize(s.liq_price, 4)):>12,.4f} | "
            f"{float(quantize(s.cum_initial_margin, 4)):>10,.4f} | "
            f"{float(quantize(s.pnl_at_liq_touch, 4)):>10,.4f} | "
            f"{float(quantize(s.pnl_at_close, 4)):>12,.4f} | "
            f"{float(quantize(s.pnl_over_im, 4)):>7,.4f}"
        )
    
    print("-" * 91)
    print()
    
    # Summary
    final = results[-1]
    print("  Summary at final step:")
    print(f"    Total notional:      {float(final.total_notional):,.0f} USDT")
    print(f"    Total margin needed: {float(final.cum_initial_margin):,.2f} USDT")
    print(f"    Liquidation price:   {float(final.liq_price):,.2f}")
    print(f"    PnL if close @ {close_price:,.0f}: {float(final.pnl_at_close):,.2f} USDT")
    print(f"    Return on margin:    {float(final.pnl_over_im) * 100:.2f}%")
    print()
    print("=" * 91)
    
    return 0


def main() -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="mexc-lab",
        description="MEXC Perpetual Futures Lab - Liquidation Analysis Toolkit",
    )
    
    subparsers = parser.add_subparsers(dest="command", required=True)
    
    # Simulate command
    sim_parser = subparsers.add_parser(
        "simulate",
        help="Estimate liquidation for a hypothetical position",
    )
    sim_parser.add_argument("--symbol", default="BTC_USDT", help="Contract symbol")
    sim_parser.add_argument("--side", choices=["long", "short"], required=True)
    sim_parser.add_argument("--entry", type=float, help="Entry price (default: fair price)")
    sim_parser.add_argument("--leverage", type=float, required=True)
    sim_parser.add_argument("--margin", type=float, required=True, help="Isolated margin (USDT)")
    sim_parser.add_argument("--vol", type=float, help="Contracts (optional)")
    sim_parser.add_argument("--notional", type=float, help="USDT notional (optional)")
    sim_parser.add_argument("--fee-mode", choices=["maker", "taker"], default="taker")
    sim_parser.set_defaults(func=cmd_simulate)
    
    # Exact command
    exact_parser = subparsers.add_parser(
        "exact",
        help="Read liquidation from actual open position",
    )
    exact_parser.add_argument("--symbol", default="BTC_USDT", help="Contract symbol")
    exact_parser.set_defaults(func=cmd_exact)
    
    # Max command
    max_parser = subparsers.add_parser(
        "max",
        help="Calculate maximum order size",
    )
    max_parser.add_argument("--symbol", default="BTC_USDT", help="Contract symbol")
    max_parser.add_argument("--entry", type=float, help="Entry price (default: fair price)")
    max_parser.add_argument("--leverage", type=float, required=True)
    max_parser.add_argument("--available", type=float, required=True, help="Available margin (USDT)")
    max_parser.set_defaults(func=cmd_max)
    
    # Contract command
    contract_parser = subparsers.add_parser(
        "contract",
        help="Show contract specification",
    )
    contract_parser.add_argument("--symbol", default="BTC_USDT", help="Contract symbol")
    contract_parser.add_argument("--raw", action="store_true", help="Show raw API response")
    contract_parser.set_defaults(func=cmd_contract)
    
    # Positions command
    pos_parser = subparsers.add_parser(
        "positions",
        help="List all open positions",
    )
    pos_parser.set_defaults(func=cmd_positions)
    
    # Reconcile command
    recon_parser = subparsers.add_parser(
        "reconcile",
        help="Compare simulator to exchange value",
    )
    recon_parser.add_argument("--symbol", default="BTC_USDT", help="Contract symbol")
    recon_parser.add_argument("--threshold", type=float, default=0.1, help="Match threshold %%")
    recon_parser.set_defaults(func=cmd_reconcile)
    
    # Ping command
    ping_parser = subparsers.add_parser(
        "ping",
        help="Test API connectivity",
    )
    ping_parser.set_defaults(func=cmd_ping)
    
    # Doubling strategy command
    doubling_parser = subparsers.add_parser(
        "doubling",
        help="Simulate save-by-doubling short strategy",
        description=(
            "Simulate a martingale-like short strategy that 'saves' positions "
            "by doubling notional at each liquidation level. Uses an idealized "
            "equity=0 liquidation model."
        ),
    )
    doubling_parser.add_argument(
        "--entry", type=float, default=65000,
        help="Initial entry price P₀ (default: 65000)"
    )
    doubling_parser.add_argument(
        "--notional", type=float, default=500,
        help="Initial notional N₀ in USDT (default: 500)"
    )
    doubling_parser.add_argument(
        "--leverage", type=float, default=7,
        help="Leverage L (default: 7)"
    )
    doubling_parser.add_argument(
        "--target-liq", type=float, default=None,
        help="Target first liquidation price for calibration (calibrates m)"
    )
    doubling_parser.add_argument(
        "--close-price", type=float, default=50000,
        help="Price to calculate close PnL at (default: 50000)"
    )
    doubling_parser.add_argument(
        "--steps", type=int, default=7,
        help="Number of steps to simulate (default: 7)"
    )
    doubling_parser.set_defaults(func=cmd_doubling)
    
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
