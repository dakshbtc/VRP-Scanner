"""
Database utility functions using SQLAlchemy.
"""
from sqlalchemy.orm import Session
from typing import Optional
from contextlib import contextmanager
from datetime import datetime
import pytz
from .connection import get_db_session, engine
from vrp_shared.models import Credential, Base
from config import DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

# IST timezone (Indian Standard Time: UTC+5:30)
IST = pytz.timezone('Asia/Kolkata')


def ensure_database_exists():
    """
    Ensure the database exists, create if it doesn't.
    Uses psycopg2 for database creation (before SQLAlchemy can connect).
    """
    try:
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            dbname="postgres",  # Connect to default postgres database
            user=DB_USER,
            password=DB_PASSWORD,
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cur = conn.cursor()
        
        # Check if database exists
        cur.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s",
            (DB_NAME,)
        )
        exists = cur.fetchone()
        
        if not exists:
            cur.execute(f'CREATE DATABASE "{DB_NAME}"')
            print(f"✅ Created database: {DB_NAME}")
        else:
            print(f"✅ Database already exists: {DB_NAME}")
        
        cur.close()
        conn.close()
    except psycopg2.OperationalError as e:
        # Re-raise connection errors so they can be handled gracefully
        raise
    except Exception as e:
        print(f"❌ Error ensuring database exists: {e}")
        raise


def ensure_schema_initialized():
    """
    Ensure database schema is initialized using create_all() (development only).
    
    Note: For production, run Alembic migrations manually: alembic upgrade head
    
    Returns:
        True if schema initialized successfully, False otherwise.
    """
    # Import here to avoid circular imports
    from .migrations import ensure_schema_initialized as migrate_schema
    return migrate_schema()


@contextmanager
def get_db():
    """
    Context manager for database session.
    
    Usage:
        with get_db() as db:
            # Use db session
            pass
    """
    db = get_db_session()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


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
            return True
    except Exception as e:
        print(f"❌ Error saving access token: {e}")
        import traceback
        traceback.print_exc()
        return False

