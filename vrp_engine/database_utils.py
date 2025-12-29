"""
Database utilities for vrp_engine using SQLAlchemy.
Imports shared models from vrp_shared package (single source of truth).
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from contextlib import contextmanager
from typing import Optional, Tuple, List, Dict
from datetime import datetime
import socket
import logging
import pytz

# IST timezone (Indian Standard Time: UTC+5:30)
IST = pytz.timezone('Asia/Kolkata')

logger = logging.getLogger(__name__)

# Import config from vrp_engine (simple import since we're in the same directory)
import config

# Import shared models (single source of truth)
from vrp_shared.models import Credential, Base, Instrument, DailyCandleData, RealizedVolatility30Day, VRPData


def get_db_host():
    """
    Get DB host, auto-switching to localhost if timescaledb doesn't resolve.
    This allows the same code to work both locally and in Docker.
    """
    if config.DB_HOST == "timescaledb":
        try:
            # Try to resolve timescaledb hostname
            socket.gethostbyname("timescaledb")
            return "timescaledb"  # Running in Docker
        except socket.gaierror:
            return "localhost"  # Running locally
    return config.DB_HOST


# Get the appropriate DB host (auto-detect local vs Docker)
effective_db_host = get_db_host()

# Create database connection using vrp_engine config
DATABASE_URL = f"postgresql://{config.DB_USER}:{config.DB_PASSWORD}@{effective_db_host}:{config.DB_PORT}/{config.DB_NAME}"

# Create engine with vrp_engine config
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    echo=False,
)

# Session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@contextmanager
def get_db():
    """
    Context manager for database session.
    
    Usage:
        with get_db() as db:
            # Use db session
            pass
    """
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db_session() -> Session:
    """
    Get a database session.
    
    Usage:
        db = get_db_session()
        try:
            # Use db session
            pass
        finally:
            db.close()
    """
    return SessionLocal()


def get_access_token(broker_name: str) -> Optional[str]:
    """
    Get access token from database for a specific broker using SQLAlchemy.
    
    Args:
        broker_name: Name of the broker (e.g., 'upstox', 'zerodha')
        
    Returns:
        Access token if found, None otherwise
    """
    try:
        with get_db() as db:
            credential = db.query(Credential).filter(
                Credential.broker_name == broker_name
            ).first()
            return credential.access_token if credential else None
    except Exception as e:
        print(f"❌ Error getting access token: {e}")
        return None


def save_access_token(broker_name: str, access_token: str) -> bool:
    """
    Save or update access token in database for a broker using SQLAlchemy.
    
    Args:
        broker_name: Name of the broker (e.g., 'upstox', 'zerodha')
        access_token: Access token to save
        
    Returns:
        True if successful, False otherwise
    """
    try:
        with get_db() as db:
            # Check if credential exists
            credential = db.query(Credential).filter(
                Credential.broker_name == broker_name
            ).first()
            
            if credential:
                # Update existing
                credential.access_token = access_token
                credential.last_updated = datetime.now(IST)
            else:
                # Create new
                credential = Credential(
                    broker_name=broker_name,
                    access_token=access_token
                )
                db.add(credential)
            
            db.commit()
            print(f"   ✅ Saved access token in database for broker: {broker_name}")
            if credential and credential.last_updated:
                print(f"   ✅ Old token replaced with new token in the same row")
            return True
    except Exception as e:
        print(f"   ❌ Error saving access token: {e}")
        import traceback
        traceback.print_exc()
        return False


def save_instruments(instruments_data: List[Dict], data_date: datetime = None) -> Tuple[int, int]:
    """
    Save or update instruments in database.
    
    Deletes all existing instruments and inserts new ones (daily refresh).
    This ensures we always have the latest instrument data.
    
    Args:
        instruments_data: List of normalized instrument dictionaries
        data_date: Date when data was fetched (defaults to now)
        
    Returns:
        Tuple of (inserted_count, deleted_count)
    """
    if data_date is None:
        data_date = datetime.now(IST)
    
    try:
        with get_db() as db:
            # Delete all existing instruments (daily refresh)
            deleted_count = db.query(Instrument).delete()
            print(f"   🗑️  Deleted {deleted_count} existing instruments")
            
            # Insert new instruments
            inserted_count = 0
            for inst_data in instruments_data:
                try:
                    # Ensure data_date is set
                    inst_data["data_date"] = data_date
                    
                    instrument = Instrument(**inst_data)
                    db.add(instrument)
                    inserted_count += 1
                except Exception as e:
                    print(f"   ⚠️  Error inserting instrument {inst_data.get('instrument_key', 'unknown')}: {e}")
                    continue
            
            db.commit()
            print(f"   ✅ Inserted {inserted_count} new instruments")
            return inserted_count, deleted_count
            
    except Exception as e:
        print(f"   ❌ Error saving instruments: {e}")
        import traceback
        traceback.print_exc()
        return 0, 0


def get_instrument_by_key(instrument_key: str) -> Optional[Instrument]:
    """
    Get instrument by instrument_key.
    
    Args:
        instrument_key: Unique instrument identifier
        
    Returns:
        Instrument object if found, None otherwise
    """
    try:
        with get_db() as db:
            instrument = db.query(Instrument).filter(
                Instrument.instrument_key == instrument_key
            ).first()
            return instrument
    except Exception as e:
        print(f"❌ Error getting instrument: {e}")
        return None


def search_instruments(
    exchange: Optional[str] = None,
    instrument_type: Optional[str] = None,
    segment: Optional[str] = None,
    trading_symbol: Optional[str] = None,
    limit: int = 100
) -> List[Instrument]:
    """
    Search instruments by various criteria.
    
    Args:
        exchange: Filter by exchange (NSE, BSE, MCX)
        instrument_type: Filter by instrument type (EQ, FUTSTK, OPTSTK, etc.)
        segment: Filter by segment (NSE_EQ, NSE_FO, etc.)
        trading_symbol: Filter by trading symbol (partial match)
        limit: Maximum number of results
        
    Returns:
        List of Instrument objects
    """
    try:
        with get_db() as db:
            query = db.query(Instrument)
            
            if exchange:
                query = query.filter(Instrument.exchange == exchange)
            if instrument_type:
                query = query.filter(Instrument.instrument_type == instrument_type)
            if segment:
                query = query.filter(Instrument.segment == segment)
            if trading_symbol:
                query = query.filter(Instrument.trading_symbol.ilike(f"%{trading_symbol}%"))
            
            return query.limit(limit).all()
    except Exception as e:
        print(f"❌ Error searching instruments: {e}")
        return []


def save_daily_candle_data(
    instrument_key: str,
    candles: List[Dict],
    instrument_name: Optional[str] = None
) -> int:
    """
    Save daily timeframe candle data to TimescaleDB.
    
    This function specifically saves daily (1 day interval) candle data.
    For other timeframes, use separate functions/tables.
    
    Args:
        instrument_key: Instrument key (e.g., "NSE_EQ|INE002A01018")
        candles: List of candle dictionaries with keys: timestamp, open, high, low, close, volume, open_interest
        instrument_name: Optional instrument name/trading symbol for easier querying
        
    Returns:
        Number of records inserted
    """
    if not candles:
        return 0
    
    try:
        with get_db() as db:
            inserted_count = 0
            skipped_count = 0
            
            for candle in candles:
                try:
                    # Parse timestamp (handle both string and datetime)
                    timestamp = candle.get("timestamp")
                    if isinstance(timestamp, str):
                        # Parse ISO format timestamp
                        # Upstox API returns timestamps in IST (+05:30)
                        timestamp = datetime.fromisoformat(timestamp.replace('Z', '+05:30'))
                        # Ensure it's in IST timezone
                        if timestamp.tzinfo is None:
                            timestamp = IST.localize(timestamp)
                        elif timestamp.tzinfo != IST:
                            timestamp = timestamp.astimezone(IST)
                    
                    # Use insert with ON CONFLICT to handle duplicates
                    from sqlalchemy.dialects.postgresql import insert
                    stmt = insert(DailyCandleData).values(
                        instrument_key=instrument_key,
                        timestamp=timestamp,
                        instrument_name=instrument_name,
                        open=candle.get("open"),
                        high=candle.get("high"),
                        low=candle.get("low"),
                        close=candle.get("close"),
                        volume=candle.get("volume", 0),
                        open_interest=candle.get("open_interest", 0)
                    )
                    stmt = stmt.on_conflict_do_update(
                        index_elements=['instrument_key', 'timestamp'],
                        set_=dict(
                            instrument_name=stmt.excluded.instrument_name,
                            open=stmt.excluded.open,
                            high=stmt.excluded.high,
                            low=stmt.excluded.low,
                            close=stmt.excluded.close,
                            volume=stmt.excluded.volume,
                            open_interest=stmt.excluded.open_interest
                        )
                    )
                    db.execute(stmt)
                    inserted_count += 1
                    
                except Exception as e:
                    logger.warning(f"Error saving daily candle data for {instrument_key} at {candle.get('timestamp')}: {e}")
                    skipped_count += 1
                    continue
            
            db.commit()
            if inserted_count > 0:
                print(f"   ✅ Saved {inserted_count} daily candle records for {instrument_key}")
            if skipped_count > 0:
                print(f"   ⚠️  Skipped {skipped_count} invalid records")
            return inserted_count
            
    except Exception as e:
        print(f"   ❌ Error saving daily candle data: {e}")
        import traceback
        traceback.print_exc()
        return 0


def get_daily_candle_data(
    instrument_key: str,
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
    limit: Optional[int] = None
) -> List[DailyCandleData]:
    """
    Get daily timeframe candle data for an instrument.
    
    Args:
        instrument_key: Instrument key
        from_date: Start date (inclusive)
        to_date: End date (inclusive)
        limit: Maximum number of records to return
        
    Returns:
        List of DailyCandleData objects
    """
    try:
        with get_db() as db:
            query = db.query(DailyCandleData).filter(
                DailyCandleData.instrument_key == instrument_key
            )
            
            if from_date:
                query = query.filter(DailyCandleData.timestamp >= from_date)
            if to_date:
                query = query.filter(DailyCandleData.timestamp <= to_date)
            
            query = query.order_by(DailyCandleData.timestamp.desc())
            
            if limit:
                query = query.limit(limit)
            
            return query.all()
    except Exception as e:
        print(f"❌ Error getting daily candle data: {e}")
        return []


def save_realized_volatility_30day(
    instrument_key: str,
    rv_data: List[Dict],
    instrument_name: Optional[str] = None
) -> int:
    """
    Save 30-day realized volatility data to TimescaleDB.
    
    Args:
        instrument_key: Instrument key (e.g., "NSE_EQ|INE002A01018")
        rv_data: List of RV dictionaries with keys: calculation_date, rv, mean_return, std_return
        instrument_name: Optional name of the instrument
        
    Returns:
        Number of records inserted/updated
    """
    if not rv_data:
        return 0
    
    try:
        with get_db() as db:
            inserted_count = 0
            skipped_count = 0
            
            for rv in rv_data:
                try:
                    calculation_date = rv.get("calculation_date")
                    if isinstance(calculation_date, str):
                        calculation_date = datetime.fromisoformat(calculation_date.replace('Z', '+05:30'))
                    if calculation_date.tzinfo is None:
                        calculation_date = IST.localize(calculation_date)
                    elif calculation_date.tzinfo != IST:
                        calculation_date = calculation_date.astimezone(IST)
                    
                    # Use insert with ON CONFLICT to handle duplicates
                    from sqlalchemy.dialects.postgresql import insert
                    stmt = insert(RealizedVolatility30Day).values(
                        instrument_key=instrument_key,
                        calculation_date=calculation_date,
                        instrument_name=instrument_name,
                        realized_volatility=rv.get("rv"),
                        mean_return=rv.get("mean_return"),
                        std_return=rv.get("std_return")
                    )
                    stmt = stmt.on_conflict_do_update(
                        index_elements=['instrument_key', 'calculation_date'],
                        set_=dict(
                            instrument_name=stmt.excluded.instrument_name,
                            realized_volatility=stmt.excluded.realized_volatility,
                            mean_return=stmt.excluded.mean_return,
                            std_return=stmt.excluded.std_return
                        )
                    )
                    db.execute(stmt)
                    inserted_count += 1
                    
                except Exception as e:
                    logger.warning(f"Error saving RV data for {instrument_key} at {rv.get('calculation_date')}: {e}")
                    skipped_count += 1
                    continue
            
            db.commit()
            logger.info(f"   ✅ Inserted {inserted_count} RV records for {instrument_key} (skipped {skipped_count})")
            return inserted_count
            
    except Exception as e:
        logger.error(f"   ❌ Error saving RV data: {e}")
        import traceback
        traceback.print_exc()
        return 0


def get_realized_volatility_30day(
    instrument_key: str,
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
    limit: Optional[int] = None
) -> List[RealizedVolatility30Day]:
    """
    Get 30-day realized volatility data for an instrument.
    
    Args:
        instrument_key: Instrument key
        from_date: Start date (inclusive)
        to_date: End date (inclusive)
        limit: Maximum number of records to return
        
    Returns:
        List of RealizedVolatility30Day objects
    """
    try:
        with get_db() as db:
            query = db.query(RealizedVolatility30Day).filter(
                RealizedVolatility30Day.instrument_key == instrument_key
            )
            
            if from_date:
                query = query.filter(RealizedVolatility30Day.calculation_date >= from_date)
            if to_date:
                query = query.filter(RealizedVolatility30Day.calculation_date <= to_date)
            
            query = query.order_by(RealizedVolatility30Day.calculation_date.desc())
            
            if limit:
                query = query.limit(limit)
            
            return query.all()
    except Exception as e:
        logger.error(f"❌ Error getting RV data: {e}")
        return []


def save_vrp_data(
    underlying_symbol: str,
    calculation_datetime: datetime,
    iv: float,
    rv: float,
    vrp_ratio: Optional[float],
    vrp_difference: Optional[float],
    rv_percentile: Optional[float],
    rv_30day_avg: Optional[float] = None,
    rv_30day_min: Optional[float] = None,
    rv_30day_max: Optional[float] = None,
    instrument_key: Optional[str] = None
) -> bool:
    """
    Save VRP data to TimescaleDB.
    
    Args:
        underlying_symbol: Symbol name (e.g., "RELIANCE", "Nifty 50")
        calculation_datetime: Datetime when VRP calculation was performed
        iv: Implied Volatility (as decimal)
        rv: Realized Volatility (as decimal)
        vrp_ratio: IV / RV ratio
        vrp_difference: IV - RV difference
        rv_percentile: RV percentile (0.0 to 1.0)
        rv_30day_avg: Average RV over last 30 days
        rv_30day_min: Minimum RV over last 30 days
        rv_30day_max: Maximum RV over last 30 days
        instrument_key: Optional instrument key for reference
        
    Returns:
        True if successful, False otherwise
    """
    try:
        # Ensure calculation_datetime is in IST timezone
        if calculation_datetime.tzinfo is None:
            calculation_datetime = IST.localize(calculation_datetime)
        elif calculation_datetime.tzinfo != IST:
            calculation_datetime = calculation_datetime.astimezone(IST)
        
        # Store the actual datetime (not start of day) so each calculation is unique
        # This allows tracking multiple calculations per day if task runs multiple times
        
        with get_db() as db:
            # Insert VRP data with actual calculation datetime
            # Since datetime includes time, each calculation will be unique
            vrp_record = VRPData(
                underlying_symbol=underlying_symbol,
                calculation_datetime=calculation_datetime,  # Actual datetime when calculation was done
                instrument_key=instrument_key,
                implied_volatility=iv,
                realized_volatility=rv,
                vrp_ratio=vrp_ratio,
                vrp_difference=vrp_difference,
                rv_percentile=rv_percentile,
                rv_30day_avg=rv_30day_avg,
                rv_30day_min=rv_30day_min,
                rv_30day_max=rv_30day_max
            )
            db.add(vrp_record)
            db.commit()
            logger.info(f"   ✅ Saved VRP data for {underlying_symbol} at {calculation_datetime.strftime('%Y-%m-%d %H:%M:%S IST')}")
            return True
            
    except Exception as e:
        logger.error(f"   ❌ Error saving VRP data: {e}")
        import traceback
        traceback.print_exc()
        return False


__all__ = [
    'get_access_token', 
    'save_access_token', 
    'get_db_session', 
    'Credential', 
    'Instrument',
    'DailyCandleData',
    'RealizedVolatility30Day',
    'VRPData',
    'get_db',
    'save_instruments',
    'get_instrument_by_key',
    'search_instruments',
    'save_daily_candle_data',
    'get_daily_candle_data',
    'save_realized_volatility_30day',
    'get_realized_volatility_30day',
    'save_vrp_data'
]

