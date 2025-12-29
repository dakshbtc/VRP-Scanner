"""
Celery Beat scheduled tasks for VRP Scanner Engine

Runs periodic tasks like daily token refresh and instrument data refresh.
"""
from celery_app import celery_app
from datetime import datetime, timedelta
from typing import Optional
import pytz
import config
from upstox_auth import get_access_token_automated

# IST timezone (Indian Standard Time: UTC+5:30)
IST = pytz.timezone('Asia/Kolkata')

# Import SQLAlchemy database utilities from shared module
from database_utils import get_access_token, save_access_token, save_instruments

# Import instruments fetcher from utils
from utils.instruments_fetcher import fetch_nse_instruments, normalize_instrument_data


@celery_app.task(name='refresh_upstox_token_daily')
def refresh_upstox_token_daily():
    """
    Daily task to automatically get a new Upstox access token.
    Scheduled to run at 3:31 AM IST.
    
    Uses Selenium automation to open login page, wait for authentication,
    and exchange the auth code for a new access token.
    
    Note: This requires manual login in the browser window that opens.
    For fully automated setup, consider using a refresh token mechanism
    or headless browser with stored credentials.
    """
    try:
        print(f"\n🔄 Starting Upstox token refresh at {datetime.now().strftime('%Y-%m-%d %H:%M:%S IST')}")
        
        # Debug: Check raw environment variable and config value
        import os
        raw_env_value = os.getenv("CONNECTOR_TYPE", "NOT_SET")
        config_value = config.CONNECTOR_TYPE
        print(f"   Debug - Raw env CONNECTOR_TYPE: '{raw_env_value}'")
        print(f"   Debug - Config.CONNECTOR_TYPE: '{config_value}'")
        
        # Check if Upstox is configured
        # Note: Since we only support Upstox now, we allow this task to run
        # even if CONNECTOR_TYPE is not explicitly set (defaults to "upstox")
        connector_type = (config.CONNECTOR_TYPE or "upstox").strip().lower() if config.CONNECTOR_TYPE else "upstox"
        
        # Debug: Show what connector type was detected
        print(f"   Detected CONNECTOR_TYPE (after processing): '{connector_type}'")
        
        if connector_type != "upstox":
            print(f"⚠️  Connector type is '{connector_type}', but only 'upstox' is supported. Skipping token refresh.")
            print(f"   💡 Set CONNECTOR_TYPE=upstox in your .env file")
            return {
                "status": "skipped",
                "reason": f"Connector type '{connector_type}' not supported (only 'upstox' is supported)",
                "timestamp": datetime.now().isoformat()
            }
        
        # Check if OAuth config is available
        # client_id uses UPSTOX_API_KEY (as per Upstox API requirements)
        client_id = config.UPSTOX_API_KEY
        client_secret = config.UPSTOX_SECRET_KEY
        totp_key = config.UPSTOX_TOTP_KEY
        redirect_uri = config.UPSTOX_REDIRECT_URI

        
        if not client_id or not client_secret or not redirect_uri:
            print("❌ Missing Upstox OAuth configuration:")
            print(f"   UPSTOX_API_KEY (client_id): {'✅' if client_id else '❌ Missing'}")
            print(f"   UPSTOX_SECRET_KEY: {'✅' if client_secret else '❌ Missing'}")
            print(f"   UPSTOX_REDIRECT_URI: {'✅' if redirect_uri else '❌ Missing'}")
            return {
                "status": "failed",
                "reason": "Missing OAuth configuration",
                "timestamp": datetime.now().isoformat()
            }
        
        # Attempt to get new access token using automated flow
        # Run in headless mode for server environments
        # Note: This will still require manual login unless you have automated credentials
        print("   Attempting to get new access token via automated authentication...")
        new_access_token = get_access_token_automated(headless_mode=False, timeout=600)  # 10 minute timeout
        
        if new_access_token:
            print(f"✅ Successfully obtained new access token: {new_access_token[:20]}...")
            
            # Save access token to database using SQLAlchemy (replaces old token in same row)
            print("   Saving access token to database...")
            saved = save_access_token("upstox", new_access_token)
            
            if saved:
                print("   ✅ Access token saved to database successfully")
                print("   ✅ Old token replaced with new token in the same row")
                print("   ℹ️  Connector will use new token on next initialization")
            else:
                print("   ⚠️  Failed to save token to database, but token was obtained")
                print(f"   ⚠️  Manual update required: Set UPSTOX_ACCESS_TOKEN={new_access_token}")
            
            return {
                "status": "success",
                "message": "New access token obtained and saved to database",
                "token_preview": new_access_token[:20] + "...",
                "saved_to_db": saved,
                "timestamp": datetime.now().isoformat()
            }
        else:
            print("❌ Failed to obtain new access token")
            print("   This may require manual intervention or the token may still be valid")
        return {
                "status": "failed",
                "message": "Could not obtain new access token",
            "timestamp": datetime.now().isoformat()
        }
            
    except Exception as e:
        print(f"❌ Error in Upstox token refresh: {e}")
        import traceback
        traceback.print_exc()
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }


