"""
Volatility Risk Premium (VRP) Calculator

VRP = Implied Volatility (IV) - Realized Volatility (RV)

This module calculates VRP for stocks using:
- Implied Volatility: From options using MFIV method
- Realized Volatility: From historical price returns
"""
import numpy as np
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from connectors.base import BaseConnector
from mfiv import calculate_mfiv
from models.schemas import OptionData, MFIVResult


class VRPCalculator:
    """Calculate Volatility Risk Premium for assets"""
    
    def __init__(self, connector: BaseConnector, risk_free_rate: float = 0.05):
        """
        Initialize VRP Calculator.
        
        Args:
            connector: API connector instance (Upstox, etc.)
            risk_free_rate: Annual risk-free rate (default: 0.05 for 5%)
        """
        self.connector = connector
        self.risk_free_rate = risk_free_rate
    
    def calculate_realized_volatility(
        self,
        symbol: str,
        lookback_days: int = 30,
        annualize: bool = True
    ) -> float:
        """
        Calculate realized volatility from historical returns.
        
        Args:
            symbol: Symbol/ticker of the asset
            lookback_days: Number of days to look back for calculation
            annualize: Whether to annualize the volatility
            
        Returns:
            Realized volatility (annualized if annualize=True)
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(days=lookback_days)
        
        historical_data = self.connector.get_historical_data(
            symbol=symbol,
            start_date=start_date,
            end_date=end_date,
            interval="1day"
        )
        
        if len(historical_data) < 2:
            raise ValueError(f"Insufficient historical data for {symbol}")
        
        # Calculate daily returns
        closes = [d['close'] for d in historical_data]
        returns = np.diff(np.log(closes))
        
        # Calculate standard deviation of returns
        realized_vol = np.std(returns)
        
        # Annualize if requested (multiply by sqrt of trading days per year)
        if annualize:
            trading_days_per_year = 252
            realized_vol = realized_vol * np.sqrt(trading_days_per_year)
        
        return float(realized_vol)
    
    def calculate_implied_volatility(
        self,
        symbol: str,
        expiry_date: Optional[datetime] = None
    ) -> Optional[MFIVResult]:
        """
        Calculate implied volatility using MFIV method from option chain.
        
        Args:
            symbol: Symbol/ticker of the underlying
            expiry_date: Optional expiry date to filter options
            
        Returns:
            MFIVResult containing implied volatility, or None if calculation fails
        """
        try:
            # Get underlying price
            underlying_price = self.connector.get_underlying_price(symbol)
            print(f"Underlying price: {underlying_price}")
            # Get option chain
            option_chain = self.connector.get_option_chain(symbol, expiry_date)
            print(f"Option chain: {option_chain}")
            if not option_chain:
                print(f"No option chain data available for {symbol}")
                return None
            
            # Convert to OptionData objects
            options = self.connector.convert_to_option_data(
                option_chain=option_chain,
                underlying_price=underlying_price,
                risk_free_rate=self.risk_free_rate
            )
            
            if not options:
                print(f"No valid options found for {symbol}")
                return None
            
            # Group options by expiry and calculate MFIV for nearest expiry
            # (or specified expiry)
            expiry_groups = {}
            for opt in options:
                expiry = opt.time_to_expiration
                if expiry not in expiry_groups:
                    expiry_groups[expiry] = []
                expiry_groups[expiry].append(opt)
            
            # Use nearest expiry (smallest time_to_expiration > 0)
            valid_expiries = [e for e in expiry_groups.keys() if e > 0]
            if not valid_expiries:
                print(f"No valid expiries found for {symbol}")
                return None
            
            nearest_expiry = min(valid_expiries)
            options_for_expiry = expiry_groups[nearest_expiry]
            
            # Calculate MFIV
            mfiv_result = calculate_mfiv(
                options=options_for_expiry,
                underlying_price=underlying_price,
                time_to_expiration=nearest_expiry,
                risk_free_rate=self.risk_free_rate
            )
            
            return mfiv_result
            
        except Exception as e:
            print(f"Error calculating IV for {symbol}: {e}")
            return None
    
    def calculate_vrp(
        self,
        symbol: str,
        lookback_days: int = 30,
        expiry_date: Optional[datetime] = None
    ) -> Optional[Dict]:
        """
        Calculate Volatility Risk Premium (VRP) for a symbol.
        
        VRP = Implied Volatility - Realized Volatility
        
        Args:
            symbol: Symbol/ticker of the asset
            lookback_days: Days to look back for realized volatility
            expiry_date: Optional expiry date for options
            
        Returns:
            Dictionary with VRP metrics:
            - symbol: str
            - implied_volatility: float
            - realized_volatility: float
            - vrp: float (IV - RV)
            - vrp_percentage: float (VRP as percentage of IV)
            - calculation_timestamp: datetime
        """
        try:
            # Calculate Implied Volatility
            iv_result = self.calculate_implied_volatility(symbol, expiry_date)
            if iv_result is None:
                return None
            
            # Calculate Realized Volatility
            rv = self.calculate_realized_volatility(symbol, lookback_days)
            
            # Calculate VRP
            iv = iv_result.mfiv
            vrp = iv - rv
            vrp_percentage = (vrp / iv * 100) if iv > 0 else 0
            
            return {
                'symbol': symbol,
                'implied_volatility': iv,
                'realized_volatility': rv,
                'vrp': vrp,
                'vrp_percentage': vrp_percentage,
                'iv_variance_swap_rate': iv_result.variance_swap_rate,
                'underlying_price': iv_result.underlying_price,
                'time_to_expiration': iv_result.time_to_expiration,
                'calculation_timestamp': datetime.now().isoformat()
            }
            
        except Exception as e:
            print(f"Error calculating VRP for {symbol}: {e}")
            return None
    
    def calculate_vrp_batch(
        self,
        symbols: List[str],
        lookback_days: int = 30
    ) -> List[Dict]:
        """
        Calculate VRP for multiple symbols.
        
        Args:
            symbols: List of symbols/tickers
            lookback_days: Days to look back for realized volatility
            
        Returns:
            List of VRP result dictionaries
        """
        results = []
        for symbol in symbols:
            print(f"Calculating VRP for {symbol}...")
            vrp_result = self.calculate_vrp(symbol, lookback_days)
            if vrp_result:
                results.append(vrp_result)
        return results

