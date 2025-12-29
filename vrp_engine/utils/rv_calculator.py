"""
Utility functions for calculating 30-day realized volatility (RV).

Realized volatility is calculated as the annualized standard deviation of daily log returns
over a rolling 30-day window.
"""
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
import math
import pytz

# IST timezone
IST = pytz.timezone('Asia/Kolkata')


def calculate_daily_returns(prices: List[float]) -> List[float]:
    """
    Calculate daily log returns from a list of closing prices.
    
    Formula: r_t = ln(P_t / P_{t-1})
    
    Args:
        prices: List of closing prices in chronological order (oldest first)
        
    Returns:
        List of daily log returns (one less than input length)
    """
    if len(prices) < 2:
        return []
    
    returns = []
    for i in range(1, len(prices)):
        if prices[i-1] > 0 and prices[i] > 0:
            # Log return: ln(P_t / P_{t-1})
            log_return = math.log(prices[i] / prices[i-1])
            returns.append(log_return)
        else:
            # Handle zero or negative prices (shouldn't happen, but safety check)
            returns.append(0.0)
    
    return returns


def calculate_rolling_rv(
    prices: List[float],
    window: int = 30
) -> List[Dict[str, float]]:
    """
    Calculate rolling 30-day realized volatility from a list of closing prices.
    
    For each day, calculates RV using the previous 30 days of data.
    Returns RV values starting from day 31 (need 30 days of history).
    
    Args:
        prices: List of closing prices in chronological order (oldest first)
        window: Rolling window size in days (default: 30)
        
    Returns:
        List of dictionaries with keys: 'rv', 'mean_return', 'std_return'
        Each dict corresponds to a date (starting from index window-1)
    """
    if len(prices) < window + 1:  # Need at least window+1 prices to calculate window returns
        return []
    
    results = []
    
    # Calculate all daily returns first
    returns = calculate_daily_returns(prices)
    
    # Calculate rolling statistics
    for i in range(window - 1, len(returns)):  # Start from index window-1 to have window returns
        # Get returns for the rolling window
        window_returns = returns[i - (window - 1):i + 1]  # window number of returns
        
        if len(window_returns) < window:
            continue
        
        # Calculate mean return
        mean_return = sum(window_returns) / len(window_returns)
        
        # Calculate standard deviation
        variance = sum((r - mean_return) ** 2 for r in window_returns) / len(window_returns)
        std_return = math.sqrt(variance)
        
        # Annualize: multiply by sqrt(252) for daily data
        # 252 is the approximate number of trading days per year
        annualized_rv = std_return * math.sqrt(252)
        
        results.append({
            'rv': annualized_rv,
            'mean_return': mean_return,
            'std_return': std_return
        })
    
    return results


def calculate_rv_for_date_range(
    candles: List[Dict],
    start_date: datetime,
    end_date: datetime,
    window: int = 30
) -> List[Dict]:
    """
    Calculate rolling 30-day RV for a date range from candle data.
    
    Args:
        candles: List of candle dictionaries with keys: timestamp, close
                 Should be sorted by timestamp (oldest first)
        start_date: Start date for RV calculation (inclusive)
        end_date: End date for RV calculation (inclusive)
        window: Rolling window size in days (default: 30)
        
    Returns:
        List of dictionaries with keys: 'calculation_date', 'rv', 'mean_return', 'std_return'
    """
    if not candles or len(candles) < window + 1:
        return []
    
    # Extract closing prices and timestamps
    # Ensure candles are sorted by timestamp (oldest first)
    sorted_candles = sorted(candles, key=lambda x: x['timestamp'])
    
    # Extract prices and corresponding dates
    prices = []
    dates = []
    for candle in sorted_candles:
        timestamp = candle['timestamp']
        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp.replace('Z', '+05:30'))
        if timestamp.tzinfo is None:
            timestamp = IST.localize(timestamp)
        elif timestamp.tzinfo != IST:
            timestamp = timestamp.astimezone(IST)
        
        close_price = float(candle['close'])
        prices.append(close_price)
        dates.append(timestamp)
    
    # Calculate rolling RV
    rv_results = calculate_rolling_rv(prices, window=window)
    
    # Map RV results to dates
    # RV calculation logic:
    # - For a 30-day window, we need 31 prices (to get 30 returns)
    # - RV for date D uses returns from (D-30) to D (30 returns)
    # - So calculation_date = ending date of the 30-day window (the date the RV represents)
    # - This is the standard approach: RV is a historical metric tied to a specific date
    output = []
    for i, rv_data in enumerate(rv_results):
        # The RV calculated at index i corresponds to date at index (window + i)
        # This is the ending date of the 30-day window (the date the RV represents)
        date_idx = window + i
        if date_idx < len(dates):
            calc_date = dates[date_idx]
            
            # Only include if within the requested date range
            if start_date <= calc_date <= end_date:
                output.append({
                    'calculation_date': calc_date,  # Ending date of 30-day window (not current date)
                    'rv': rv_data['rv'],
                    'mean_return': rv_data['mean_return'],
                    'std_return': rv_data['std_return']
                })
    
    return output


def get_last_rv_date(instrument_key: str) -> Optional[datetime]:
    """
    Get the last calculation date for RV data for an instrument.
    
    Args:
        instrument_key: Instrument key
        
    Returns:
        Last calculation date, or None if no RV data exists
    """
    from database_utils import get_db
    from vrp_shared.models import RealizedVolatility30Day
    
    try:
        with get_db() as db:
            last_rv = db.query(RealizedVolatility30Day).filter(
                RealizedVolatility30Day.instrument_key == instrument_key
            ).order_by(RealizedVolatility30Day.calculation_date.desc()).first()
            
            if last_rv:
                # Extract timestamp while session is active
                return last_rv.calculation_date
            return None
    except Exception as e:
        print(f"   ⚠️  Error getting last RV date: {e}")
        return None

