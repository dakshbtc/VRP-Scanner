"""
Utility modules for VRP Engine.

This package contains utility functions for various operations:
- instruments_fetcher: Fetches and normalizes instrument data from Upstox API
- historical_data_sync: Utilities for syncing historical candle data
- rv_calculator: Utilities for calculating realized volatility
- atm_iv_calculator: Utilities for calculating 30-day ATM Implied Volatility
- vrp_calculator: Utilities for calculating Volatility Risk Premium (VRP)
"""

from .instruments_fetcher import (
    fetch_nse_instruments,
    normalize_instrument_data,
    NSE_ENDPOINT,
)

from .historical_data_sync import (
    get_latest_csv_file,
    read_symbols_from_csv,
    build_symbol_to_instrument_key_cache,
    save_to_redis_cache,
    get_from_redis_cache,
    get_all_from_redis_cache,
    check_data_availability,
    delete_instrument_data,
    fetch_historical_data_v3
)

from .rv_calculator import (
    calculate_daily_returns,
    calculate_rolling_rv,
    calculate_rv_for_date_range,
    get_last_rv_date
)

from .atm_iv_calculator import (
    fetch_option_chain,
    calculate_30day_atm_iv_from_chains,
    save_atm_iv_to_redis,
    get_atm_iv_from_redis,
    get_available_expiries
)

from .vrp_calculator import (
    get_iv_from_redis,
    get_latest_rv,
    get_rv_history,
    calculate_rv_percentile,
    calculate_rv_30day_stats,
    calculate_vrp
)

__all__ = [
    'fetch_nse_instruments',
    'normalize_instrument_data',
    'NSE_ENDPOINT',
    'get_latest_csv_file',
    'read_symbols_from_csv',
    'build_symbol_to_instrument_key_cache',
    'save_to_redis_cache',
    'get_from_redis_cache',
    'get_all_from_redis_cache',
    'check_data_availability',
    'delete_instrument_data',
    'fetch_historical_data_v3',
    'calculate_daily_returns',
    'calculate_rolling_rv',
    'calculate_rv_for_date_range',
    'get_last_rv_date',
    'fetch_option_chain',
    'calculate_30day_atm_iv_from_chains',
    'save_atm_iv_to_redis',
    'get_atm_iv_from_redis',
    'get_available_expiries',
    'get_iv_from_redis',
    'get_latest_rv',
    'get_rv_history',
    'calculate_rv_percentile',
    'calculate_rv_30day_stats',
    'calculate_vrp',
]

