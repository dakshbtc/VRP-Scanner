"""
Upstox Instruments API fetcher.

Fetches instrument data from Upstox public instruments endpoints.
These endpoints provide gzipped JSON data that is refreshed daily around 6 AM.
"""
import requests
import gzip
import json
from typing import List, Dict, Optional
from datetime import datetime
import pytz
import logging

# IST timezone (Indian Standard Time: UTC+5:30)
IST = pytz.timezone('Asia/Kolkata')

logger = logging.getLogger(__name__)

# Upstox Instruments API base URL
INSTRUMENTS_BASE_URL = "https://assets.upstox.com/market-quote/instruments/exchange"

# NSE endpoint (gzipped JSON)
NSE_ENDPOINT = f"{INSTRUMENTS_BASE_URL}/NSE.json.gz"


def fetch_nse_instruments(timeout: int = 120) -> Optional[List[Dict]]:
    """
    Fetch NSE instruments from Upstox Instruments API (gzipped JSON).
    
    Args:
        timeout: Request timeout in seconds (default 120 for large file)
        
    Returns:
        List of NSE instrument dictionaries, or None if fetch failed
    """
    try:
        print(f"📥 Fetching NSE instruments from Upstox API")
        print(f"   URL: {NSE_ENDPOINT}")
        print(f"   Format: gzipped JSON")
        
        response = requests.get(NSE_ENDPOINT, timeout=timeout, stream=True)
        response.raise_for_status()
        
        # Decompress gzipped content
        print(f"   Decompressing gzipped data...")
        decompressed_data = gzip.decompress(response.content)
        
        # Parse JSON (the file contains newline-delimited JSON objects)
        print(f"   Parsing JSON data...")
        instruments = []
        
        # The file is newline-delimited JSON (one JSON object per line)
        for line in decompressed_data.split(b'\n'):
            line = line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
                
                # Handle different JSON structures
                # Some lines might be arrays, some might be objects
                if isinstance(parsed, list):
                    # If it's a list, process each item
                    for item in parsed:
                        if isinstance(item, dict) and item.get("exchange") == "NSE":
                            instruments.append(item)
                elif isinstance(parsed, dict):
                    # If it's a dict, check if it's an NSE instrument
                    if parsed.get("exchange") == "NSE":
                        instruments.append(parsed)
                # Skip other types (strings, numbers, etc.)
                
            except json.JSONDecodeError as e:
                logger.warning(f"Skipping invalid JSON line: {e}")
                continue
            except Exception as e:
                logger.warning(f"Error processing line: {e}")
                continue
        
        print(f"✅ Successfully fetched {len(instruments)} NSE instruments")
        return instruments
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Error fetching NSE instruments: {e}")
        print(f"❌ Failed to fetch instruments: {e}")
        return None
    except gzip.BadGzipFile as e:
        logger.error(f"Error decompressing gzip file: {e}")
        print(f"❌ Failed to decompress gzipped data: {e}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error fetching instruments: {e}")
        print(f"❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return None




def normalize_instrument_data(instrument: Dict) -> Dict:
    """
    Normalize instrument data from API to match database schema.
    
    Handles different instrument types:
    - EQ: Equity instruments (has isin, security_type)
    - FUT: Futures (has expiry, underlying_symbol, underlying_key, strike_price, weekly)
    - CE/PE: Options (has expiry, underlying_symbol, underlying_key, strike_price, weekly)
    - INDEX: Index instruments (minimal fields)
    
    Args:
        instrument: Raw instrument data from API
        
    Returns:
        Normalized instrument data
    """
    # Convert expiry timestamp to datetime if present
    expiry_dt = None
    if instrument.get("expiry"):
        try:
            # Expiry is in milliseconds timestamp
            expiry_timestamp = instrument.get("expiry") / 1000
            expiry_dt = datetime.fromtimestamp(expiry_timestamp, tz=IST)
        except (ValueError, TypeError, OSError):
            pass
    
    # Extract and normalize fields
    normalized = {
        "instrument_key": instrument.get("instrument_key", ""),
        "segment": instrument.get("segment", ""),
        "name": instrument.get("name", ""),
        "exchange": instrument.get("exchange", ""),
        "isin": instrument.get("isin"),
        "instrument_type": instrument.get("instrument_type", ""),
        "lot_size": instrument.get("lot_size"),
        "freeze_quantity": instrument.get("freeze_quantity"),
        "exchange_token": str(instrument.get("exchange_token", "")) if instrument.get("exchange_token") else None,
        "tick_size": instrument.get("tick_size"),
        "trading_symbol": instrument.get("trading_symbol", ""),
        "short_name": instrument.get("short_name"),
        "security_type": instrument.get("security_type"),
        # Derivative-specific fields
        "expiry": expiry_dt,
        "underlying_symbol": instrument.get("underlying_symbol"),
        "underlying_key": instrument.get("underlying_key"),
        "strike_price": instrument.get("strike_price"),
        "weekly": str(instrument.get("weekly")).lower() if instrument.get("weekly") is not None else None,  # Convert boolean to string
        "minimum_lot": instrument.get("minimum_lot"),
        "underlying_type": instrument.get("underlying_type"),
    }
    
    return normalized

