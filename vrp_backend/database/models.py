"""
SQLAlchemy ORM models for all database tables.
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, Date, Numeric, BigInteger, CheckConstraint, PrimaryKeyConstraint
from datetime import datetime, timezone

# Import shared models (single source of truth)
from vrp_shared.models import Credential, Instrument, DailyCandleData, Base, utc_now

# Re-export for backward compatibility
__all__ = ['Credential', 'Instrument', 'DailyCandleData', 'Base', 'utc_now']

# For PostgreSQL TIMESTAMPTZ, use DateTime with timezone=True in SQLAlchemy 2.0
# This will be converted to TIMESTAMPTZ in PostgreSQL
TIMESTAMPTZ = DateTime(timezone=True)

# Note: Credential model is now imported from vrp_shared.models
# This ensures both backend and engine use the same model definition


# class VRPData(Base):
#     """Model for VRP (Volatility Risk Premium) calculation results."""
#     __tablename__ = "vrp_data"
    
#     id = Column(Integer, autoincrement=True)
#     symbol = Column(String(50), nullable=False)
#     timestamp = Column(TIMESTAMPTZ, nullable=False)
#     underlying_price = Column(Numeric(15, 4))
#     implied_volatility = Column(Numeric(10, 6))
#     realized_volatility = Column(Numeric(10, 6))
#     vrp = Column(Numeric(10, 6))
#     mfiv = Column(Numeric(10, 6))
#     lookback_days = Column(Integer)
#     created_at = Column(TIMESTAMPTZ, default=utc_now)
    
#     # Composite primary key for TimescaleDB
#     __table_args__ = (
#         PrimaryKeyConstraint('id', 'timestamp'),
#     )
    
#     def __repr__(self):
#         return f"<VRPData(symbol='{self.symbol}', timestamp='{self.timestamp}', vrp={self.vrp})>"


# class OptionChainData(Base):
#     """Model for option chain data snapshots."""
#     __tablename__ = "option_chain_data"
    
#     id = Column(Integer, autoincrement=True)
#     symbol = Column(String(50), nullable=False)
#     timestamp = Column(TIMESTAMPTZ, nullable=False)
#     expiry_date = Column(Date, nullable=False)
#     strike_price = Column(Numeric(15, 4), nullable=False)
#     option_type = Column(String(2), nullable=False)
#     premium = Column(Numeric(15, 4))
#     bid_price = Column(Numeric(15, 4))
#     ask_price = Column(Numeric(15, 4))
#     volume = Column(BigInteger)
#     open_interest = Column(BigInteger)
#     implied_volatility = Column(Numeric(10, 6))
#     delta = Column(Numeric(10, 6))
#     gamma = Column(Numeric(10, 6))
#     theta = Column(Numeric(10, 6))
#     vega = Column(Numeric(10, 6))
#     created_at = Column(TIMESTAMPTZ, default=utc_now)
    
#     # Composite primary key for TimescaleDB and check constraint for option_type
#     __table_args__ = (
#         PrimaryKeyConstraint('id', 'timestamp'),
#         CheckConstraint("option_type IN ('CE', 'PE')", name="check_option_type"),
#     )
    
#     def __repr__(self):
#         return f"<OptionChainData(symbol='{self.symbol}', expiry='{self.expiry_date}', strike={self.strike_price}, type='{self.option_type}')>"


# class SchemaMigration(Base):
#     """Model for tracking database migrations."""
#     __tablename__ = "schema_migrations"
    
#     version = Column(Integer, primary_key=True)
#     applied_at = Column(DateTime, default=utc_now)
#     description = Column(Text)
    
#     def __repr__(self):
#         return f"<SchemaMigration(version={self.version}, applied_at='{self.applied_at}')>"

