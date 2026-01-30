"""
Pytest configuration and shared fixtures.
"""

import json
from pathlib import Path

import pytest

from mexc_perp_lab.models import ContractSpec, RiskTier
from mexc_perp_lab.simulator.ticket import parse_contract_detail


@pytest.fixture
def fixtures_dir() -> Path:
    """Path to test fixtures directory."""
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def btc_usdt_detail(fixtures_dir: Path) -> dict:
    """Load BTC_USDT contract detail fixture."""
    with open(fixtures_dir / "contract_detail_btc_usdt.json") as f:
        return json.load(f)


@pytest.fixture
def btc_usdt_spec(btc_usdt_detail: dict) -> ContractSpec:
    """Parsed BTC_USDT contract specification."""
    return parse_contract_detail(btc_usdt_detail)
