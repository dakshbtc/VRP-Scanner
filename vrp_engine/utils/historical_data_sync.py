"""
Utility functions for syncing historical daily candle data from Upstox API V3.
"""
import csv
import glob
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import pytz
import redis
import config

# IST timezone
IST = pytz.timezone('Asia/Kolkata')

# Redis cache key prefix
REDIS_CACHE_PREFIX = "symbol_to_instrument_key:"


def get_latest_csv_file(data_dir: str = "/app/data") -> Optional[str]:
    """
    Find the latest CSV file matching LA-MOST-ACTIVE-UNDERLYING-*.csv pattern.
    
    Args:
        data_dir: Directory to search for CSV files
        
    Returns:
        Path to latest CSV file, or None if not found
    """
    pattern = os.path.join(data_dir, "LA-MOST-ACTIVE-UNDERLYING-*.csv")
    files = glob.glob(pattern)
    
    if not files:
        print(f"⚠️  No CSV files found matching pattern: {pattern}")
        return None
    
    # Sort by modification time, get latest
    latest_file = max(files, key=os.path.getmtime)
    print(f"✅ Found latest CSV file: {latest_file}")
    return latest_file


def read_symbols_from_csv(csv_path: str) -> List[str]:
    """
    Read symbols from CSV file.
    Handles both regular CSV and gzipped CSV files.
    
    Expects CSV with a "Symbol" column (case-insensitive).
    
    Args:
        csv_path: Path to CSV file (can be gzipped)
        
    Returns:
        List of symbol names (without exchange prefix)
    """
    symbols = []
    try:
        import gzip
        
        # Check if file is gzipped by reading first bytes
        is_gzipped = False
        with open(csv_path, 'rb') as f:
            header = f.read(2)
            if header == b'\x1f\x8b':  # Gzip magic number
                is_gzipped = True
        
        # Open file (gzipped or regular)
        if is_gzipped:
            file_handle = gzip.open(csv_path, 'rt', encoding='utf-8')
        else:
            file_handle = open(csv_path, 'r', encoding='utf-8')
        
        with file_handle as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Read from "Symbol" column (case-insensitive)
                symbol = row.get('Symbol') or row.get('SYMBOL') or row.get('symbol')
                if symbol and symbol.strip():
                    # Remove exchange prefix if present (e.g., "NSE:RELIANCE" -> "RELIANCE")
                    symbol = symbol.strip().replace('NSE:', '').replace('BSE:', '').strip()
                    if symbol:
                        symbols.append(symbol)
        
        print(f"✅ Read {len(symbols)} symbols from CSV: {csv_path} ({'gzipped' if is_gzipped else 'regular'})")
        return symbols
    except Exception as e:
        print(f"❌ Error reading CSV file {csv_path}: {e}")
        import traceback
        traceback.print_exc()
        return []


def get_redis_client() -> Optional[redis.Redis]:
    """Get Redis client for caching."""
    try:
        client = redis.Redis(
            host=config.REDIS_HOST,
            port=config.REDIS_PORT,
            db=config.REDIS_DB,
            password=config.REDIS_PASSWORD,
            decode_responses=True,
            socket_connect_timeout=5
        )
        # Test connection
        client.ping()
        return client
    except Exception as e:
        print(f"⚠️  Could not connect to Redis: {e}")
        return None


def build_symbol_to_instrument_key_cache(symbols: List[str]) -> Dict[str, Dict[str, str]]:
    """
    Build a mapping of symbol names to instrument_keys and instrument names by querying the database.
    
    Args:
        symbols: List of symbol names (e.g., ["RELIANCE", "TCS"])
        
    Returns:
        Dictionary mapping symbol -> {"instrument_key": "...", "instrument_name": "..."}
    """
    from database_utils import get_db, Instrument
    
    symbol_to_info = {}
    not_found = []
    
    print(f"   Building symbol -> instrument_key cache for {len(symbols)} symbols...")
    
    # Query all symbols in one session to avoid detached instance errors
    with get_db() as db:
        for symbol in symbols:
            # Search for instrument by trading_symbol
            instrument = db.query(Instrument).filter(
                Instrument.exchange == "NSE",
                Instrument.instrument_type == "EQ",  # Only equity instruments
                Instrument.trading_symbol.ilike(f"%{symbol}%")
            ).first()
            
            if instrument:
                # Extract instrument_key and name while session is still active
                instrument_key = instrument.instrument_key
                instrument_name = instrument.trading_symbol  # Use trading_symbol as instrument_name
                symbol_to_info[symbol] = {
                    "instrument_key": instrument_key,
                    "instrument_name": instrument_name
                }
                print(f"   ✅ {symbol} -> {instrument_key} ({instrument_name})")
            else:
                not_found.append(symbol)
                print(f"   ⚠️  Could not find instrument_key for symbol: {symbol}")
    
    if not_found:
        print(f"   ⚠️  {len(not_found)} symbols not found in database: {not_found}")
    
    print(f"   ✅ Built cache for {len(symbol_to_info)} symbols")
    return symbol_to_info


