"""
Tests for liquidation price calculations.

Tests both closed-form and bisection methods against known values.
"""

import pytest

from mexc_perp_lab.models import ContractSpec, OrderTicket, RiskTier
from mexc_perp_lab.simulator.liquidation import (
    liquidation_price_estimate,
    liquidation_price_bisect,
    liquidation_distance_pct,
    margin_for_liq_price,
    SimulatorError,
)


@pytest.fixture
def sample_spec() -> ContractSpec:
    """Sample BTC_USDT contract specification."""
    return ContractSpec(
        symbol="BTC_USDT",
        contract_size=0.0001,
        price_unit=0.1,
        vol_unit=1,
        amount_scale=4,
        taker_fee_rate=0.0004,
        maker_fee_rate=0.0002,
        liquidation_fee_rate=0.001,
        risk_tiers=[
            RiskTier(level=1, max_vol_contracts=50000, mmr=0.005, imr=0.01, max_leverage=100),
            RiskTier(level=2, max_vol_contracts=100000, mmr=0.01, imr=0.02, max_leverage=50),
        ],
    )


@pytest.fixture
def sample_tier() -> RiskTier:
    """Sample risk tier for testing."""
    return RiskTier(
        level=1,
        max_vol_contracts=50000,
        mmr=0.005,
        imr=0.01,
        max_leverage=100,
    )


class TestLiquidationPriceEstimate:
    """Tests for closed-form liquidation estimation."""
    
    def test_long_basic(self, sample_spec: ContractSpec, sample_tier: RiskTier):
        """Test basic long position liquidation."""
        ticket = OrderTicket(
            side="long",
            entry_price=50000,
            leverage=10,
            margin_usdt=1000,
            vol_contracts=2000,
            qty_base=0.2,  # 2000 * 0.0001
            notional_usdt=10000,  # 0.2 * 50000
            tier=sample_tier,
            open_fee_rate=0.0004,
            close_fee_rate=0.0004,
        )
        
        liq = liquidation_price_estimate(sample_spec, ticket)
        
        # Liquidation should be below entry for long
        assert liq < ticket.entry_price
        assert liq > 0
    
    def test_short_basic(self, sample_spec: ContractSpec, sample_tier: RiskTier):
        """Test basic short position liquidation."""
        ticket = OrderTicket(
            side="short",
            entry_price=50000,
            leverage=10,
            margin_usdt=1000,
            vol_contracts=2000,
            qty_base=0.2,
            notional_usdt=10000,
            tier=sample_tier,
            open_fee_rate=0.0004,
            close_fee_rate=0.0004,
        )
        
        liq = liquidation_price_estimate(sample_spec, ticket)
        
        # Liquidation should be above entry for short
        assert liq > ticket.entry_price
    
    def test_higher_leverage_closer_liquidation(self, sample_spec: ContractSpec, sample_tier: RiskTier):
        """Higher leverage should result in liquidation closer to entry."""
        # 10x leverage
        ticket_10x = OrderTicket(
            side="long",
            entry_price=50000,
            leverage=10,
            margin_usdt=1000,
            vol_contracts=2000,
            qty_base=0.2,
            notional_usdt=10000,
            tier=sample_tier,
            open_fee_rate=0.0004,
            close_fee_rate=0.0004,
        )
        
        # 50x leverage (same notional, less margin)
        ticket_50x = OrderTicket(
            side="long",
            entry_price=50000,
            leverage=50,
            margin_usdt=200,
            vol_contracts=2000,
            qty_base=0.2,
            notional_usdt=10000,
            tier=sample_tier,
            open_fee_rate=0.0004,
            close_fee_rate=0.0004,
        )
        
        liq_10x = liquidation_price_estimate(sample_spec, ticket_10x)
        liq_50x = liquidation_price_estimate(sample_spec, ticket_50x)
        
        # 50x liquidation should be closer to entry (higher price for long)
        assert liq_50x > liq_10x
        
        # But both should be below entry for long
        assert liq_50x < 50000
        assert liq_10x < 50000


class TestLiquidationPriceBisect:
    """Tests for bisection liquidation solver."""
    
    def test_bisect_matches_closed_form(self, sample_spec: ContractSpec, sample_tier: RiskTier):
        """Bisection should match closed-form for constant MMR."""
        ticket = OrderTicket(
            side="long",
            entry_price=50000,
            leverage=10,
            margin_usdt=1000,
            vol_contracts=2000,
            qty_base=0.2,
            notional_usdt=10000,
            tier=sample_tier,
            open_fee_rate=0.0004,
            close_fee_rate=0.0004,
        )
        
        liq_closed = liquidation_price_estimate(sample_spec, ticket)
        liq_bisect = liquidation_price_bisect(sample_spec, ticket)
        
        # Should be very close
        assert abs(liq_closed - liq_bisect) < 0.01


class TestLiquidationDistancePct:
    """Tests for liquidation distance calculation."""
    
    def test_long_negative_distance(self):
        """Long position has negative distance (price drops to liquidation)."""
        dist = liquidation_distance_pct(50000, 45000)
        assert dist == pytest.approx(-10.0)
    
    def test_short_positive_distance(self):
        """Short position has positive distance (price rises to liquidation)."""
        dist = liquidation_distance_pct(50000, 55000)
        assert dist == pytest.approx(10.0)
    
    def test_nan_for_invalid(self):
        """Returns NaN for invalid inputs."""
        import math
        assert math.isnan(liquidation_distance_pct(50000, float("nan")))
        assert math.isnan(liquidation_distance_pct(0, 50000))


class TestMarginForLiqPrice:
    """Tests for inverse liquidation calculation."""
    
    def test_round_trip_long(self, sample_spec: ContractSpec, sample_tier: RiskTier):
        """Margin -> Liq -> Margin should round-trip."""
        # Create a ticket
        ticket = OrderTicket(
            side="long",
            entry_price=50000,
            leverage=10,
            margin_usdt=1000,
            vol_contracts=2000,
            qty_base=0.2,
            notional_usdt=10000,
            tier=sample_tier,
            open_fee_rate=0.0004,
            close_fee_rate=0.0004,
        )
        
        # Get liquidation
        liq = liquidation_price_estimate(sample_spec, ticket)
        
        # Reverse calculate margin
        margin_calc = margin_for_liq_price(
            sample_spec,
            side="long",
            entry_price=50000,
            target_liq_price=liq,
            vol_contracts=2000,
            open_fee_rate=0.0004,
            close_fee_rate=0.0004,
        )
        
        # Should match original margin
        assert margin_calc == pytest.approx(1000, rel=0.01)
