"""
Utility functions for calculating 30-day ATM (At-The-Money) Implied Volatility
using constant-maturity construction (VIX-style).

This module implements the correct methodology:
1. Compute Delta-ATM IV for each expiry (|Δ| ≈ 0.5)
2. Convert to variance × time: Var_i = σ²_ATM,i × T_i
3. Interpolate variance across expiries to get 30-day variance
4. Convert back to 30-day ATM IV: σ_30d = √(Var_30d / 30d)
"""
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
import math
import pytz

# IST timezone
IST = pytz.timezone('Asia/Kolkata')


def fetch_option_chain(underlying_key: str, expiry_date: str) -> Optional[Dict]:
    """
    Fetch put/call option chain for an underlying symbol and expiry date.
    
    Args:
        underlying_key: Instrument key of underlying (e.g., "NSE_INDEX|Nifty 50")
        expiry_date: Expiry date in format YYYY-MM-DD
        
    Returns:
        Dictionary with option chain data, or None if error
    """
    from database_utils import get_access_token
    
    access_token = get_access_token("upstox")
    if not access_token:
        print(f"   ❌ No access token available for Upstox")
        return None
    
    try:
        import upstox_client
        
        # Configure Upstox client
        configuration = upstox_client.Configuration()
        configuration.access_token = access_token
        
        # Create API client and instance
        api_client = upstox_client.ApiClient(configuration)
        api_instance = upstox_client.OptionsApi(api_client)
        
        print(f"   📥 Fetching option chain: {underlying_key} expiry {expiry_date}")
        
        # Call API
        response = api_instance.get_put_call_option_chain(underlying_key, expiry_date)
        
        # Parse response
        if hasattr(response, 'to_dict'):
            data = response.to_dict()
        elif hasattr(response, 'data'):
            data = response.data
        else:
            data = response
        
        # Handle different response structures
        # Upstox API returns: {"status": "success", "data": [...]}
        if isinstance(data, dict):
            if data.get("status") != "success":
                print(f"   ⚠️  API returned non-success status: {data.get('status')}")
                return None
            chain_data = data.get("data", [])
        elif isinstance(data, list):
            # Direct list response
            chain_data = data
        else:
            # Try to get data attribute
            chain_data = getattr(response, 'data', [])
            if not isinstance(chain_data, list):
                # Might be a model object with data attribute
                if hasattr(chain_data, 'data'):
                    chain_data = chain_data.data
                else:
                    chain_data = []
        
        if not isinstance(chain_data, list):
            print(f"   ⚠️  Unexpected response format: {type(chain_data)}")
            return None
        
        print(f"   ✅ Fetched option chain with {len(chain_data)} strikes for expiry {expiry_date}")
        return {"data": chain_data, "expiry": expiry_date}
        
    except Exception as e:
        print(f"   ❌ Error fetching option chain: {e}")
        import traceback
        traceback.print_exc()
        return None


def find_atm_strike(option_chain: List[Dict], spot_price: float) -> Optional[Dict]:
    """
    Find the At-The-Money (ATM) strike.
    Prefers strikes where |Δ| ≈ 0.5 for call options, otherwise uses strike closest to spot.
    
    Args:
        option_chain: List of option chain entries
        spot_price: Current spot price of underlying
        
    Returns:
        Option chain entry for ATM strike, or None if not found
    """
    if not option_chain:
        return None
    
    # First, try to find strike with delta closest to 0.5
    atm_entry_by_delta = None
    min_delta_diff = float('inf')
    
    for entry in option_chain:
        call_options = entry.get("call_options", {})
        if call_options:
            greeks = call_options.get("option_greeks", {})
            delta = greeks.get("delta")
            
            if delta is not None:
                # Look for delta closest to 0.5
                delta_diff = abs(abs(delta) - 0.5)
                if delta_diff < min_delta_diff:
                    min_delta_diff = delta_diff
                    atm_entry_by_delta = entry
    
    # If we found a good delta match (within 0.1), use it
    if atm_entry_by_delta and min_delta_diff < 0.1:
        return atm_entry_by_delta
    
    # Otherwise, find strike closest to spot price
    atm_entry = None
    min_diff = float('inf')
    
    for entry in option_chain:
        strike = entry.get("strike_price", 0)
        if strike <= 0:
            continue
        diff = abs(strike - spot_price)
        
        if diff < min_diff:
            min_diff = diff
            atm_entry = entry
    
    return atm_entry