@celery_app.task(name='refresh_upstox_instruments_daily')
def refresh_upstox_instruments_daily():
    """
    Daily task to fetch and store Upstox NSE instruments data.
    Scheduled to run at 6:15 AM IST (after Upstox refreshes data at 6 AM).
    
    Fetches NSE instrument list from Upstox Instruments API (gzipped JSON)
    and stores in TimescaleDB. Supports EQ, FUT, CE/PE (Options), and INDEX
    instrument types. Old data is deleted and replaced with new data.
    """
    try:
        print(f"\n🔄 Starting Upstox instruments refresh at {datetime.now().strftime('%Y-%m-%d %H:%M:%S IST')}")
        
        # Fetch NSE instruments from Upstox API
        print("   Fetching NSE instruments from Upstox API...")
        instruments = fetch_nse_instruments(timeout=120)  # 2 minute timeout for large gzipped file
        
        if not instruments:
            print("❌ Failed to fetch instruments from API")
            return {
                "status": "failed",
                "message": "Could not fetch instruments from Upstox API",
                "timestamp": datetime.now().isoformat()
            }
        
        if len(instruments) == 0:
            print("⚠️  No instruments returned from API")
            return {
                "status": "failed",
                "message": "Empty instruments list from API",
                "timestamp": datetime.now().isoformat()
            }
        
        # Normalize instrument data
        print(f"   Normalizing {len(instruments)} instruments...")
        normalized_instruments = []
        skipped_count = 0
        
        for inst in instruments:
            try:
                normalized = normalize_instrument_data(inst)
                
                # Validate required fields
                if not normalized.get("instrument_key"):
                    skipped_count += 1
                    continue
                
                normalized_instruments.append(normalized)
            except Exception as e:
                print(f"   ⚠️  Error normalizing instrument: {e}")
                skipped_count += 1
                continue
        
        if skipped_count > 0:
            print(f"   ⚠️  Skipped {skipped_count} invalid instruments")
        
        if len(normalized_instruments) == 0:
            print("❌ No valid instruments after normalization")
            return {
                "status": "failed",
                "message": "No valid instruments after normalization",
                "timestamp": datetime.now().isoformat()
            }
        
        # Save to database (deletes old data and inserts new)
        print(f"   Saving {len(normalized_instruments)} instruments to database...")
        data_date = datetime.now(IST)
        inserted_count, deleted_count = save_instruments(normalized_instruments, data_date)
        
        if inserted_count == 0:
            print("❌ Failed to save instruments to database")
            return {
                "status": "failed",
                "message": "No instruments were saved to database",
                "timestamp": datetime.now().isoformat()
            }
        
        print(f"✅ Successfully refreshed instruments:")
        print(f"   - Deleted: {deleted_count} old records")
        print(f"   - Inserted: {inserted_count} new records")
        print(f"   - Data date: {data_date.strftime('%Y-%m-%d %H:%M:%S IST')}")
        
        return {
            "status": "success",
            "message": "Instruments refreshed successfully",
            "deleted_count": deleted_count,
            "inserted_count": inserted_count,
            "total_fetched": len(instruments),
            "skipped_count": skipped_count,
            "data_date": data_date.isoformat(),
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        print(f"❌ Error in Upstox instruments refresh: {e}")
        import traceback
        traceback.print_exc()
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }


