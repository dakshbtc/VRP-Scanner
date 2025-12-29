"""
Alembic environment configuration for database migrations.
"""
from logging.config import fileConfig
from sqlalchemy import engine_from_config
from sqlalchemy import pool
from alembic import context
import os
import sys
from pathlib import Path

# Add parent directory to path to import models
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Add vrp_shared to path (located at project root)
project_root = Path(__file__).resolve().parent.parent.parent
vrp_shared_path = project_root / "vrp_shared"
if vrp_shared_path.exists():
    sys.path.insert(0, str(project_root))
else:
    # Fallback: try to find vrp_shared in parent directories
    for parent in Path(__file__).resolve().parents:
        vrp_shared_check = parent / "vrp_shared"
        if vrp_shared_check.exists():
            sys.path.insert(0, str(parent))
            break

# Import models and database setup
from database.connection import Base, engine
# Import shared models for Alembic autogenerate
import vrp_shared.models  # noqa: F401

# Import config for database URL
from config import DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD
import socket

# Auto-detect if running locally (timescaledb won't resolve outside Docker)
def get_db_host():
    """Get DB host, auto-switching to localhost if timescaledb doesn't resolve."""
    if DB_HOST == "timescaledb":
        try:
            # Try to resolve timescaledb hostname
            socket.gethostbyname("timescaledb")
            return "timescaledb"  # Running in Docker
        except socket.gaierror:
            return "localhost"  # Running locally
    return DB_HOST

# Get the appropriate DB host
effective_db_host = get_db_host()

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Set the database URL from config
database_url = f"postgresql://{DB_USER}:{DB_PASSWORD}@{effective_db_host}:{DB_PORT}/{DB_NAME}"
config.set_main_option("sqlalchemy.url", database_url)

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