def get_atm_iv_from_entry(entry: Dict, option_type: str = "call") -> Optional[float]:
    """
    Extract ATM IV from option chain entry.
    
    Args:
        entry: Option chain entry dictionary
        option_type: "call" or "put"
        
    Returns:
        ATM IV as decimal (e.g., 0.20 for 20%), or None if not available
    """
    option_data = entry.get(f"{option_type}_options", {})
    if not option_data:
        return None
    
    greeks = option_data.get("option_greeks", {})
    iv = greeks.get("iv")
    
    if iv is None:
        return None
    
    # IV is typically returned as percentage (e.g., 20.5 for 20.5%)
    # Convert to decimal (0.205)
    return float(iv) / 100.0


def calculate_days_to_expiry(expiry_date: str, current_date: Optional[datetime] = None) -> float:
    """
    Calculate days to expiry from current date.
    
    Args:
        expiry_date: Expiry date in format YYYY-MM-DD
        current_date: Current date (defaults to now in IST)
        
    Returns:
        Days to expiry as float (including fractional days)
    """
    if current_date is None:
        current_date = datetime.now(IST)
    elif current_date.tzinfo is None:
        current_date = IST.localize(current_date)
    elif current_date.tzinfo != IST:
        current_date = current_date.astimezone(IST)
    
    # Parse expiry date
    if isinstance(expiry_date, str):
        expiry_dt = datetime.strptime(expiry_date, "%Y-%m-%d")
        expiry_dt = IST.localize(expiry_dt)
    else:
        expiry_dt = expiry_date
    
    # Calculate difference
    delta = expiry_dt - current_date
    days = delta.total_seconds() / (24 * 3600)
    
    return max(0.0, days)  # Don't return negative days