@celery_app.task(name='sync_daily_historical_data')
def sync_daily_historical_data():
    """
    Daily task to sync historical daily candle data for symbols from CSV.
    Scheduled to run at 6:45 AM IST.
    
    This task:
    1. Reads symbols from latest CSV file (LA-MOST-ACTIVE-UNDERLYING-*.csv)
    2. Builds Redis cache mapping symbol -> instrument_key
    3. For each symbol:
       - Checks if at least 1 year of data exists
       - If yes: Fetches only new data since last timestamp
       - If no: Deletes existing data, fetches 1 year, and inserts
    """
    try:
        from utils.historical_data_sync import (
            get_latest_csv_file,
            read_symbols_from_csv,
            build_symbol_to_instrument_key_cache,
            save_to_redis_cache,
            check_data_availability,
            delete_instrument_data,
            fetch_historical_data_v3
        )
        from database_utils import save_daily_candle_data
        
        print(f"\n🔄 Starting daily historical data sync at {datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S IST')}")
        
        # Step 1: Read symbols from CSV
        csv_file = get_latest_csv_file()
        if not csv_file:
            return {
                "status": "failed",
                "message": "Could not find CSV file",
                "timestamp": datetime.now(IST).isoformat()
            }
        
        symbols = read_symbols_from_csv(csv_file)
        if not symbols:
            return {
                "status": "failed",
                "message": "No symbols found in CSV file",
                "timestamp": datetime.now(IST).isoformat()
            }
        
        # Step 2: Build symbol -> instrument_key mapping (now includes instrument_name)
        symbol_to_info = build_symbol_to_instrument_key_cache(symbols)
        if not symbol_to_info:
            return {
                "status": "failed",
                "message": "Could not find instrument keys for any symbols",
                "timestamp": datetime.now(IST).isoformat()
            }
        
        # Step 3: Save to Redis cache (extract just instrument_key for cache)
        symbol_to_key = {symbol: info["instrument_key"] for symbol, info in symbol_to_info.items()}
        save_to_redis_cache(symbol_to_key)
        
        # Step 4: Process each symbol
        today = datetime.now(IST).date()
        one_year_ago = today - timedelta(days=365)
        one_year_ago_dt = datetime.combine(one_year_ago, datetime.min.time()).replace(tzinfo=IST)
        today_dt = datetime.combine(today, datetime.min.time()).replace(tzinfo=IST)
        
        stats = {
            "total_symbols": len(symbol_to_info),
            "processed": 0,
            "skipped": 0,
            "full_refresh": 0,
            "incremental": 0,
            "errors": 0
        }
        
        for symbol, info in symbol_to_info.items():
            instrument_key = info["instrument_key"]
            instrument_name = info["instrument_name"]
            try:
                print(f"\n   Processing {symbol} ({instrument_key})...")
                
                # Check data availability
                has_sufficient_data, latest_timestamp = check_data_availability(instrument_key, min_days=180)
                
                if has_sufficient_data and latest_timestamp:
                    # Incremental update: fetch data from latest_timestamp + 1 day to today
                    from_date = latest_timestamp.date() + timedelta(days=1)
                    to_date = today
                    
                    # Skip if from_date is after today (already up to date)
                    if from_date > to_date:
                        print(f"   ✅ {symbol}: Already up to date (latest: {latest_timestamp.date()})")
                        stats["skipped"] += 1
                        continue
                    
                    print(f"   📊 {symbol}: Incremental update from {from_date} to {to_date}")
                    from_date_dt = datetime.combine(from_date, datetime.min.time()).replace(tzinfo=IST)
                    to_date_dt = datetime.combine(to_date, datetime.min.time()).replace(tzinfo=IST)
                    
                    candles = fetch_historical_data_v3(
                        instrument_key=instrument_key,
                        from_date=from_date_dt,
                        to_date=to_date_dt,
                        unit="days",
                        interval="1"
                    )
                    
                    if candles:
                        inserted = save_daily_candle_data(instrument_key, candles, instrument_name=instrument_name)
                        print(f"   ✅ {symbol}: Inserted {inserted} new records")
                        stats["incremental"] += 1
                    else:
                        print(f"   ⚠️  {symbol}: No new data available")
                        stats["skipped"] += 1
                else:
                    # Full refresh: delete existing and fetch 1 year
                    print(f"   🔄 {symbol}: Full refresh (fetching 1 year of data)")
                    
                    # Delete existing data
                    deleted = delete_instrument_data(instrument_key)
                    
                    # Fetch 1 year of data
                    candles = fetch_historical_data_v3(
                        instrument_key=instrument_key,
                        from_date=one_year_ago_dt,
                        to_date=today_dt,
                        unit="days",
                        interval="1"
                    )
                    
                    if candles:
                        inserted = save_daily_candle_data(instrument_key, candles, instrument_name=instrument_name)
                        print(f"   ✅ {symbol}: Inserted {inserted} records (deleted {deleted} old)")
                        stats["full_refresh"] += 1
                    else:
                        print(f"   ⚠️  {symbol}: No data fetched from API")
                        stats["errors"] += 1
                
                stats["processed"] += 1
                
            except Exception as e:
                print(f"   ❌ Error processing {symbol}: {e}")
                import traceback
                traceback.print_exc()
                stats["errors"] += 1
                continue
        
        print(f"\n✅ Historical data sync completed:")
        print(f"   - Total symbols: {stats['total_symbols']}")
        print(f"   - Processed: {stats['processed']}")
        print(f"   - Full refresh: {stats['full_refresh']}")
        print(f"   - Incremental: {stats['incremental']}")
        print(f"   - Skipped: {stats['skipped']}")
        print(f"   - Errors: {stats['errors']}")
        
        return {
            "status": "success",
            "message": "Historical data sync completed",
            "stats": stats,
            "timestamp": datetime.now(IST).isoformat()
        }
        
    except Exception as e:
        print(f"❌ Error in historical data sync: {e}")
        import traceback
        traceback.print_exc()
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now(IST).isoformat()
        }


