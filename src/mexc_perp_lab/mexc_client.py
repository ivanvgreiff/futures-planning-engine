"""
MEXC Futures API client with OPEN-API signing.

Supports both public endpoints (no auth) and private endpoints (HMAC-SHA256 signing).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple
from urllib.parse import quote

import requests

from mexc_perp_lab.config import MexcConfig, default_config


class MexcApiError(RuntimeError):
    """Exception raised for MEXC API errors."""
    
    def __init__(self, message: str, status_code: Optional[int] = None, response: Optional[Dict] = None):
        super().__init__(message)
        self.status_code = status_code
        self.response = response


def _now_ms() -> int:
    """Current time in milliseconds."""
    return int(time.time() * 1000)


def _encode_query_params(params: Dict[str, Any]) -> str:
    """
    Encode query parameters for MEXC OPEN-API signing.
    
    Rules:
    - Sort by key alphabetically
    - Join with &
    - URL-encode values
    - Exclude None values
    """
    items = []
    for k in sorted(params.keys()):
        v = params[k]
        if v is None:
            continue
        s = str(v)
        items.append(f"{k}={quote(s, safe='')}")
    return "&".join(items)


@dataclass
class MexcFuturesClient:
    """
    MEXC Futures (contract) REST API client.
    
    Supports:
    - Public endpoints (no authentication)
    - Private endpoints using OPEN-API HMAC-SHA256 signing
    
    Signing formula:
        signature_target = accessKey + req_time + param_string
        Signature = HMAC_SHA256(secretKey, signature_target).hexdigest()
    
    Headers for private requests:
        ApiKey: <accessKey>
        Request-Time: <req_time>
        Signature: <signature>
        Recv-Window: <optional>
    """
    
    access_key: Optional[str] = None
    secret_key: Optional[str] = None
    base_url: str = "https://contract.mexc.com"
    recv_window_ms: int = 10000
    timeout_s: float = 10.0
    session: requests.Session = field(default_factory=requests.Session)
    
    @classmethod
    def from_config(cls, config: Optional[MexcConfig] = None) -> "MexcFuturesClient":
        """Create client from configuration object."""
        config = config or default_config
        return cls(
            access_key=config.access_key,
            secret_key=config.secret_key,
            base_url=config.base_url,
            recv_window_ms=config.recv_window_ms,
            timeout_s=config.timeout_s,
        )
    
    # ---------- Signing ----------
    
    def _sign_open_api(self, req_time_ms: int, param_str: str) -> str:
        """Generate HMAC-SHA256 signature for OPEN-API."""
        if not self.access_key or not self.secret_key:
            raise MexcApiError("Missing access_key/secret_key for private request")
        
        target = f"{self.access_key}{req_time_ms}{param_str}"
        sig = hmac.new(
            self.secret_key.encode("utf-8"),
            target.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()
        return sig
    
    def _headers_private(self, req_time_ms: int, signature: str) -> Dict[str, str]:
        """Build headers for private (authenticated) requests."""
        assert self.access_key is not None
        headers = {
            "ApiKey": self.access_key,
            "Request-Time": str(req_time_ms),
            "Signature": signature,
            "Content-Type": "application/json",
        }
        if self.recv_window_ms:
            headers["Recv-Window"] = str(self.recv_window_ms)
        return headers
    
    # ---------- Request handling ----------
    
    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        private: bool = False,
    ) -> Dict[str, Any]:
        """
        Execute HTTP request to MEXC API.
        
        Args:
            method: HTTP method (GET, POST, DELETE, etc.)
            path: API path (e.g., /api/v1/contract/detail)
            params: Query parameters
            json_body: JSON body for POST requests
            private: Whether to sign the request
        
        Returns:
            Parsed JSON response data
        
        Raises:
            MexcApiError: On API error or non-success response
        """
        url = self.base_url.rstrip("/") + "/" + path.lstrip("/")
        params = params or {}
        
        headers: Dict[str, str] = {}
        
        if private:
            req_time = _now_ms()
            
            if method.upper() in ("GET", "DELETE"):
                param_str = _encode_query_params(params)
            else:
                # POST signing uses compact JSON
                param_str = json.dumps(json_body or {}, separators=(",", ":"), ensure_ascii=False)
            
            signature = self._sign_open_api(req_time, param_str)
            headers = self._headers_private(req_time, signature)
        
        try:
            resp = self.session.request(
                method=method.upper(),
                url=url,
                params=params if params else None,
                json=json_body if json_body is not None else None,
                headers=headers if headers else None,
                timeout=self.timeout_s,
            )
        except requests.RequestException as e:
            raise MexcApiError(f"Request failed: {e}") from e
        
        try:
            data = resp.json()
        except json.JSONDecodeError as e:
            raise MexcApiError(
                f"Invalid JSON response (HTTP {resp.status_code}): {resp.text[:300]}",
                status_code=resp.status_code
            ) from e
        
        # Check for API success
        if not data.get("success", False):
            raise MexcApiError(
                f"API error: {data.get('message', 'Unknown error')} (code={data.get('code')})",
                status_code=resp.status_code,
                response=data
            )
        
        return data
    
    # ---------- Public endpoints ----------
    
    def ping(self) -> int:
        """
        Test connectivity and get server time.
        
        Returns:
            Server timestamp in milliseconds
        """
        out = self._request("GET", "/api/v1/contract/ping", private=False)
        return int(out["data"])
    
    def contract_detail(self, symbol: str) -> Dict[str, Any]:
        """
        Get contract specification including risk tiers and fees.
        
        Args:
            symbol: Contract symbol (e.g., BTC_USDT)
        
        Returns:
            Contract detail dictionary containing:
            - contractSize, priceUnit, volUnit
            - takerFeeRate, makerFeeRate, liquidationFeeRate
            - riskLimitCustom (tiered margin requirements)
        """
        return self._request(
            "GET",
            "/api/v1/contract/detail",
            params={"symbol": symbol},
            private=False
        )["data"]
    
    def fair_price(self, symbol: str) -> Tuple[float, int]:
        """
        Get current fair/mark price.
        
        Args:
            symbol: Contract symbol (e.g., BTC_USDT)
        
        Returns:
            Tuple of (fair_price, timestamp_ms)
        """
        out = self._request(
            "GET",
            f"/api/v1/contract/fair_price/{symbol}",
            private=False
        )["data"]
        return float(out["fairPrice"]), int(out["timestamp"])
    
    def funding_rate(self, symbol: str) -> Dict[str, Any]:
        """
        Get current funding rate information.
        
        Args:
            symbol: Contract symbol (e.g., BTC_USDT)
        
        Returns:
            Dictionary with fundingRate, nextSettleTime, etc.
        """
        return self._request(
            "GET",
            f"/api/v1/contract/funding_rate/{symbol}",
            private=False
        )["data"]
    
    def ticker(self, symbol: str) -> Dict[str, Any]:
        """
        Get ticker information (last price, 24h stats).
        
        Args:
            symbol: Contract symbol (e.g., BTC_USDT)
        
        Returns:
            Ticker dictionary
        """
        return self._request(
            "GET",
            f"/api/v1/contract/ticker",
            params={"symbol": symbol},
            private=False
        )["data"]
    
    def depth(self, symbol: str, limit: int = 20) -> Dict[str, Any]:
        """
        Get order book depth.
        
        Args:
            symbol: Contract symbol
            limit: Number of levels (default 20)
        
        Returns:
            Dictionary with bids and asks
        """
        return self._request(
            "GET",
            f"/api/v1/contract/depth/{symbol}",
            params={"limit": limit},
            private=False
        )["data"]
    
    # ---------- Private endpoints ----------
    
    def open_positions(self, symbol: Optional[str] = None) -> Any:
        """
        Get open positions (requires authentication).
        
        Args:
            symbol: Optional symbol filter (e.g., BTC_USDT)
        
        Returns:
            List of position dictionaries
        """
        params: Dict[str, Any] = {}
        if symbol:
            params["symbol"] = symbol
        
        return self._request(
            "GET",
            "/api/v1/private/position/open_positions",
            params=params,
            private=True
        )["data"]
    
    def account_assets(self) -> Any:
        """
        Get account assets/balance (requires authentication).
        
        Returns:
            Account assets dictionary
        """
        return self._request(
            "GET",
            "/api/v1/private/account/assets",
            private=True
        )["data"]
    
    def risk_limit(self, symbol: str) -> Any:
        """
        Get current risk limit setting for a symbol.
        
        Args:
            symbol: Contract symbol
        
        Returns:
            Risk limit information
        """
        return self._request(
            "GET",
            "/api/v1/private/position/risk_limit",
            params={"symbol": symbol},
            private=True
        )["data"]
