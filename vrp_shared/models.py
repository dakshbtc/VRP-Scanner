"""
Shared database models for vrp_scanner services.

This module contains SQLAlchemy models that are used by both
vrp_backend and vrp_engine services to ensure consistency.
"""
from sqlalchemy import Column, String, Text, DateTime, Numeric, Integer, BigInteger, PrimaryKeyConstraint, Index
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime
import pytz

# Base class for all models
Base = declarative_base()

# IST timezone (Indian Standard Time: UTC+5:30)
IST = pytz.timezone('Asia/Kolkata')


def ist_now():
    """Get current IST (Indian Standard Time) datetime with timezone awareness."""
    return datetime.now(IST)

# Keep utc_now for backward compatibility, but it now returns IST
def utc_now():
    """Get current IST datetime with timezone awareness.
    
    Note: Despite the name, this returns IST timezone for consistency
    with Indian market operations. Use ist_now() for clarity.
    """
    return ist_now()


class Credential(Base):
    """
    Model for storing broker access tokens.
    
    This model is shared between backend and engine services
    to ensure they work with the same database schema.
    """
    __tablename__ = "credential"
    
    broker_name = Column(String(100), primary_key=True)
    access_token = Column(Text, nullable=False)
    last_updated = Column(DateTime, default=utc_now, onupdate=utc_now)
    
    def __repr__(self):
        return f"<Credential(broker_name='{self.broker_name}', last_updated='{self.last_updated}')>"


class Instrument(Base):
    """
    Model for storing Upstox NSE instrument data.
    
    Stores instrument information fetched from Upstox Instruments API.
    Supports EQ, FUT, CE/PE (Options), and INDEX instrument types.
    Data is refreshed daily at 6:15 AM IST.
    """
    __tablename__ = "instrument"
    
    # Primary key: instrument_key is unique identifier
    instrument_key = Column(String(200), primary_key=True)
    
    # Basic instrument information
    segment = Column(String(50), nullable=False, index=True)
    name = Column(Text, nullable=False)
    exchange = Column(String(10), nullable=False, index=True)
    isin = Column(String(20), index=True)
    instrument_type = Column(String(20), nullable=False, index=True)
    
    # Trading details
    lot_size = Column(Integer)
    freeze_quantity = Column(Numeric(15, 2))
    exchange_token = Column(String(50), index=True)
    tick_size = Column(Numeric(15, 4))
    trading_symbol = Column(String(100), nullable=False, index=True)
    short_name = Column(String(100))
    security_type = Column(String(50))
    
    # Derivative-specific fields (for FUT, CE, PE)
    expiry = Column(DateTime(timezone=True), index=True)  # Expiry date for derivatives
    underlying_symbol = Column(String(100), index=True)  # Underlying symbol (e.g., "RELIANCE")
    underlying_key = Column(String(200))  # Underlying instrument key
    strike_price = Column(Numeric(15, 4), index=True)  # Strike price for options
    weekly = Column(String(10))  # Whether it's a weekly contract (stored as string: "true"/"false" or None)
    minimum_lot = Column(Integer)  # Minimum lot size
    underlying_type = Column(String(50))  # Type of underlying (e.g., "EQUITY")
    
    # Metadata
    last_updated = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    data_date = Column(DateTime(timezone=True), nullable=False, index=True)  # Date when data was fetched
    
    def __repr__(self):
        return f"<Instrument(instrument_key='{self.instrument_key}', trading_symbol='{self.trading_symbol}', exchange='{self.exchange}', type='{self.instrument_type}')>"


class DailyCandleData(Base):
    """
    Model for storing daily timeframe OHLCV candle data from Upstox API V3.
    
    This table specifically stores daily (1 day interval) candle data.
    For other timeframes (minutes, hours, weeks, months), use separate tables.
    
    Optimized for TimescaleDB with:
    - Hypertable partitioning by timestamp for efficient time-series queries
    - Composite primary key (instrument_key, timestamp) for uniqueness
    - Indexes on instrument_key and timestamp for fast lookups
    - Supports compression for older data
    
    Data structure matches Upstox Historical Candle Data API V3 response:
    [timestamp, open, high, low, close, volume, open_interest]
    """
    __tablename__ = "daily_candle_data"
    
    # Composite primary key: instrument_key + timestamp (required for TimescaleDB hypertables)
    instrument_key = Column(String(200), nullable=False, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, primary_key=True, index=True)
    
    # Instrument information
    instrument_name = Column(String(200), index=True)  # Trading symbol/name for easier querying
    
    # OHLCV data
    open = Column(Numeric(15, 4), nullable=False)
    high = Column(Numeric(15, 4), nullable=False)
    low = Column(Numeric(15, 4), nullable=False)
    close = Column(Numeric(15, 4), nullable=False)
    volume = Column(BigInteger, nullable=False)  # Can be very large
    open_interest = Column(BigInteger, default=0)  # For derivatives, 0 for equities
    
    # Metadata
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    
    # Composite index for efficient queries by instrument and time range
    __table_args__ = (
        PrimaryKeyConstraint('instrument_key', 'timestamp'),
        Index('idx_daily_candle_instrument_timestamp', 'instrument_key', 'timestamp'),
        Index('idx_daily_candle_timestamp', 'timestamp'),  # For time-based queries
    )
    
    def __repr__(self):
        return f"<DailyCandleData(instrument_key='{self.instrument_key}', timestamp='{self.timestamp}', close={self.close})>"


