"""
Command-line interface for database management.

This script provides a CLI for managing database schemas.
Usage:
    python -m database.cli init
    python -m database.cli status
    python -m database.cli info
    python -m database.cli tables
"""
import sys
from .migrations import (
    ensure_schema_initialized,
    show_schema_status,
    get_schema_info,
    list_tables,
)


def main():
    """Main CLI entry point."""
    if len(sys.argv) < 2:
        print("Usage: python -m database.cli <action>")
        print("Actions: init, status, info, tables")
        sys.exit(1)
    
    action = sys.argv[1]
    
    if action == "init":
        result = ensure_schema_initialized()
        if not result:
            sys.exit(1)
    
    elif action == "status":
        show_schema_status()
    
    elif action == "info":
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
    
    elif action == "tables":
        tables = list_tables()
        print("\nTables in database:")
        for table in tables:
            print(f"  - {table}")
        print()
    
    else:
        print(f"Unknown action: {action}")
        print("Actions: init, status, info, tables")
        sys.exit(1)


if __name__ == "__main__":
    main()

