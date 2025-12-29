from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime


class OptionData(BaseModel):
    """Option data for MFIV calculation"""
    strike: float
    call_price: Optional[float] = None
    put_price: Optional[float] = None
    option_type: str = "both"  # "call", "put", or "both"
    underlying_price: float
    time_to_expiration: float  # in years
    risk_free_rate: float  # annual risk-free rate (e.g., 0.05 for 5%)


class MFIVResult(BaseModel):
    """Result of MFIV calculation"""
    mfiv: float  # Model-Free Implied Volatility (annualized)
    variance_swap_rate: float  # Variance swap rate
    calculation_timestamp: datetime
    underlying_price: float
    time_to_expiration: float
    num_options_used: int