@celery_app.task(name='calculate_30day_realized_volatility')
def calculate_30day_realized_volatility():
    """
    Daily task to calculate 30-day realized volatility for all symbols.
    
    This task:
    1. Reads symbol -> instrument_key mappings from Redis cache (created by historical data sync)
    2. For each symbol:
       - Checks the last RV calculation date in the RV table
       - Fetches daily candle data needed for calculation (from last date to today)
       - Calculates rolling 30-day RV for all dates from last date to today
       - Saves RV data to the database
    """
    try:
        from utils.historical_data_sync import (
            get_all_from_redis_cache
        )
        from utils.rv_calculator import (
            get_last_rv_date,
            calculate_rv_for_date_range
        )
        from database_utils import (
            get_daily_candle_data,
            save_realized_volatility_30day,
            get_db,
            Instrument
        )
        
        print(f"\n🔄 Starting 30-day RV calculation at {datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S IST')}")
        
        # Step 1: Get all symbols from Redis cache
        symbol_to_key = get_all_from_redis_cache()
        if not symbol_to_key:
            return {
                "status": "failed",
                "message": "No symbols found in Redis cache. Please run historical data sync first.",
                "timestamp": datetime.now(IST).isoformat()
            }
        
        print(f"   ✅ Found {len(symbol_to_key)} symbols in Redis cache")
        
        # Step 2: Build symbol -> instrument_key + instrument_name mapping
        # Query database once to get instrument_name for all instrument_keys
        symbol_to_info = {}
        instrument_keys = list(symbol_to_key.values())
        
        with get_db() as db:
            # Batch query all instruments
            instruments = db.query(Instrument).filter(
                Instrument.instrument_key.in_(instrument_keys)
            ).all()
            
            # Create a mapping of instrument_key -> instrument_name
            key_to_name = {inst.instrument_key: inst.name for inst in instruments}
            
            # Build symbol_to_info dict
            for symbol, instrument_key in symbol_to_key.items():
                instrument_name = key_to_name.get(instrument_key, symbol)  # Fallback to symbol if not found
                symbol_to_info[symbol] = {
                    "instrument_key": instrument_key,
                    "instrument_name": instrument_name
                }
        
        if not symbol_to_info:
            return {
                "status": "failed",
                "message": "Could not find instrument information for any symbols",
                "timestamp": datetime.now(IST).isoformat()
            }
        
        # Step 3: Process each symbol
        today = datetime.now(IST).date()
        today_dt = datetime.combine(today, datetime.min.time()).replace(tzinfo=IST)
        
        # We need at least 31 days of data to calculate 30-day RV (30 days of returns)
        min_days_needed = 31
        
        stats = {
            "total_symbols": len(symbol_to_info),
            "processed": 0,
            "skipped": 0,
            "calculated": 0,
            "errors": 0
        }
        
        for symbol, info in symbol_to_info.items():
            instrument_key = info["instrument_key"]
            instrument_name = info["instrument_name"]
            try:
                print(f"\n   Processing {symbol} ({instrument_key})...")
                
                # Get last RV calculation date
                last_rv_date = get_last_rv_date(instrument_key)
                
                # Fetch all available candle data first to determine date range
                from database_utils import get_db, DailyCandleData
                candle_dicts = []
                earliest_candle_date = None
                
                with get_db() as db:
                    # Fetch all candle data for this instrument
                    query = db.query(DailyCandleData).filter(
                        DailyCandleData.instrument_key == instrument_key
                    ).order_by(DailyCandleData.timestamp.asc())
                    
                    candles = query.all()
                    
                    # Extract values while session is still active
                    for candle in candles:
                        candle_dicts.append({
                            "timestamp": candle.timestamp,  # Extract while session active
                            "close": float(candle.close)
                        })
                        if earliest_candle_date is None:
                            earliest_candle_date = candle.timestamp
                
                if not candle_dicts:
                    print(f"   ⚠️  {symbol}: No candle data available")
                    stats["skipped"] += 1
                    continue
                
                # Check if we have enough data
                if len(candle_dicts) < min_days_needed:
                    print(f"   ⚠️  {symbol}: Insufficient candle data ({len(candle_dicts)} days, need {min_days_needed})")
                    stats["skipped"] += 1
                    continue
                
                # Determine start_date for RV calculation
                if last_rv_date:
                    # Calculate from day after last RV date
                    start_date = last_rv_date + timedelta(days=1)
                    print(f"   📊 {symbol}: Last RV calculated on {last_rv_date.date()}, calculating from {start_date.date()}")
                else:
                    # No previous RV data - calculate from the first possible date
                    # First RV can be calculated after we have 30 trading days of data
                    # So start_date = earliest_candle_date + 30 trading days (approximately)
                    # For simplicity, we'll let calculate_rv_for_date_range handle this
                    # by setting start_date to earliest_candle_date, and it will skip until 30 days are available
                    start_date = earliest_candle_date
                    print(f"   📊 {symbol}: No previous RV data, earliest candle: {earliest_candle_date.date()}, will calculate from first possible date")
                
                # Skip if start_date is after today
                if start_date.date() > today:
                    print(f"   ✅ {symbol}: Already up to date (last RV: {last_rv_date.date()})")
                    stats["skipped"] += 1
                    continue
                
                # Calculate RV for the date range
                # calculate_rv_for_date_range will automatically skip dates until 30 days of data are available
                rv_results = calculate_rv_for_date_range(
                    candles=candle_dicts,
                    start_date=start_date,
                    end_date=today_dt,
                    window=30
                )
                
                if not rv_results:
                    print(f"   ⚠️  {symbol}: No RV values calculated")
                    stats["skipped"] += 1
                    continue
                
                # Save RV data
                inserted = save_realized_volatility_30day(
                    instrument_key=instrument_key,
                    rv_data=rv_results,
                    instrument_name=instrument_name
                )
                
                print(f"   ✅ {symbol}: Calculated and saved {inserted} RV values")
                stats["calculated"] += inserted
                stats["processed"] += 1
                
            except Exception as e:
                print(f"   ❌ Error processing {symbol}: {e}")
                import traceback
                traceback.print_exc()
                stats["errors"] += 1
                continue
        
        print(f"\n✅ 30-day RV calculation completed:")
        print(f"   - Total symbols: {stats['total_symbols']}")
        print(f"   - Processed: {stats['processed']}")
        print(f"   - RV values calculated: {stats['calculated']}")
        print(f"   - Skipped: {stats['skipped']}")
        print(f"   - Errors: {stats['errors']}")
        
        return {
            "status": "success",
            "message": "30-day RV calculation completed",
            "stats": stats,
            "timestamp": datetime.now(IST).isoformat()
        }
        
    except Exception as e:
        print(f"❌ Error in RV calculation: {e}")
        import traceback
        traceback.print_exc()
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now(IST).isoformat()
        }


