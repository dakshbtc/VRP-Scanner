"""
Utility functions for calculating Volatility Risk Premium (VRP).

VRP = IV - RV (Implied Volatility - Realized Volatility)

This module provides functions to:
- Get IV from Redis cache
- Get RV from database
- Calculate VRP (ratio and difference)
- Calculate RV percentile (current RV vs historical distribution)
"""
from typing import Optional, Tuple, Dict
from datetime import datetime, timedelta
import pytz

# IST timezone
IST = pytz.timezone('Asia/Kolkata')


def get_iv_from_redis(underlying_key: str) -> Optional[float]:
    """
    Get 30-day ATM IV from Redis cache.
    
    Args:
        underlying_key: Instrument key of underlying
        
    Returns:
        30-day ATM IV as decimal, or None if not found
    """
    from utils.atm_iv_calculator import get_atm_iv_from_redis
    return get_atm_iv_from_redis(underlying_key)


def get_latest_rv(instrument_key: str, date: Optional[datetime] = None) -> Optional[float]:
    """
    Get the latest 30-day realized volatility for a given date.
    
    Args:
        instrument_key: Instrument key
        date: Date to get RV for (defaults to today)
        
    Returns:
        30-day RV as decimal, or None if not found
    """
    from database_utils import get_db
    from vrp_shared.models import RealizedVolatility30Day
    
    if date is None:
        date = datetime.now(IST)
    elif date.tzinfo is None:
        date = IST.localize(date)
    elif date.tzinfo != IST:
        date = date.astimezone(IST)
    
    try:
        with get_db() as db:
            # Query for RV on the specific date
            query = db.query(RealizedVolatility30Day).filter(
                RealizedVolatility30Day.instrument_key == instrument_key,
                RealizedVolatility30Day.calculation_date >= date.replace(hour=0, minute=0, second=0, microsecond=0),
                RealizedVolatility30Day.calculation_date <= date.replace(hour=23, minute=59, second=59, microsecond=999999)
            ).order_by(RealizedVolatility30Day.calculation_date.desc()).limit(1)
            
            rv_record = query.first()
            
            if rv_record:
                # Extract RV value while session is active
                return float(rv_record.realized_volatility)
            
            return None
    except Exception as e:
        print(f"   ⚠️  Error getting latest RV: {e}")
        return None


def get_rv_history(instrument_key: str, lookback_days: int = 365) -> list:
    """
    Get historical RV values for calculating percentile.
    
    Args:
        instrument_key: Instrument key
        lookback_days: Number of days to look back (default: 365 days)
        
    Returns:
        List of RV values (as floats), sorted by date (newest first)
    """
    from database_utils import get_db
    from vrp_shared.models import RealizedVolatility30Day
    
    end_date = datetime.now(IST)
    start_date = end_date - timedelta(days=lookback_days)
    
    try:
        with get_db() as db:
            query = db.query(RealizedVolatility30Day).filter(
                RealizedVolatility30Day.instrument_key == instrument_key,
                RealizedVolatility30Day.calculation_date >= start_date,
                RealizedVolatility30Day.calculation_date <= end_date
            ).order_by(RealizedVolatility30Day.calculation_date.desc())
            
            rv_data = query.all()
            
            # Extract RV values while session is active
            rv_values = [float(rv.realized_volatility) for rv in rv_data]
            return rv_values
    except Exception as e:
        print(f"   ⚠️  Error getting RV history: {e}")
        return []


def calculate_rv_percentile(
    current_rv: float,
    rv_history: list
) -> Optional[float]:
    """
    Calculate percentile of current RV compared to historical RV values.
    
    Percentile indicates where current RV stands in historical distribution.
    - 0.0 = Current RV is lower than all historical values
    - 0.5 = Current RV is at median (50th percentile)
    - 1.0 = Current RV is higher than all historical values
    
    Args:
        current_rv: Current RV value
        rv_history: List of historical RV values
        
    Returns:
        Percentile as decimal (0.0 to 1.0), or None if insufficient data
    """
    if not rv_history or len(rv_history) < 10:
        # Need at least 10 data points for meaningful percentile
        return None
    
    # Calculate percentile manually
    # Count how many historical values are less than current_rv
    # Percentile = (count of values < current_rv) / total_count
    count_below = sum(1 for rv in rv_history if rv < current_rv)
    total_count = len(rv_history)
    
    # Calculate percentile (0.0 to 1.0)
    percentile = count_below / total_count
    
    return percentile


def calculate_rv_30day_stats(rv_history: list) -> Dict[str, Optional[float]]:
    """
    Calculate statistics for last 30 days of RV values.
    
    Args:
        rv_history: List of historical RV values (should be sorted by date, newest first)
        
    Returns:
        Dictionary with avg, min, max for last 30 days
    """
    if not rv_history:
        return {"avg": None, "min": None, "max": None}
    
    # Get last 30 values (assuming daily data)
    last_30 = rv_history[:30] if len(rv_history) >= 30 else rv_history
    
    if not last_30:
        return {"avg": None, "min": None, "max": None}
    
    return {
        "avg": sum(last_30) / len(last_30),
        "min": min(last_30),
        "max": max(last_30)
    }


def calculate_vrp(
    iv: float,
    rv: float
) -> Dict[str, float]:
    """
    Calculate Volatility Risk Premium (VRP) metrics.
    
    Args:
        iv: Implied Volatility (as decimal, e.g., 0.25 for 25%)
        rv: Realized Volatility (as decimal, e.g., 0.20 for 20%)
        
    Returns:
        Dictionary with:
        - vrp_ratio: IV / RV (e.g., 1.25 means IV is 25% higher)
        - vrp_difference: IV - RV (e.g., 0.05 means 5% difference)
    """
    if rv == 0:
        return {
            "vrp_ratio": None,
            "vrp_difference": iv  # If RV is 0, difference is just IV
        }
    
    return {
        "vrp_ratio": iv / rv,
        "vrp_difference": iv - rv
    }

