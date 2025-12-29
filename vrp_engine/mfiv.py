"""
Model-Free Implied Volatility (MFIV) Calculation

Based on VIX methodology:
- Britten-Jones & Neuberger (2000)
- CBOE VIX White Paper
"""
import numpy as np
from typing import List
from datetime import datetime
from models.schemas import OptionData, MFIVResult


def calculate_mfiv(
    options: List[OptionData],
    underlying_price: float,
    time_to_expiration: float,
    risk_free_rate: float = 0.05
) -> MFIVResult:
    """
    Calculate Model-Free Implied Volatility using VIX methodology.
    
    Formula:
    σ² = (2/T) × e^(rT) × Σ[(ΔK/K²) × Price(K)] - (1/T) × (F/K₀ - 1)²
    
    Where:
    - Uses OTM puts below forward price
    - Uses OTM calls above forward price
    - Uses average at ATM
    """
    if not options:
        raise ValueError("No options provided")
    
    if time_to_expiration <= 0:
        raise ValueError("Time to expiration must be positive")
    
    if underlying_price <= 0:
        raise ValueError("Underlying price must be positive")
    
    # Calculate forward price: F = S × e^(rT)
    forward_price = underlying_price * np.exp(risk_free_rate * time_to_expiration)
    
    # Build OTM option list: (strike, price)
    # Use small tolerance (0.1%) for ATM detection since exact equality is rare
    tolerance = forward_price * 0.001
    otm_options = []
    
    for opt in sorted(options, key=lambda x: x.strike):
        strike = opt.strike
        
        if strike <= 0:
            continue
        
        # Check if strike is within tolerance of forward (ATM)
        is_atm = abs(strike - forward_price) <= tolerance
        
        if is_atm:
            # ATM: average of call and put
            if opt.call_price and opt.put_price and opt.call_price > 0 and opt.put_price > 0:
                avg_price = (opt.call_price + opt.put_price) / 2
                otm_options.append((strike, avg_price))
            elif opt.call_price and opt.call_price > 0:
                otm_options.append((strike, opt.call_price))
            elif opt.put_price and opt.put_price > 0:
                otm_options.append((strike, opt.put_price))
        
        elif strike < forward_price:
            # Below forward: use OTM put
            price = opt.put_price
            if price and price > 0:
                otm_options.append((strike, price))
        
        else:  # strike > forward_price
            # Above forward: use OTM call
            price = opt.call_price
            if price and price > 0:
                otm_options.append((strike, price))
    
    if len(otm_options) < 2:
        raise ValueError(f"Need at least 2 OTM options for MFIV, got {len(otm_options)}")
    
    # Sort by strike
    otm_options.sort(key=lambda x: x[0])
    
    # Calculate variance sum: Σ[(ΔK/K²) × Price(K)]
    variance_sum = 0.0
    discount_factor = np.exp(risk_free_rate * time_to_expiration)
    
    for i, (strike, price) in enumerate(otm_options):
        # Calculate ΔK (strike spacing)
        if i == 0:
            # First strike: forward difference
            dk = otm_options[i + 1][0] - strike
        elif i == len(otm_options) - 1:
            # Last strike: backward difference
            dk = strike - otm_options[i - 1][0]
        else:
            # Middle strikes: central difference
            dk = (otm_options[i + 1][0] - otm_options[i - 1][0]) / 2
        
        # Contribution: (ΔK / K²) × Price
        contribution = (dk / (strike ** 2)) * price
        variance_sum += contribution
    
    # Find K₀ (strike at or below forward, using same tolerance)
    strikes_below = [k for k, _ in otm_options if k <= forward_price + tolerance]
    k0 = max(strikes_below) if strikes_below else otm_options[0][0]
    
    # Calculate variance using the formula:
    # σ² = (2/T) × e^(rT) × Σ[...] - (1/T) × (F/K₀ - 1)²
    variance = (2 / time_to_expiration) * discount_factor * variance_sum
    adjustment = (1 / time_to_expiration) * ((forward_price / k0 - 1) ** 2)
    variance -= adjustment
    
    # Ensure non-negative variance
    variance = max(variance, 0)
    
    # MFIV = √(variance)
    mfiv = np.sqrt(variance)
    
    return MFIVResult(
        mfiv=mfiv,
        variance_swap_rate=variance,
        calculation_timestamp=datetime.now(),
        underlying_price=underlying_price,
        time_to_expiration=time_to_expiration,
        num_options_used=len(otm_options)
    )


def calculate_mfiv_simple(
    strikes: List[float],
    call_prices: List[float] = None,
    put_prices: List[float] = None,
    underlying_price: float = None,
    time_to_expiration: float = None,
    risk_free_rate: float = 0.05
) -> MFIVResult:
    """
    Simplified interface for MFIV calculation.
    """
    if underlying_price is None or time_to_expiration is None:
        raise ValueError("underlying_price and time_to_expiration are required")
    
    if not strikes:
        raise ValueError("At least one strike is required")
    
    call_prices = call_prices or [None] * len(strikes)
    put_prices = put_prices or [None] * len(strikes)
    
    options = []
    for i, strike in enumerate(strikes):
        call_p = call_prices[i] if i < len(call_prices) else None
        put_p = put_prices[i] if i < len(put_prices) else None
        
        if (call_p and call_p > 0) or (put_p and put_p > 0):
            options.append(OptionData(
                strike=strike,
                call_price=call_p if call_p and call_p > 0 else None,
                put_price=put_p if put_p and put_p > 0 else None,
                option_type='both',
                underlying_price=underlying_price,
                time_to_expiration=time_to_expiration,
                risk_free_rate=risk_free_rate
            ))
    
    return calculate_mfiv(options, underlying_price, time_to_expiration, risk_free_rate)


def calculate_mfiv_from_dict(
    option_prices: List[dict],
    underlying_price: float,
    time_to_expiration: float,
    risk_free_rate: float = 0.05
) -> MFIVResult:
    """
    Calculate MFIV from list of dictionaries.
    
    Expected format:
    {"strike": float, "call_price": float, "put_price": float}
    """
    options = [
        OptionData(
            strike=opt["strike"],
            call_price=opt.get("call_price"),
            put_price=opt.get("put_price"),
            option_type='both',
            underlying_price=underlying_price,
            time_to_expiration=time_to_expiration,
            risk_free_rate=risk_free_rate
        )
        for opt in option_prices
        if opt.get("call_price") or opt.get("put_price")
    ]
    
    return calculate_mfiv(options, underlying_price, time_to_expiration, risk_free_rate)