@celery_app.task(name='calculate_30day_atm_iv')
def calculate_30day_atm_iv():
    """
    Daily task to calculate 30-day ATM (At-The-Money) Implied Volatility
    for major indices using constant-maturity construction (VIX-style).
    
    This task:
    1. Fetches option chain data for major indices (Nifty 50, Bank Nifty, etc.)
    2. Calculates 30-day ATM IV using variance interpolation method
    3. Stores the IV values in Redis with 24-hour TTL
    
    Methodology:
    - Compute Delta-ATM IV for each expiry (|Δ| ≈ 0.5)
    - Convert to variance × time: Var_i = σ²_ATM,i × T_i
    - Interpolate variance across expiries to get 30-day variance
    - Convert back to 30-day ATM IV: σ_30d = √(Var_30d / 30d)
    """
    try:
        from utils.atm_iv_calculator import (
            fetch_option_chain,
            calculate_30day_atm_iv_from_chains,
            save_atm_iv_to_redis,
            get_available_expiries
        )
        from utils.historical_data_sync import get_all_from_redis_cache
        
        print(f"\n🔄 Starting 30-day ATM IV calculation at {datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S IST')}")
        
        # Get all symbols from Redis cache (created by historical data sync)
        # Format: {symbol: instrument_key}
        symbol_to_key = get_all_from_redis_cache()
        if not symbol_to_key:
            return {
                "status": "failed",
                "message": "No symbols found in Redis cache. Please run historical data sync first.",
                "timestamp": datetime.now(IST).isoformat()
            }
        
        print(f"   ✅ Found {len(symbol_to_key)} symbols in Redis cache")
        print(f"   ✅ Processing {len(symbol_to_key)} symbols from cache")
        
        stats = {
            "total_symbols": len(symbol_to_key),
            "processed": 0,
            "successful": 0,
            "failed": 0,
            "skipped": 0,
            "errors": 0
        }
        
        for symbol, underlying_key in symbol_to_key.items():
            try:
                print(f"\n   Processing {symbol} ({underlying_key})...")
                
                # Get available expiries
                expiries = get_available_expiries(underlying_key)
                if not expiries:
                    print(f"   ⚠️  {symbol}: No expiries found (may not have options)")
                    stats["skipped"] += 1
                    continue
                
                # Fetch option chains for multiple expiries
                option_chains = []
                for expiry in expiries[:4]:  # Use first 4 expiries
                    chain_data = fetch_option_chain(underlying_key, expiry)
                    if chain_data:
                        option_chains.append(chain_data)
                
                if not option_chains:
                    print(f"   ⚠️  {symbol}: No option chain data available (may not have options)")
                    stats["skipped"] += 1
                    continue
                
                # Calculate 30-day ATM IV
                atm_iv = calculate_30day_atm_iv_from_chains(option_chains, target_days=30.0)
                
                if atm_iv is None:
                    print(f"   ⚠️  {symbol}: Could not calculate ATM IV")
                    stats["failed"] += 1
                    continue
                
                # Save to Redis with 24-hour TTL
                saved = save_atm_iv_to_redis(underlying_key, atm_iv, ttl=86400)
                
                if saved:
                    print(f"   ✅ {symbol}: 30-day ATM IV = {atm_iv:.4f} ({atm_iv*100:.2f}%)")
                    stats["successful"] += 1
                else:
                    print(f"   ⚠️  {symbol}: Failed to save to Redis")
                    stats["failed"] += 1
                
                stats["processed"] += 1
                
            except Exception as e:
                # Check if error is due to no options available (expected for equities)
                error_msg = str(e).lower()
                if "option" in error_msg or "not available" in error_msg or "404" in error_msg:
                    print(f"   ⚠️  {symbol}: Options not available (expected for equities)")
                    stats["skipped"] += 1
                else:
                    print(f"   ❌ Error processing {symbol}: {e}")
                    import traceback
                    traceback.print_exc()
                    stats["errors"] += 1
                continue
        
        print(f"\n✅ 30-day ATM IV calculation completed:")
        print(f"   - Total symbols: {stats['total_symbols']}")
        print(f"   - Processed: {stats['processed']}")
        print(f"   - Successful: {stats['successful']}")
        print(f"   - Failed: {stats['failed']}")
        print(f"   - Skipped: {stats['skipped']} (no options available)")
        print(f"   - Errors: {stats['errors']}")
        
        return {
            "status": "success",
            "message": "30-day ATM IV calculation completed",
            "stats": stats,
            "timestamp": datetime.now(IST).isoformat()
        }
        
    except Exception as e:
        print(f"❌ Error in ATM IV calculation: {e}")
        import traceback
        traceback.print_exc()
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now(IST).isoformat()
        }


