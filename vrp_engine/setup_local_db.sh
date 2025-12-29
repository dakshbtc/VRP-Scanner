#!/bin/bash
# Script to set up local PostgreSQL database for VRP Scanner

set -e

echo "🔧 Setting up local PostgreSQL database for VRP Scanner..."

# Database configuration (from .env)
DB_NAME="vrp_db"
DB_USER="vrp_user"
DB_PASSWORD="vrp_password"

# Connect as postgres user and create database/user
sudo -u postgres psql <<EOF
-- Create user if not exists
DO \$\$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_user WHERE usename = '$DB_USER') THEN
        CREATE USER $DB_USER WITH PASSWORD '$DB_PASSWORD';
        echo "✅ Created user: $DB_USER"
    ELSE
        ALTER USER $DB_USER WITH PASSWORD '$DB_PASSWORD';
        echo "✅ Updated password for user: $DB_USER"
    END IF;
END
\$\$;

-- Create database if not exists
SELECT 'CREATE DATABASE $DB_NAME OWNER $DB_USER'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '$DB_NAME')\gexec

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE $DB_NAME TO $DB_USER;

\q
EOF

echo "✅ Database setup complete!"
echo ""
echo "📝 Database details:"
echo "   Host: localhost"
echo "   Port: 5432"
echo "   Database: $DB_NAME"
echo "   User: $DB_USER"
echo ""
echo "💡 Note: Make sure your .env file has:"
echo "   DB_HOST=timescaledb  (will auto-switch to localhost when running locally)"
echo "   DB_PORT=5432"
echo "   DB_NAME=$DB_NAME"
echo "   DB_USER=$DB_USER"
echo "   DB_PASSWORD=$DB_PASSWORD"


