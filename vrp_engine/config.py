"""
Configuration for VRP Engine
"""
import os
from typing import List
from pathlib import Path

# Try to load .env file from vrp_engine directory only
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent / '.env'
    if env_path.exists():
        # Use override=True to override existing environment variables
        load_dotenv(env_path, override=True)
except ImportError:
    # python-dotenv not installed, skip .env loading
    pass

# API Connector Configuration
CONNECTOR_TYPE = os.getenv("CONNECTOR_TYPE", "upstox")  # Only "upstox" is supported

UPSTOX_API_KEY = os.getenv("UPSTOX_API_KEY", "")
UPSTOX_SECRET_KEY = os.getenv("UPSTOX_SECRET_KEY", "")
UPSTOX_REDIRECT_URI = os.getenv("UPSTOX_REDIRECT_URI", "")
UPSTOX_ACCESS_TOKEN = os.getenv("UPSTOX_ACCESS_TOKEN", "")
UPSTOX_TOTP_KEY = os.getenv("UPSTOX_TOTP_KEY", "")
UPSTOX_MOBILE_NUMBER = os.getenv("UPSTOX_MOBILE_NUMBER", "")
UPSTOX_PIN = os.getenv("UPSTOX_PIN", "")

# VRP Calculation Settings
RISK_FREE_RATE = float(os.getenv("RISK_FREE_RATE", "0.05"))  # 5% annual
REALIZED_VOL_LOOKBACK_DAYS = int(os.getenv("REALIZED_VOL_LOOKBACK_DAYS", "30"))

# Symbols to scan (can be overridden)
DEFAULT_SYMBOLS = [
    "NSE:RELIANCE",
    "NSE:TCS",
    "NSE:INFY",
    "NSE:HDFCBANK",
    "NSE:ICICIBANK",
    "NSE:SBIN",
    "NSE:BHARTIARTL",
    "NSE:ITC",
    "NSE:KOTAKBANK",
    "NSE:LT"
]

# Database Configuration
# Default to localhost for local dev, timescaledb for Docker
DB_HOST = os.getenv("DB_HOST", "localhost")  # Changed default to localhost
DB_PORT = int(os.getenv("DB_PORT", "5433"))  # Changed to 5433 to match docker-compose port mapping
DB_NAME = os.getenv("DB_NAME", "vrp_db")
DB_USER = os.getenv("DB_USER", "vrp_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "vrp_password")

# Backend API Configuration
API_URL = os.getenv("API_URL", "http://backend:8000")

# Redis Configuration
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", None)
REDIS_QUEUE_NAME = os.getenv("REDIS_QUEUE_NAME", "vrp_scan_tasks")

# Selenium Grid Configuration
SELENIUM_GRID_URL = os.getenv("SELENIUM_GRID_URL", None)  # e.g., "http://selenium:4444/wd/hub"

# Scanning Configuration
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "10"))  # Process symbols in batches

