"""
Configuration settings for the VRP Scanner API
"""
import os
from typing import List
from pathlib import Path

# Try to load .env file from vrp_backend directory only
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent / '.env'
    if env_path.exists():
        load_dotenv(env_path, override=True)
except ImportError:
    pass

# CORS settings
CORS_ORIGINS: List[str] = ["*"]  # Configure this appropriately for production
CORS_CREDENTIALS: bool = True
CORS_METHODS: List[str] = ["*"]
CORS_HEADERS: List[str] = ["*"]

# Server settings
HOST: str = "0.0.0.0"
PORT: int = 8000

# API settings
API_TITLE: str = "VRP Scanner API"
API_DESCRIPTION: str = "API for VRP (Volatility Risk Premium) Scanner"
API_VERSION: str = "1.0.0"

# Database Configuration
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5433"))
DB_NAME = os.getenv("DB_NAME", "vrp_db")
DB_USER = os.getenv("DB_USER", "vrp_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "vrp_password")

