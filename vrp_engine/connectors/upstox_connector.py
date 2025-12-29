"""
Upstox API connector implementation.

Uses Upstox Python SDK exclusively for all data fetching.
"""
import os
from typing import List, Dict, Optional
from datetime import datetime, timedelta

from .base import BaseConnector


class UpstoxConnector(BaseConnector):
    """Upstox API connector (data via NSE public endpoints)."""

    def __init__(self, api_key: str = None, access_token: str = None):
        """
        Initialize Upstox connector.

        Args:
            api_key: Upstox API key. If None, taken from UPSTOX_API_KEY env var.
            access_token: Upstox access token. If None, taken from UPSTOX_ACCESS_TOKEN env var.
        """
        self.api_key = api_key or os.getenv("UPSTOX_API_KEY")
        self.access_token = access_token or os.getenv("UPSTOX_ACCESS_TOKEN")
        self.client = None  # upstox_client.ApiClient instance (when configured)

    def connect(self) -> bool:
        """Initialize Upstox SDK client. Returns True if credentials are present."""
        try:
            import upstox_client

            if not self.api_key or not self.access_token:
                print("⚠️  UPSTOX_API_KEY or UPSTOX_ACCESS_TOKEN not set.")
                return False

            configuration = upstox_client.Configuration()
            configuration.api_key["apiKey"] = self.api_key
            configuration.access_token = self.access_token

            self.client = upstox_client.ApiClient(configuration)
            # We could add a light test call here if needed.
            print("✅ Upstox SDK client initialized")
            return True
        except ImportError:
            print("⚠️  upstox-python-sdk not installed; install with `pip install upstox-python-sdk`.")
            return False
        except Exception as e:
            print(f"⚠️  Failed to initialize Upstox client: {e}")
            return False

    def get_underlying_price(self, symbol: str) -> float:
        """
        Get current price using Upstox Market Data API.

        Symbol is expected as 'NSE:RELIANCE' or 'RELIANCE'.
        """
        if not self.client:
            if not self.connect():
                raise ConnectionError("Upstox client not initialized")

        try:
            from upstox_client.api.market_quote_api import MarketQuoteApi

            base_symbol = symbol.split(":")[-1]
            # Map to Upstox instrument key format
            # For equities: NSE_EQ|SYMBOL
            # For indices: NSE_INDEX|Index Name
            instrument_key = f"NSE_EQ|{base_symbol}"

            quote_api = MarketQuoteApi(self.client)
            resp = quote_api.get_market_quote(instrument_key=instrument_key)

            # Parse response
            data = resp.to_dict() if hasattr(resp, "to_dict") else resp
            quote_data = data.get("data") if isinstance(data, dict) else data

            if isinstance(quote_data, dict):
                # Get LTP (Last Traded Price)
                ltp = quote_data.get("ltp")
                if ltp and ltp > 0:
                    return float(ltp)

                # Fallback to close price
                close = quote_data.get("close")
                if close and close > 0:
                    return float(close)

            # If equity fails, try as index
            try:
                instrument_key = f"NSE_INDEX|{base_symbol}"
                resp = quote_api.get_market_quote(instrument_key=instrument_key)
                data = resp.to_dict() if hasattr(resp, "to_dict") else resp
                quote_data = data.get("data") if isinstance(data, dict) else data

                if isinstance(quote_data, dict):
                    ltp = quote_data.get("ltp")
                    if ltp and ltp > 0:
                        return float(ltp)
            except:
                pass

            raise ValueError(f"Could not fetch underlying price for {symbol}")
        except Exception as e:
            print(f"Error fetching underlying price from Upstox for {symbol}: {e}")
            raise ValueError(f"Could not fetch underlying price for {symbol}: {e}")

    def get_option_chain(
        self,
        symbol: str,
        expiry_date: Optional[datetime] = None,
    ) -> List[Dict]:
        """
        Get option chain using Upstox Python SDK.

        Symbol is expected as 'NSE:RELIANCE' or 'RELIANCE'.
        We map it to a simple Upstox equity instrument key: 'NSE_EQ|SYMBOL'.
        For indices, you'll need to pass the full instrument key yourself
        (e.g., 'NSE_INDEX|Nifty 50') and skip the 'NSE:' prefix.
        """
        try:
            if self.client is None:
                if not self.connect():
                    return []

            from upstox_client.api.options_api import OptionsApi

            base_symbol = symbol.split(":")[-1]
            # Simple mapping for NSE equities; adjust if you need indices/F&O variants.
            instrument_key = f"NSE_EQ|{base_symbol}"

            options_api = OptionsApi(self.client)
            expiry_str = expiry_date.strftime("%Y-%m-%d") if expiry_date else None

            resp = options_api.get_put_call_option_chain(
                instrument_key=instrument_key,
                expiry_date=expiry_str,
            )

            # SDK returns a model; use .data which is a list of entries
            entries = getattr(resp, "data", None) or []
            if not entries:
                return []

            strike_map: Dict[tuple, Dict] = {}

            for entry in entries:
                # Handle both model objects and plain dicts
                get = entry.get if isinstance(entry, dict) else lambda k, d=None: getattr(entry, k, d)

                strike = get("strike_price")
                if strike is None:
                    continue

                expiry_str_entry = get("expiry")
                expiry = None
                if expiry_str_entry:
                    for fmt in ["%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y"]:
                        try:
                            expiry = datetime.strptime(expiry_str_entry, fmt)
                            break
                        except Exception:
                            continue

                if expiry_date and expiry and expiry.date() != expiry_date.date():
                    continue

                call_options = get("call_options", {}) or {}
                put_options = get("put_options", {}) or {}

                key_tuple = (strike, expiry_str_entry or "")
                if key_tuple not in strike_map:
                    strike_map[key_tuple] = {
                        "strike": float(strike),
                        "expiry": expiry.isoformat() if expiry else expiry_str_entry,
                        "call_price": None,
                        "put_price": None,
                        "call_bid": None,
                        "call_ask": None,
                        "put_bid": None,
                        "put_ask": None,
                        "call_volume": 0,
                        "put_volume": 0,
                        "call_oi": 0,
                        "put_oi": 0,
                    }

                # Calls
                if call_options:
                    get_co = call_options.get if isinstance(call_options, dict) else lambda k, d=None: getattr(call_options, k, d)
                    md = get_co("market_data", {}) or {}
                    get_md = md.get if isinstance(md, dict) else lambda k, d=None: getattr(md, k, d)

                    ltp = get_md("ltp")
                    bid = get_md("bid_price")
                    ask = get_md("ask_price")
                    if ltp and ltp > 0:
                        strike_map[key_tuple]["call_price"] = ltp
                    elif bid and ask:
                        strike_map[key_tuple]["call_price"] = (bid + ask) / 2.0
                    else:
                        strike_map[key_tuple]["call_price"] = ltp

                    strike_map[key_tuple]["call_bid"] = bid
                    strike_map[key_tuple]["call_ask"] = ask
                    md_vol = get_md("volume")
                    og = get_co("option_greeks", {}) or {}
                    get_og = og.get if isinstance(og, dict) else lambda k, d=None: getattr(og, k, d)
                    oi = get_og("oi")
                    strike_map[key_tuple]["call_volume"] = md_vol or 0
                    strike_map[key_tuple]["call_oi"] = oi or 0

                # Puts
                if put_options:
                    get_po = put_options.get if isinstance(put_options, dict) else lambda k, d=None: getattr(put_options, k, d)
                    md = get_po("market_data", {}) or {}
                    get_md = md.get if isinstance(md, dict) else lambda k, d=None: getattr(md, k, d)

                    ltp = get_md("ltp")
                    bid = get_md("bid_price")
                    ask = get_md("ask_price")
                    if ltp and ltp > 0:
                        strike_map[key_tuple]["put_price"] = ltp
                    elif bid and ask:
                        strike_map[key_tuple]["put_price"] = (bid + ask) / 2.0
                    else:
                        strike_map[key_tuple]["put_price"] = ltp

                    strike_map[key_tuple]["put_bid"] = bid
                    strike_map[key_tuple]["put_ask"] = ask
                    md_vol = get_md("volume")
                    og = get_po("option_greeks", {}) or {}
                    get_og = og.get if isinstance(og, dict) else lambda k, d=None: getattr(og, k, d)
                    oi = get_og("oi")
                    strike_map[key_tuple]["put_volume"] = md_vol or 0
                    strike_map[key_tuple]["put_oi"] = oi or 0

            result = list(strike_map.values())
            return sorted(result, key=lambda x: (x["expiry"] or "", x["strike"]))
        except Exception as e:
            print(f"Error fetching option chain from Upstox for {symbol}: {e}")
            return []

    def get_historical_data(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
        interval: str = "1day",
    ) -> List[Dict]:
        """Get historical EOD data using Upstox Historical Data API."""
        if not self.client:
            if not self.connect():
                raise ConnectionError("Upstox client not initialized")

        try:
            from upstox_client.api.historical_data_api import HistoricalDataApi

            base_symbol = symbol.split(":")[-1]
            instrument_key = f"NSE_EQ|{base_symbol}"

            # Map interval to Upstox format
            interval_map = {
                "1day": "day",
                "1hour": "hour",
                "5min": "minute",
            }
            upstox_interval = interval_map.get(interval, "day")

            historical_api = HistoricalDataApi(self.client)
            resp = historical_api.get_historical_candle_data(
                instrument_key=instrument_key,
                interval=upstox_interval,
                to_date=end_date.strftime("%Y-%m-%d"),
                from_date=start_date.strftime("%Y-%m-%d"),
            )

            # Parse response
            data = resp.to_dict() if hasattr(resp, "to_dict") else resp
            candles = data.get("data", {}).get("candles", []) if isinstance(data, dict) else []

            rows = []
            for candle in candles:
                # Upstox returns: [timestamp, open, high, low, close, volume, oi]
                if len(candle) >= 6:
                    try:
                        # Parse timestamp (could be epoch or string)
                        ts = candle[0]
                        if isinstance(ts, (int, float)):
                            dt = datetime.fromtimestamp(ts / 1000 if ts > 1e10 else ts)
                        else:
                            dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))

                        if not (start_date <= dt <= end_date):
                            continue

                        rows.append(
                            {
                                "date": dt,
                                "open": float(candle[1]),
                                "high": float(candle[2]),
                                "low": float(candle[3]),
                                "close": float(candle[4]),
                                "volume": int(candle[5]) if len(candle) > 5 else 0,
                            }
                        )
                    except Exception as e:
                        print(f"Error parsing candle data: {e}")
                        continue

            return rows
        except Exception as e:
            print(f"Error fetching historical data from Upstox for {symbol}: {e}")
            return []

    def get_instruments(self) -> List[Dict]:
        """
        Get list of instruments using Upstox Instrument Master API.

        Returns a minimal set of fields used by the scanner: symbol, name, exchange, instrument_type.
        
        Note: Upstox requires downloading instrument master file. This method attempts to fetch
        instruments via API, but may need the instrument master file to be downloaded separately.
        """
        if not self.client:
            if not self.connect():
                raise ConnectionError("Upstox client not initialized")

        instruments: List[Dict] = []

        try:
            from upstox_client.api.market_data_api import MarketDataApi

            market_data_api = MarketDataApi(self.client)

            # Upstox provides instrument master via a separate endpoint
            # Try to get instrument master data
            # Note: The exact endpoint may vary - check Upstox SDK documentation
            try:
                # Attempt to get instrument master (this endpoint may need adjustment)
                # Upstox typically provides instrument master as a downloadable file
                # For now, we'll return an empty list and log a message
                print("⚠️  Instrument master not available via direct API call.")
                print("   Upstox requires downloading instrument master file separately.")
                print("   Please provide instruments manually or download instrument master file.")
                print("   See: https://upstox.com/developer/api-documentation/market-data-api")
            except Exception as api_error:
                print(f"Error fetching instruments from Upstox API: {api_error}")

        except Exception as e:
            print(f"Error initializing Upstox market data API: {e}")
            print("⚠️  Returning empty list - instruments may need to be provided manually")

        return instruments


