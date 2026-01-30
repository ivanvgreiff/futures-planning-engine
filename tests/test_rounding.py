"""
Tests for rounding utilities.
"""

import pytest

from mexc_perp_lab.utils.rounding import (
    round_down,
    round_to_tick,
    round_to_precision,
    decimal_round_down,
    get_decimal_places,
    format_with_precision,
)


class TestRoundDown:
    """Tests for round_down function."""
    
    def test_integer_step(self):
        """Round down to integer."""
        assert round_down(10.7, 1) == 10.0
        assert round_down(10.2, 1) == 10.0
        assert round_down(10.0, 1) == 10.0
    
    def test_fractional_step(self):
        """Round down to fractional step."""
        assert round_down(0.0057, 0.001) == 0.005
        assert round_down(1.99, 0.5) == 1.5
    
    def test_large_step(self):
        """Round down to large step."""
        assert round_down(99, 10) == 90
        assert round_down(100, 10) == 100
    
    def test_zero_step(self):
        """Zero or negative step returns original."""
        assert round_down(10.5, 0) == 10.5
        assert round_down(10.5, -1) == 10.5


class TestRoundToTick:
    """Tests for round_to_tick function."""
    
    def test_price_tick(self):
        """Round price to tick."""
        assert round_to_tick(50001.23, 0.1) == pytest.approx(50001.2)
        assert round_to_tick(50001.25, 0.1) == pytest.approx(50001.3)  # Rounds nearest
    
    def test_integer_tick(self):
        """Round to integer tick."""
        assert round_to_tick(50001.4, 1) == 50001.0
        assert round_to_tick(50001.6, 1) == 50002.0


class TestRoundToPrecision:
    """Tests for round_to_precision function."""
    
    def test_decimal_places(self):
        """Round to specific decimal places."""
        assert round_to_precision(1.2345, 2) == 1.23
        assert round_to_precision(1.2355, 2) == 1.24
        assert round_to_precision(1.2345, 0) == 1.0


class TestGetDecimalPlaces:
    """Tests for get_decimal_places function."""
    
    def test_various_steps(self):
        """Determine decimal places from step."""
        assert get_decimal_places(1.0) == 0
        assert get_decimal_places(0.1) == 1
        assert get_decimal_places(0.01) == 2
        assert get_decimal_places(0.0001) == 4


class TestFormatWithPrecision:
    """Tests for format_with_precision function."""
    
    def test_formatting(self):
        """Format with appropriate precision."""
        assert format_with_precision(1.234, 0.01) == "1.23"
        assert format_with_precision(1.2, 0.1) == "1.2"
        assert format_with_precision(1.0, 1) == "1"