def save_to_redis_cache(symbol_to_key: Dict[str, str], ttl: int = 86400 * 7) -> bool:
    """
    Save symbol -> instrument_key mapping to Redis cache.
    
    Args:
        symbol_to_key: Dictionary mapping symbol -> instrument_key
        ttl: Time to live in seconds (default: 7 days)
        
    Returns:
        True if successful, False otherwise
    """
    redis_client = get_redis_client()
    if not redis_client:
        return False
    
    try:
        pipe = redis_client.pipeline()
        for symbol, instrument_key in symbol_to_key.items():
            cache_key = f"{REDIS_CACHE_PREFIX}{symbol}"
            pipe.set(cache_key, instrument_key, ex=ttl)
        
        pipe.execute()
        print(f"   ✅ Saved {len(symbol_to_key)} mappings to Redis cache (TTL: {ttl}s)")
        return True
    except Exception as e:
        print(f"   ❌ Error saving to Redis cache: {e}")
        return False


def get_from_redis_cache(symbol: str) -> Optional[str]:
    """
    Get instrument_key for a symbol from Redis cache.
    
    Args:
        symbol: Symbol name
        
    Returns:
        Instrument key if found, None otherwise
    """
    redis_client = get_redis_client()
    if not redis_client:
        return None
    
    try:
        cache_key = f"{REDIS_CACHE_PREFIX}{symbol}"
        instrument_key = redis_client.get(cache_key)
        return instrument_key
    except Exception as e:
        print(f"   ⚠️  Error reading from Redis cache: {e}")
        return None


def get_all_from_redis_cache() -> Dict[str, str]:
    """
    Get all symbol -> instrument_key mappings from Redis cache.
    
    Returns:
        Dictionary mapping symbol -> instrument_key
    """
    redis_client = get_redis_client()
    if not redis_client:
        return {}
    
    try:
        # Get all keys matching the prefix
        pattern = f"{REDIS_CACHE_PREFIX}*"
        keys = redis_client.keys(pattern)
        
        if not keys:
            print(f"   ⚠️  No cached symbols found in Redis")
            return {}
        
        # Extract symbols and fetch their instrument_keys
        symbol_to_key = {}
        for key in keys:
            # Remove prefix to get symbol name
            symbol = key.replace(REDIS_CACHE_PREFIX, "")
            instrument_key = redis_client.get(key)
            if instrument_key:
                symbol_to_key[symbol] = instrument_key
        
        print(f"   ✅ Retrieved {len(symbol_to_key)} symbols from Redis cache")
        return symbol_to_key
    except Exception as e:
        print(f"   ⚠️  Error reading from Redis cache: {e}")
        return {}


def check_data_availability(instrument_key: str, min_days: int = 365) -> Tuple[bool, Optional[datetime]]:
    """
    Check if at least min_days of historical data exists for an instrument.
    Also returns the latest timestamp if data exists.
    
    Args:
        instrument_key: Instrument key
        min_days: Minimum number of days required (default: 365 for 1 year)
        
    Returns:
        Tuple of (has_sufficient_data, latest_timestamp)
    """
    from database_utils import get_db, DailyCandleData
    
    # Query directly to extract timestamps while session is active
    with get_db() as db:
        # Get all data for this instrument
        all_data = db.query(DailyCandleData).filter(
            DailyCandleData.instrument_key == instrument_key
        ).all()
        
        if not all_data:
            return False, None
        
        # Extract timestamps while session is still active
        timestamps = [data.timestamp for data in all_data]
    
    # Sort by timestamp descending (now using plain datetime values, not ORM objects)
    timestamps.sort(reverse=True)
    latest_timestamp = timestamps[0]
    
    # Check if we have at least min_days
    if len(timestamps) >= min_days:
        return True, latest_timestamp
    
    # Also check date range
    oldest_timestamp = timestamps[-1]
    days_diff = (latest_timestamp - oldest_timestamp).days
    
    if days_diff >= min_days:
        return True, latest_timestamp
    
    return False, latest_timestamp


