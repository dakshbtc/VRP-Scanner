#!/bin/bash
# Database migration script
# Run this before starting the application in production

set -e

echo "🔧 Running database migrations..."

# Run Alembic migrations
alembic upgrade head

echo "✅ Migrations completed successfully"

