"""
Abstract base class for API connectors.
This allows easy switching between different data providers (Upstox, etc.)
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from models.schemas import OptionData


class BaseConnector(ABC):
    """Abstract base class for all API connectors"""
    
    @abstractmethod
    def connect(self) -> bool:
        """
        Establish connection to the API.
        Returns True if successful, False otherwise.
        """
        pass
    
    @abstractmethod
    def get_underlying_price(self, symbol: str) -> float:
        """
        Get current price of the underlying asset.
        
        Args:
            symbol: Symbol/ticker of the asset
            
        Returns:
            Current price of the asset
        """
        pass
    
    @abstractmethod
    def get_option_chain(
        self, 
        symbol: str, 
        expiry_date: Optional[datetime] = None
    ) -> List[Dict]:
        """
        Get option chain for a symbol.
        
        Args:
            symbol: Symbol/ticker of the underlying
            expiry_date: Optional expiry date to filter options
            
        Returns:
            List of option data dictionaries with keys:
            - strike: float
            - expiry: datetime
            - option_type: "call" or "put"
            - last_price: float
            - bid: float
            - ask: float
            - volume: int
            - open_interest: int
        """
        pass
    
    @abstractmethod
    def get_historical_data(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
        interval: str = "1day"
    ) -> List[Dict]:
        """
        Get historical price data.
        
        Args:
            symbol: Symbol/ticker
            start_date: Start date for historical data
            end_date: End date for historical data
            interval: Data interval (e.g., "1day", "1hour", "5min")
            
        Returns:
            List of dictionaries with keys:
            - date: datetime
            - open: float
            - high: float
            - low: float
            - close: float
            - volume: int
        """
        pass
    
    @abstractmethod
    def get_instruments(self) -> List[Dict]:
        """
        Get list of all available instruments.
        
        Returns:
            List of instrument dictionaries with keys:
            - symbol: str
            - name: str
            - exchange: str
            - instrument_type: str
        """
        pass
    
    def convert_to_option_data(
        self,
        option_chain: List[Dict],
        underlying_price: float,
        risk_free_rate: float = 0.05
    ) -> List[OptionData]:
        """
        Convert raw option chain data to OptionData objects.
        This is a helper method that can be overridden for provider-specific formats.
        
        Args:
            option_chain: Raw option chain from get_option_chain()
            underlying_price: Current underlying price
            risk_free_rate: Risk-free rate for calculations
            
        Returns:
            List of OptionData objects
        """
        options = []
        current_date = datetime.now()
        
        for opt in option_chain:
            expiry = opt.get('expiry')
            if isinstance(expiry, str):
                expiry = datetime.fromisoformat(expiry)
            
            time_to_expiry = (expiry - current_date).total_seconds() / (365.25 * 24 * 3600)
            
            # Get call and put prices (now both are in the same dict)
            call_price = opt.get('call_price')
            put_price = opt.get('put_price')
            
            # Use mid of bid/ask if last_price not available
            if call_price is None:
                call_bid = opt.get('call_bid', 0)
                call_ask = opt.get('call_ask', 0)
                if call_bid > 0 and call_ask > 0:
                    call_price = (call_bid + call_ask) / 2
            
            if put_price is None:
                put_bid = opt.get('put_bid', 0)
                put_ask = opt.get('put_ask', 0)
                if put_bid > 0 and put_ask > 0:
                    put_price = (put_bid + put_ask) / 2
            
            # Skip if no prices available
            if (call_price is None or call_price <= 0) and (put_price is None or put_price <= 0):
                continue
            
            # Determine option type for backward compatibility
            option_type = 'call' if call_price and call_price > 0 else 'put'
            
            option_data = OptionData(
                strike=float(opt['strike']),
                call_price=call_price if call_price and call_price > 0 else None,
                put_price=put_price if put_price and put_price > 0 else None,
                option_type=option_type,
                underlying_price=underlying_price,
                time_to_expiration=max(time_to_expiry, 0.001),  # Minimum 1 day
                risk_free_rate=risk_free_rate
            )
            options.append(option_data)
        
        return options

