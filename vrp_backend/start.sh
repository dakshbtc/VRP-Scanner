#!/bin/bash
# Start FastAPI Backend Server

cd "$(dirname "$0")"

echo "Starting VRP Backend API..."
echo "================================"

# Check if .env file exists
if [ ! -f .env ]; then
    echo "⚠️  Warning: .env file not found"
    echo "   Using default configuration"
    echo ""
fi

# Start uvicorn with reload for development
uvicorn main:app --reload --host 0.0.0.0 --port 8000