class RealizedVolatility30Day(Base):
    """
    Model for storing 30-day realized volatility (RV) data for instruments.
    
    Realized volatility is calculated as the annualized standard deviation of daily log returns
    over a rolling 30-day window. This metric is useful for options pricing and risk management.
    
    Optimized for TimescaleDB with:
    - Hypertable partitioning by calculation_date for efficient time-series queries
    - Composite primary key (instrument_key, calculation_date) for uniqueness
    - Indexes on instrument_key and calculation_date for fast lookups
    - Supports compression for older data
    
    Calculation method:
    - Daily returns: r_t = ln(P_t / P_{t-1})
    - Rolling 30-day standard deviation of returns
    - Annualized: RV = std * sqrt(252) (252 trading days per year)
    """
    __tablename__ = "realized_volatility_30day"
    
    # Composite primary key: instrument_key + calculation_date (required for TimescaleDB hypertables)
    # Note: calculation_date is the ending date of the 30-day window (the date the RV represents),
    # not the date when the calculation was performed. This allows proper time-series analysis.
    instrument_key = Column(String(200), nullable=False, primary_key=True, index=True)
    calculation_date = Column(DateTime(timezone=True), nullable=False, primary_key=True, index=True)
    
    # Instrument information
    instrument_name = Column(String(200), index=True)  # Trading symbol/name for easier querying
    
    # Volatility metrics
    realized_volatility = Column(Numeric(15, 6), nullable=False)  # Annualized 30-day RV (as decimal, e.g., 0.25 = 25%)
    
    # Additional metrics for analysis
    mean_return = Column(Numeric(15, 6))  # Mean daily return over 30-day window
    std_return = Column(Numeric(15, 6))  # Standard deviation of daily returns (before annualization)
    
    # Metadata
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    
    # Composite index for efficient queries by instrument and time range
    __table_args__ = (
        PrimaryKeyConstraint('instrument_key', 'calculation_date'),
        Index('idx_rv30_instrument_date', 'instrument_key', 'calculation_date'),
        Index('idx_rv30_date', 'calculation_date'),  # For time-based queries
    )
    
    def __repr__(self):
        return f"<RealizedVolatility30Day(instrument_key='{self.instrument_key}', date='{self.calculation_date}', rv={self.realized_volatility})>"


class VRPData(Base):
    """
    Model for storing Volatility Risk Premium (VRP) data.
    
    VRP = IV - RV (Implied Volatility - Realized Volatility)
    
    This table stores daily VRP calculations including:
    - IV (30-day ATM Implied Volatility from options)
    - RV (30-day Realized Volatility from historical prices)
    - VRP ratio (IV / RV)
    - VRP difference (IV - RV)
    - RV percentile (current RV vs historical RV distribution)
    
    Optimized for TimescaleDB with:
    - Hypertable partitioning by calculation_datetime for efficient time-series queries
    - Composite primary key (underlying_symbol, calculation_datetime) for uniqueness
    - Indexes on underlying_symbol and calculation_datetime for fast lookups
    - Supports compression for older data
    """
    __tablename__ = "vrp_data"
    
    # Composite primary key: underlying_symbol + calculation_datetime (required for TimescaleDB hypertables)
    # Note: calculation_datetime stores the actual datetime when calculation was performed
    # This makes each calculation unique even if task runs multiple times per day
    underlying_symbol = Column(String(100), nullable=False, primary_key=True, index=True)
    calculation_datetime = Column(DateTime(timezone=True), nullable=False, primary_key=True, index=True)  # Actual datetime when VRP was calculated
    
    # Instrument information
    instrument_key = Column(String(200), index=True)  # Instrument key for reference
    
    # Volatility metrics
    implied_volatility = Column(Numeric(15, 6), nullable=False)  # 30-day ATM IV (as decimal, e.g., 0.25 = 25%)
    realized_volatility = Column(Numeric(15, 6), nullable=False)  # 30-day RV (as decimal, e.g., 0.20 = 20%)
    
    # VRP metrics
    vrp_ratio = Column(Numeric(15, 6))  # IV / RV ratio (e.g., 1.25 = IV is 25% higher than RV)
    vrp_difference = Column(Numeric(15, 6))  # IV - RV (as decimal, e.g., 0.05 = 5% difference)
    
    # RV percentile: Where current RV stands in historical distribution
    # e.g., 0.75 means current RV is higher than 75% of historical RV values
    rv_percentile = Column(Numeric(15, 6))  # Percentile as decimal (0.0 to 1.0)
    
    # Additional context
    rv_30day_avg = Column(Numeric(15, 6))  # Average RV over last 30 days
    rv_30day_min = Column(Numeric(15, 6))  # Minimum RV over last 30 days
    rv_30day_max = Column(Numeric(15, 6))  # Maximum RV over last 30 days
    
    # Metadata
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    
    # Composite index for efficient queries by symbol and time range
    __table_args__ = (
        PrimaryKeyConstraint('underlying_symbol', 'calculation_datetime'),
        Index('idx_vrp_symbol_datetime', 'underlying_symbol', 'calculation_datetime'),
        Index('idx_vrp_datetime', 'calculation_datetime'),  # For time-based queries
    )
    
    def __repr__(self):
        return f"<VRPData(symbol='{self.underlying_symbol}', calculation_datetime='{self.calculation_datetime}', vrp_diff={self.vrp_difference}, rv_pctile={self.rv_percentile})>"

