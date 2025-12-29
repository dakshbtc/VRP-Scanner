"""
Database schema management and migration utilities using SQLAlchemy.

This module provides utilities for managing database schemas and migrations.
For actual migrations, use Alembic commands:
    alembic revision --autogenerate -m "description"
    alembic upgrade head
"""
from sqlalchemy import inspect, text
from typing import List, Dict, Any
from .connection import engine
from vrp_shared.models import Base
from .utils import ensure_database_exists
from config import DB_HOST, DB_PORT, DB_NAME
import psycopg2
import sys


def ensure_schema_initialized():
    """
    Initialize database schema using create_all() (development only).
    
    Note: For production, use Alembic migrations manually:
        alembic upgrade head
    
    Returns:
        True if schema initialized successfully, False otherwise.
    """
    try:
        # First ensure database exists
        try:
            ensure_database_exists()
        except psycopg2.OperationalError as e:
            error_msg = str(e).lower()
            if "could not translate host name" in error_msg or "connection" in error_msg:
                print(f"\n⚠️  Could not connect to database at {DB_HOST}:{DB_PORT}")
                print(f"   This is normal if running locally without Docker.")
                print(f"   Database will be initialized when connection is available.")
                print(f"   To fix: Ensure database is running or use DB_HOST=localhost in .env")
                return False
            raise
        
        # Use create_all() for manual initialization (development)
        Base.metadata.create_all(bind=engine)
        _create_hypertables()
        print("✅ Database schema initialized successfully (using create_all)")
        print("   Note: For production, use Alembic migrations: alembic upgrade head")
        return True
        
    except Exception as e:
        error_msg = str(e).lower()
        if "could not translate host name" not in error_msg and "connection" not in error_msg:
            print(f"❌ Error initializing schema: {e}")
            import traceback
            traceback.print_exc()
        return False


def _create_hypertables():
    """
    Create TimescaleDB hypertables for time-series tables.
    This should be done after creating the base tables.
    """
    try:
        with engine.connect() as conn:
            # Check if TimescaleDB extension is available
            try:
                result = conn.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'"))
                if not result.fetchone():
                    print("⚠️  TimescaleDB extension not found. Installing...")
                    conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb"))
                    conn.commit()
            except Exception:
                print("⚠️  TimescaleDB extension not available. Skipping hypertable creation.")
                return
            
            # Create hypertables for time-series tables
            # Format: (table_name, time_column, chunk_interval_days, compression_after_days)
            hypertables = [
                ("daily_candle_data", "timestamp", 30, 90),  # 30-day chunks for daily data, compress after 90 days
                ("realized_volatility_30day", "calculation_date", 30, 90),  # 30-day chunks for RV data, compress after 90 days
                ("vrp_data", "calculation_datetime", 30, 90),  # 30-day chunks for VRP data, compress after 90 days
            ]
            
            for table_name, time_column, chunk_interval_days, compression_after_days in hypertables:
                try:
                    # Check if hypertable already exists
                    result = conn.execute(text(f"""
                        SELECT 1 FROM timescaledb_information.hypertables 
                        WHERE hypertable_name = '{table_name}'
                    """))
                    if result.fetchone():
                        print(f"✅ Hypertable '{table_name}' already exists")
                        # Check if compression is enabled
                        try:
                            result = conn.execute(text(f"""
                                SELECT 1 FROM timescaledb_information.jobs 
                                WHERE proc_name = 'policy_compression' 
                                AND hypertable_name = '{table_name}'
                            """))
                            if not result.fetchone():
                                _enable_compression(conn, table_name, compression_after_days)
                        except Exception:
                            pass
                        continue
                    
                    # Create hypertable with chunk interval
                    chunk_interval = f"{chunk_interval_days} days"
                    conn.execute(text(f"""
                        SELECT create_hypertable(
                            '{table_name}', 
                            '{time_column}', 
                            chunk_time_interval => INTERVAL '{chunk_interval}',
                            if_not_exists => TRUE
                        )
                    """))
                    conn.commit()
                    print(f"✅ Created hypertable '{table_name}' with {chunk_interval} chunks")
                    
                    # Enable compression for older data
                    _enable_compression(conn, table_name, compression_after_days)
                    
                except Exception as e:
                    # Hypertable might already exist or table might not exist yet
                    if "already a hypertable" not in str(e).lower():
                        print(f"⚠️  Could not create hypertable '{table_name}': {e}")
    
    except Exception as e:
        print(f"⚠️  Error creating hypertables: {e}")


