"""
Celery application configuration for VRP Scanner Engine
"""
from celery import Celery
from celery.schedules import crontab
import config

# Build Redis URL with optional password
redis_url = f"redis://"
if config.REDIS_PASSWORD:
    redis_url += f":{config.REDIS_PASSWORD}@"
redis_url += f"{config.REDIS_HOST}:{config.REDIS_PORT}/{config.REDIS_DB}"

# Create Celery app
celery_app = Celery(
    'vrp_scanner',
    broker=redis_url,
    backend=redis_url,
)

# Celery configuration
celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='Asia/Kolkata',  # IST timezone
    enable_utc=False,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max per task
    task_soft_time_limit=3300,  # 55 minutes soft limit
    worker_prefetch_multiplier=1,  # Process one task at a time
    worker_max_tasks_per_child=50,  # Restart worker after 50 tasks
    broker_connection_retry_on_startup=True,  # Fix deprecation warning
    broker_connection_retry=True,  # Retry connection on failure
    broker_connection_max_retries=10,  # Maximum retry attempts
    # Note: Worker will automatically process pending tasks from queue on startup
    # This is normal behavior. To clear queue, use: redis-cli FLUSHDB
    # Celery Beat schedule
    beat_schedule={
        'refresh-upstox-token-daily': {
            'task': 'refresh_upstox_token_daily',
            'schedule': crontab(hour=3, minute=31),  # 3:31 AM IST daily
        },
        'refresh-upstox-instruments-daily': {
            'task': 'refresh_upstox_instruments_daily',
            'schedule': crontab(hour=6, minute=15),  # 6:15 AM IST daily (after Upstox refresh at 6 AM)
        },
        'sync-daily-historical-data': {
            'task': 'sync_daily_historical_data',
            'schedule': crontab(hour=6, minute=45),  # 6:45 AM IST daily
        },
        'calculate-30day-rv': {
            'task': 'calculate_30day_realized_volatility',
            'schedule': crontab(hour=7, minute=0),  # 7:00 AM IST daily (after historical data sync)
        },
        'calculate-30day-atm-iv': {
            'task': 'calculate_30day_atm_iv',
            'schedule': crontab(hour=7, minute=15),  # 7:15 AM IST daily (after RV calculation)
        },
        'calculate-daily-vrp': {
            'task': 'calculate_daily_vrp',
            'schedule': crontab(hour=7, minute=30),  # 7:30 AM IST daily (after ATM IV calculation)
        },
    },
    imports=['celery_tasks', 'celery_beat_tasks']
)



