"""
Database package - SQLAlchemy models, connections, and utilities.

This package contains all database-related code:
- connection.py: Database engine and session management
- models.py: SQLAlchemy ORM models
- utils.py: Database utility functions
- migrations.py: Schema management and migration utilities
"""
from .connection import Base, engine, SessionLocal, get_db, get_db_session, DATABASE_URL
from .models import Credential
from .utils import (
    ensure_database_exists,
    ensure_schema_initialized,
    get_access_token,
    save_access_token,
)
from .migrations import (
    list_tables,
    get_table_info,
    show_schema_status,
    get_schema_info,
)

__all__ = [
    # Connection
    "Base",
    "engine",
    "SessionLocal",
    "get_db",
    "get_db_session",
    "DATABASE_URL",
    # Models
    "Credential",
    "VRPData",
    "OptionChainData",
    "SchemaMigration",
    # Utils
    "ensure_database_exists",
    "ensure_schema_initialized",
    "get_access_token",
    "save_access_token",
    # Migrations
    "list_tables",
    "get_table_info",
    "show_schema_status",
    "get_schema_info",
]