@celery_app.task(name='calculate_daily_vrp')
def calculate_daily_vrp():
    """
    Daily task to calculate Volatility Risk Premium (VRP) for all symbols.
    
    VRP = IV - RV (Implied Volatility - Realized Volatility)
    
    This task:
    1. Reads all symbols from Redis cache (created by historical data sync)
    2. For each symbol:
       - Gets 30-day ATM IV from Redis (created by ATM IV calculation task)
       - Gets latest 30-day RV from database
       - Calculates VRP (ratio and difference)
       - Calculates RV percentile (current RV vs historical distribution)
       - Stores VRP data in TimescaleDB
    """
    try:
        from utils.historical_data_sync import get_all_from_redis_cache
        from utils.vrp_calculator import (
            get_iv_from_redis,
            get_latest_rv,
            get_rv_history,
            calculate_rv_percentile,
            calculate_rv_30day_stats,
            calculate_vrp
        )
        from database_utils import save_vrp_data
        
        print(f"\n🔄 Starting daily VRP calculation at {datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S IST')}")
        
        # Get all symbols from Redis cache
        symbol_to_key = get_all_from_redis_cache()
        if not symbol_to_key:
            return {
                "status": "failed",
                "message": "No symbols found in Redis cache. Please run historical data sync first.",
                "timestamp": datetime.now(IST).isoformat()
            }
        
        print(f"   ✅ Found {len(symbol_to_key)} symbols in Redis cache")
        
        # Get current datetime (actual calculation time in IST)
        # This will be stored in the database to make each calculation unique
        calculation_datetime = datetime.now(IST)
        
        stats = {
            "total_symbols": len(symbol_to_key),
            "processed": 0,
            "successful": 0,
            "skipped_no_iv": 0,
            "skipped_no_rv": 0,
            "skipped_insufficient_data": 0,
            "errors": 0
        }
        
        for symbol, instrument_key in symbol_to_key.items():
            try:
                print(f"\n   Processing {symbol} ({instrument_key})...")
                
                # Step 1: Get IV from Redis
                iv = get_iv_from_redis(instrument_key)
                if iv is None:
                    print(f"   ⚠️  {symbol}: No IV found in Redis (may not have options)")
                    stats["skipped_no_iv"] += 1
                    continue
                
                # Step 2: Get latest RV from database
                # Use today's date (start of day) to get RV for today
                today = calculation_datetime.date()
                today_start = datetime.combine(today, datetime.min.time()).replace(tzinfo=IST)
                rv = get_latest_rv(instrument_key, today_start)
                if rv is None:
                    print(f"   ⚠️  {symbol}: No RV found for today")
                    stats["skipped_no_rv"] += 1
                    continue
                
                # Step 3: Get RV history for percentile calculation
                rv_history = get_rv_history(instrument_key, lookback_days=365)
                
                # Step 4: Calculate RV percentile
                rv_percentile = None
                rv_30day_stats = {"avg": None, "min": None, "max": None}
                
                if rv_history and len(rv_history) >= 10:
                    # Calculate percentile
                    rv_percentile = calculate_rv_percentile(rv, rv_history)
                    
                    # Calculate 30-day stats
                    rv_30day_stats = calculate_rv_30day_stats(rv_history)
                else:
                    print(f"   ⚠️  {symbol}: Insufficient RV history for percentile ({len(rv_history) if rv_history else 0} values)")
                    stats["skipped_insufficient_data"] += 1
                    # Still calculate VRP even without percentile
                
                # Step 5: Calculate VRP
                vrp_metrics = calculate_vrp(iv, rv)
                
                # Step 6: Save to database with actual calculation datetime
                saved = save_vrp_data(
                    underlying_symbol=symbol,
                    calculation_datetime=calculation_datetime,  # Store actual datetime when calculation was done
                    iv=iv,
                    rv=rv,
                    vrp_ratio=vrp_metrics.get("vrp_ratio"),
                    vrp_difference=vrp_metrics.get("vrp_difference"),
                    rv_percentile=rv_percentile,
                    rv_30day_avg=rv_30day_stats.get("avg"),
                    rv_30day_min=rv_30day_stats.get("min"),
                    rv_30day_max=rv_30day_stats.get("max"),
                    instrument_key=instrument_key
                )
                
                if saved:
                    vrp_diff = vrp_metrics.get("vrp_difference", 0)
                    vrp_ratio = vrp_metrics.get("vrp_ratio", 0)
                    pctile_str = f"{rv_percentile*100:.1f}%" if rv_percentile else "N/A"
                    print(f"   ✅ {symbol}: IV={iv*100:.2f}%, RV={rv*100:.2f}%, VRP_diff={vrp_diff*100:.2f}%, RV_pctile={pctile_str}")
                    stats["successful"] += 1
                else:
                    print(f"   ⚠️  {symbol}: Failed to save VRP data")
                    stats["errors"] += 1
                
                stats["processed"] += 1
                
            except Exception as e:
                print(f"   ❌ Error processing {symbol}: {e}")
                import traceback
                traceback.print_exc()
                stats["errors"] += 1
                continue
        
        print(f"\n✅ Daily VRP calculation completed:")
        print(f"   - Total symbols: {stats['total_symbols']}")
        print(f"   - Processed: {stats['processed']}")
        print(f"   - Successful: {stats['successful']}")
        print(f"   - Skipped (no IV): {stats['skipped_no_iv']}")
        print(f"   - Skipped (no RV): {stats['skipped_no_rv']}")
        print(f"   - Skipped (insufficient data): {stats['skipped_insufficient_data']}")
        print(f"   - Errors: {stats['errors']}")
        
        return {
            "status": "success",
            "message": "Daily VRP calculation completed",
            "stats": stats,
            "timestamp": datetime.now(IST).isoformat()
        }
        
    except Exception as e:
        print(f"❌ Error in VRP calculation: {e}")
        import traceback
        traceback.print_exc()
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now(IST).isoformat()
        }

