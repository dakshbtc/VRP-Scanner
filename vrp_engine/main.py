"""
VRP Engine - Utility Functions

This module provides utility functions for direct MFIV calculation.
For production use, tasks are processed via Celery (see celery_tasks.py).
"""
from mfiv import calculate_mfiv, calculate_mfiv_simple
from models.schemas import OptionData


def calculate_iv_mfiv(
    strikes: list,
    call_prices: list = None,
    put_prices: list = None,
    underlying_price: float = None,
    time_to_expiration: float = None,
    risk_free_rate: float = 0.05
):
    """
    Calculate Implied Volatility using MFIV method.
    
    Utility wrapper function for direct MFIV calculation.
    
    Args:
        strikes: List of strike prices
        call_prices: List of call option prices (optional)
        put_prices: List of put option prices (optional)
        underlying_price: Current price of the underlying asset
        time_to_expiration: Time to expiration in years
        risk_free_rate: Annual risk-free rate (default: 0.05)
    
    Returns:
        MFIVResult object containing MFIV value and other metrics
    """
    return calculate_mfiv_simple(
        strikes=strikes,
        call_prices=call_prices,
        put_prices=put_prices,
        underlying_price=underlying_price,
        time_to_expiration=time_to_expiration,
        risk_free_rate=risk_free_rate
    )


def calculate_iv_mfiv_from_options(
    options: list,
    underlying_price: float,
    time_to_expiration: float,
    risk_free_rate: float = 0.05
):
    """
    Calculate Implied Volatility using MFIV method from OptionData objects.
    
    Utility wrapper function for direct MFIV calculation.
    
    Args:
        options: List of OptionData objects
        underlying_price: Current price of the underlying asset
        time_to_expiration: Time to expiration in years
        risk_free_rate: Annual risk-free rate (default: 0.05)
    
    Returns:
        MFIVResult object containing MFIV value and other metrics
    """
    return calculate_mfiv(
        options=options,
        underlying_price=underlying_price,
        time_to_expiration=time_to_expiration,
        risk_free_rate=risk_free_rate
    )