def calculate_30day_atm_iv_from_chains(
    option_chains: List[Dict],
    target_days: float = 30.0
) -> Optional[float]:
    """
    Calculate 30-day ATM IV using constant-maturity construction (VIX-style).
    
    Methodology:
    1. For each expiry, compute ATM IV (|Δ| ≈ 0.5)
    2. Convert to variance × time: Var_i = σ²_ATM,i × T_i
    3. Pick two expiries that bracket target_days (T1 < target_days < T2)
    4. Linearly interpolate variance: Var_target = w·Var1 + (1-w)·Var2
    5. Convert back to IV: σ_target = √(Var_target / target_days)
    
    Args:
        option_chains: List of option chain dictionaries, each with:
            - "expiry": expiry date (YYYY-MM-DD)
            - "data": list of option chain entries
        target_days: Target maturity in days (default: 30)
        
    Returns:
        30-day ATM IV as decimal (e.g., 0.20 for 20%), or None if calculation fails
    """
    if not option_chains:
        return None
    
    current_date = datetime.now(IST)
    
    # Step 1: Calculate ATM IV and variance for each expiry
    expiry_data = []
    
    for chain in option_chains:
        # Expiry can be in chain dict or in first entry
        expiry_date = chain.get("expiry")
        chain_entries = chain.get("data", [])
        
        # If expiry not in chain dict, get from first entry
        if not expiry_date and chain_entries:
            expiry_date = chain_entries[0].get("expiry")
        
        if not expiry_date or not chain_entries:
            continue
        
        # Calculate days to expiry
        days_to_expiry = calculate_days_to_expiry(expiry_date, current_date)
        
        if days_to_expiry <= 0:
            continue  # Skip expired contracts
        
        # Get spot price from first entry (should be same for all strikes)
        if not chain_entries:
            continue
        
        spot_price = chain_entries[0].get("underlying_spot_price")
        if not spot_price:
            continue
        
        # Find ATM strike
        atm_entry = find_atm_strike(chain_entries, spot_price)
        if not atm_entry:
            continue
        
        # Get ATM IV from both call and put, then average (best practice)
        # Why average?
        # 1. Put-Call Parity: In theory, ATM calls and puts should have identical IV
        #    In practice, they differ slightly due to bid-ask spreads, microstructure noise,
        #    pricing errors, and supply/demand imbalances
        # 2. Reduces Noise: Averaging mitigates bid-ask spread impact and provides
        #    a more stable and accurate estimate of true ATM IV
        # Example: If call IV = 21.2% and put IV = 20.8%, average = 21.0% (more stable)
        call_iv = get_atm_iv_from_entry(atm_entry, "call")
        put_iv = get_atm_iv_from_entry(atm_entry, "put")
        
        # Average both if available, otherwise use whichever is available
        if call_iv is not None and put_iv is not None:
            # Best practice: Average call and put IVs to reduce noise
            atm_iv = (call_iv + put_iv) / 2.0
        elif call_iv is not None:
            atm_iv = call_iv
        elif put_iv is not None:
            atm_iv = put_iv
        else:
            atm_iv = None
        
        if atm_iv is None or atm_iv <= 0:
            continue
        
        # Convert to variance × time: Var = σ² × T
        # T is in years: days_to_expiry / 365.25
        T_years = days_to_expiry / 365.25
        variance = (atm_iv ** 2) * T_years
        
        expiry_data.append({
            "expiry_date": expiry_date,
            "days_to_expiry": days_to_expiry,
            "atm_iv": atm_iv,
            "variance": variance,
            "T_years": T_years
        })
    
    if not expiry_data:
        print(f"   ⚠️  No valid expiry data found")
        return None
    
    # Sort by days to expiry
    expiry_data.sort(key=lambda x: x["days_to_expiry"])
    
    # Step 2: Find two expiries that bracket target_days
    T_target = target_days / 365.25  # Convert to years
    
    # Find expiries that bracket target
    expiry1 = None
    expiry2 = None
    
    for i, exp in enumerate(expiry_data):
        if exp["days_to_expiry"] <= target_days:
            expiry1 = exp
        if exp["days_to_expiry"] > target_days:
            expiry2 = exp
            break
    
    # If we don't have two expiries bracketing, use nearest
    if expiry1 is None and expiry2:
        # All expiries are after target, use first two
        if len(expiry_data) >= 2:
            expiry1 = expiry_data[0]
            expiry2 = expiry_data[1]
        else:
            # Only one expiry, use it
            expiry1 = expiry_data[0]
            expiry2 = expiry_data[0]
    elif expiry2 is None and expiry1:
        # All expiries are before target, use last two
        if len(expiry_data) >= 2:
            expiry1 = expiry_data[-2]
            expiry2 = expiry_data[-1]
        else:
            # Only one expiry, use it
            expiry1 = expiry_data[-1]
            expiry2 = expiry_data[-1]
    elif expiry1 is None and expiry2 is None:
        # Shouldn't happen, but fallback
        if expiry_data:
            expiry1 = expiry_data[0]
            expiry2 = expiry_data[0] if len(expiry_data) == 1 else expiry_data[1]
    
    if not expiry1 or not expiry2:
        print(f"   ⚠️  Could not find suitable expiries for interpolation")
        return None
    
    # Step 3: Interpolate variance
    T1 = expiry1["T_years"]
    T2 = expiry2["T_years"]
    Var1 = expiry1["variance"]
    Var2 = expiry2["variance"]
    
    if T1 == T2:
        # Same expiry, no interpolation needed
        variance_target = Var1
    else:
        # Linear interpolation weight
        w = (T2 - T_target) / (T2 - T1)
        variance_target = w * Var1 + (1 - w) * Var2
    
    # Step 4: Convert back to IV
    # σ = √(Var / T)
    iv_target = math.sqrt(variance_target / T_target)
    
    print(f"   ✅ Calculated {target_days}-day ATM IV: {iv_target:.4f} ({iv_target*100:.2f}%)")
    print(f"      Using expiries: {expiry1['expiry_date']} ({expiry1['days_to_expiry']:.1f}d) and {expiry2['expiry_date']} ({expiry2['days_to_expiry']:.1f}d)")
    
    return iv_target