def _enable_compression(conn, table_name: str, compress_after_days: int):
    """
    Enable TimescaleDB compression for a hypertable.
    
    Args:
        conn: Database connection
        table_name: Name of the hypertable
        compress_after_days: Compress data older than this many days
    """
    try:
        # Add compression policy
        conn.execute(text(f"""
            SELECT add_compression_policy(
                '{table_name}',
                INTERVAL '{compress_after_days} days',
                if_not_exists => TRUE
            )
        """))
        conn.commit()
        print(f"✅ Enabled compression for '{table_name}' (compress after {compress_after_days} days)")
    except Exception as e:
        if "already exists" not in str(e).lower() and "not a hypertable" not in str(e).lower():
            print(f"⚠️  Could not enable compression for '{table_name}': {e}")
    except Exception as e:
        print(f"⚠️  Error creating hypertables: {e}")


def list_tables() -> List[str]:
    """
    List all tables in the database using SQLAlchemy.
    
    Returns:
        List of table names
    """
    try:
        inspector = inspect(engine)
        return inspector.get_table_names()
    except Exception as e:
        print(f"❌ Error listing tables: {e}")
        return []


def get_table_info(table_name: str) -> Dict[str, Any]:
    """
    Get information about a specific table.
    
    Args:
        table_name: Name of the table
        
    Returns:
        Dictionary with table information
    """
    try:
        inspector = inspect(engine)
        columns = inspector.get_columns(table_name)
        indexes = inspector.get_indexes(table_name)
        foreign_keys = inspector.get_foreign_keys(table_name)
        
        return {
            "name": table_name,
            "columns": [
                {
                    "name": col["name"],
                    "type": str(col["type"]),
                    "nullable": col["nullable"],
                    "default": str(col.get("default", "")),
                }
                for col in columns
            ],
            "indexes": [
                {
                    "name": idx["name"],
                    "columns": idx["column_names"],
                    "unique": idx["unique"],
                }
                for idx in indexes
            ],
            "foreign_keys": [
                {
                    "name": fk["name"],
                    "constrained_columns": fk["constrained_columns"],
                    "referred_table": fk["referred_table"],
                    "referred_columns": fk["referred_columns"],
                }
                for fk in foreign_keys
            ],
        }
    except Exception as e:
        print(f"❌ Error getting table info: {e}")
        return {}


def show_schema_status():
    """Show current database schema status."""
    try:
        tables = list_tables()
        
        print(f"\n{'=' * 60}")
        print("📊 Database Schema Status")
        print(f"{'=' * 60}")
        print(f"Database: {DB_NAME}")
        print(f"Host: {DB_HOST}:{DB_PORT}")
        print(f"\nTables in database ({len(tables)}):")
        for table in tables:
            print(f"  - {table}")
        print(f"{'=' * 60}\n")
        
    except Exception as e:
        print(f"❌ Error getting schema status: {e}")
        import traceback
        traceback.print_exc()


def get_schema_info() -> Dict[str, Any]:
    """
    Get information about all defined schemas.
    
    Returns:
        Dictionary with schema information
    """
    tables = list_tables()
    table_info = {}
    
    for table in tables:
        info = get_table_info(table)
        if info:
            table_info[table] = info
    
    return {
        "total_tables": len(tables),
        "tables": table_info,
    }


# ============================================================================
# MAIN EXECUTION
# ============================================================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Manage database schemas using SQLAlchemy"
    )
    parser.add_argument(
        "action",
        choices=["init", "status", "info", "tables", "migrate"],
        help="Action to perform"
    )
    args = parser.parse_args()
    
    if args.action == "init":
        result = ensure_schema_initialized()
        if not result:
            sys.exit(1)
    
    elif args.action == "migrate":
        print("⚠️  Use 'alembic upgrade head' to run migrations manually")
        print("   This script only supports create_all() via 'init' action")
        sys.exit(1)
    
    elif args.action == "status":
        show_schema_status()
    
    elif args.action == "info":
        info = get_schema_info()
        print(f"\n{'=' * 60}")
        print("📋 Schema Information")
        print(f"{'=' * 60}")
        print(f"Total Tables: {info['total_tables']}")
        print(f"\nTables:")
        for table_name, table_info in info['tables'].items():
            print(f"\n  {table_name}:")
            print(f"    Columns: {len(table_info['columns'])}")
            print(f"    Indexes: {len(table_info['indexes'])}")
            print(f"    Foreign Keys: {len(table_info['foreign_keys'])}")
        print(f"{'=' * 60}\n")
    
    elif args.action == "tables":
        tables = list_tables()
        print("\nTables in database:")
        for table in tables:
            print(f"  - {table}")
        print()