def delete_instrument_data(instrument_key: str) -> int:
    """
    Delete all daily candle data for an instrument.
    
    Args:
        instrument_key: Instrument key
        
    Returns:
        Number of records deleted
    """
    from database_utils import get_db, DailyCandleData
    
    try:
        with get_db() as db:
            deleted_count = db.query(DailyCandleData).filter(
                DailyCandleData.instrument_key == instrument_key
            ).delete()
            db.commit()
            print(f"   🗑️  Deleted {deleted_count} existing records for {instrument_key}")
            return deleted_count
    except Exception as e:
        print(f"   ❌ Error deleting data for {instrument_key}: {e}")
        return 0


def fetch_historical_data_v3(
    instrument_key: str,
    from_date: datetime,
    to_date: datetime,
    unit: str = "days",
    interval: str = "1"
) -> List[Dict]:
    """
    Fetch historical candle data from Upstox API V3 using Python SDK.
    
    Args:
        instrument_key: Instrument key (e.g., "NSE_EQ|INE002A01018")
        from_date: Start date (inclusive)
        to_date: End date (inclusive)
        unit: Time unit (minutes, hours, days, weeks, months)
        interval: Interval value (e.g., "1" for daily)
        
    Returns:
        List of candle dictionaries with keys: timestamp, open, high, low, close, volume, open_interest
    """
    from database_utils import get_access_token
    
    access_token = get_access_token("upstox")
    if not access_token:
        print(f"   ❌ No access token available for Upstox")
        return []
    
    try:
        import upstox_client
        
        # Format dates as YYYY-MM-DD
        from_date_str = from_date.strftime("%Y-%m-%d")
        to_date_str = to_date.strftime("%Y-%m-%d")
        
        # Configure Upstox client
        configuration = upstox_client.Configuration()
        configuration.access_token = access_token
        
        # Create API client and instance
        api_client = upstox_client.ApiClient(configuration)
        api_instance = upstox_client.HistoryV3Api(api_client)
        
        print(f"   📥 Fetching historical data: {instrument_key} from {from_date_str} to {to_date_str}")
        
        # Call API V3 method
        # get_historical_candle_data1 signature: (instrument_key, unit, interval, to_date, from_date)
        response = api_instance.get_historical_candle_data1(
            instrument_key=instrument_key,
            unit=unit,
            interval=interval,
            to_date=to_date_str,
            from_date=from_date_str
        )
        
        # Parse response
        # Response is typically a model object, convert to dict if needed
        if hasattr(response, 'to_dict'):
            data = response.to_dict()
        elif hasattr(response, 'data'):
            data = response.data
        else:
            data = response
        
        # Handle different response structures
        if isinstance(data, dict):
            if data.get("status") != "success":
                print(f"   ⚠️  API returned non-success status: {data.get('status')}")
                return []
            candles = data.get("data", {}).get("candles", [])
        elif hasattr(data, 'candles'):
            candles = data.candles
        elif isinstance(data, list):
            candles = data
        else:
            # Try to extract candles from response object
            candles = getattr(response, 'candles', [])
        
        # Parse candles: [timestamp, open, high, low, close, volume, open_interest]
        parsed_candles = []
        for candle in candles:
            if len(candle) >= 6:
                parsed_candles.append({
                    "timestamp": candle[0],  # ISO format timestamp string
                    "open": float(candle[1]),
                    "high": float(candle[2]),
                    "low": float(candle[3]),
                    "close": float(candle[4]),
                    "volume": int(candle[5]) if candle[5] else 0,
                    "open_interest": int(candle[6]) if len(candle) > 6 and candle[6] else 0
                })
        
        print(f"   ✅ Fetched {len(parsed_candles)} candles from API")
        return parsed_candles
        
    except Exception as e:
        print(f"   ❌ Error fetching historical data: {e}")
        import traceback
        traceback.print_exc()
        return []