def get_available_expiries(underlying_key: str) -> List[str]:
    """
    Get available expiry dates for an underlying symbol by querying the database.
    
    Args:
        underlying_key: Instrument key of underlying (e.g., "NSE_INDEX|Nifty 50")
        
    Returns:
        List of expiry dates in format YYYY-MM-DD, sorted ascending
    """
    from database_utils import get_db, Instrument
    
    try:
        with get_db() as db:
            # Query for options (CE/PE) with this underlying_key
            # Extract underlying symbol from key (e.g., "Nifty 50" from "NSE_INDEX|Nifty 50")
            underlying_symbol = underlying_key.split("|")[-1] if "|" in underlying_key else underlying_key
            
            # Query instruments with matching underlying
            instruments = db.query(Instrument).filter(
                Instrument.underlying_key == underlying_key,
                Instrument.instrument_type.in_(["CE", "PE"]),  # Only options
                Instrument.expiry.isnot(None)
            ).distinct(Instrument.expiry).order_by(Instrument.expiry.asc()).all()
            
            # Extract unique expiry dates
            expiries = []
            today = datetime.now(IST).date()
            
            for inst in instruments:
                if inst.expiry:
                    expiry_date = inst.expiry.date() if hasattr(inst.expiry, 'date') else inst.expiry
                    # Only include future expiries
                    if expiry_date >= today:
                        expiry_str = expiry_date.strftime("%Y-%m-%d")
                        if expiry_str not in expiries:
                            expiries.append(expiry_str)
            
            # If no expiries found in DB, fallback to calculating Thursdays
            if not expiries:
                print(f"   ⚠️  No expiries found in database for {underlying_key}, using calculated Thursdays")
                # For NSE, expiries are typically Thursdays
                # Get next 4-6 Thursdays
                days_until_thursday = (3 - today.weekday()) % 7
                if days_until_thursday == 0:
                    days_until_thursday = 7  # If today is Thursday, get next one
                
                current_date = today + timedelta(days=days_until_thursday)
                
                # Get next 6 Thursdays
                for i in range(6):
                    expiries.append(current_date.strftime("%Y-%m-%d"))
                    current_date += timedelta(days=7)
            
            return sorted(expiries)
            
    except Exception as e:
        print(f"   ⚠️  Error querying expiries from database: {e}")
        # Fallback to calculated Thursdays
        today = datetime.now(IST).date()
        expiries = []
        days_until_thursday = (3 - today.weekday()) % 7
        if days_until_thursday == 0:
            days_until_thursday = 7
        current_date = today + timedelta(days=days_until_thursday)
        for i in range(6):
            expiries.append(current_date.strftime("%Y-%m-%d"))
            current_date += timedelta(days=7)
        return expiries


def save_atm_iv_to_redis(underlying_key: str, atm_iv: float, ttl: int = 86400) -> bool:
    """
    Save 30-day ATM IV to Redis cache.
    
    Args:
        underlying_key: Instrument key of underlying (e.g., "NSE_INDEX|Nifty 50")
        atm_iv: 30-day ATM IV as decimal (e.g., 0.20 for 20%)
        ttl: Time to live in seconds (default: 86400 = 24 hours)
        
    Returns:
        True if successful, False otherwise
    """
    from utils.historical_data_sync import get_redis_client
    
    redis_client = get_redis_client()
    if not redis_client:
        return False
    
    try:
        # Redis key format: atm_iv_30day:{underlying_key}
        cache_key = f"atm_iv_30day:{underlying_key}"
        
        # Store IV as string (decimal format)
        redis_client.set(cache_key, str(atm_iv), ex=ttl)
        
        print(f"   ✅ Saved 30-day ATM IV to Redis: {underlying_key} = {atm_iv:.4f} (TTL: {ttl}s)")
        return True
    except Exception as e:
        print(f"   ❌ Error saving ATM IV to Redis: {e}")
        return False


def get_atm_iv_from_redis(underlying_key: str) -> Optional[float]:
    """
    Get 30-day ATM IV from Redis cache.
    
    Args:
        underlying_key: Instrument key of underlying
        
    Returns:
        30-day ATM IV as decimal, or None if not found
    """
    from utils.historical_data_sync import get_redis_client
    
    redis_client = get_redis_client()
    if not redis_client:
        return None
    
    try:
        cache_key = f"atm_iv_30day:{underlying_key}"
        iv_str = redis_client.get(cache_key)
        
        if iv_str:
            return float(iv_str)
        return None
    except Exception as e:
        print(f"   ⚠️  Error reading ATM IV from Redis: {e}")
        return None

