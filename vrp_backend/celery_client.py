"""
Celery client for backend to send tasks to engine
"""
from celery import Celery
import os

# Redis configuration (should match engine config)
REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", None)

# Build Redis URL with optional password
redis_url = f"redis://"
if REDIS_PASSWORD:
    redis_url += f":{REDIS_PASSWORD}@"
redis_url += f"{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"

# Create Celery app for sending tasks
celery_client = Celery(
    'vrp_scanner_client',
    broker=redis_url,
    backend=redis_url
)

# Configure client
celery_client.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
)

