#!/usr/bin/env python
"""
Test script to manually trigger the daily Upstox instruments refresh task via Celery.

This script sends the refresh_upstox_instruments_daily task to the Celery worker
running in Docker, which will:
1. Fetch NSE instruments from Upstox API (gzipped JSON)
2. Normalize and validate the data
3. Delete old instruments from database
4. Insert new instruments into database

Usage:
    python test/test_instruments_task.py

Note: This requires:
    - Celery worker running in Docker (docker compose up engine)
    - Redis running in Docker (docker compose up redis)
    - Database connection configured

Environment variables can be set via:
    - .env file in vrp_engine directory
    - System environment variables
"""
import os
import sys
import json
import socket
import time
from pathlib import Path

# Add parent directory to path to import config
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Try to load .env file if python-dotenv is available
try:
    from dotenv import load_dotenv
    # Load .env from vrp_engine directory (parent of test)
    env_path = Path(__file__).resolve().parent.parent / '.env'
    if env_path.exists():
        load_dotenv(env_path, override=True)
        print(f"✅ Loaded environment variables from: {env_path}")
    else:
        print("⚠️  No .env file found. Using system environment variables only.")
except ImportError:
    print("⚠️  python-dotenv not installed. Install with: pip install python-dotenv")
    print("   Using system environment variables only.")

from celery import Celery
import config


def get_redis_host():
    """
    Get Redis host, auto-switching to localhost if redis doesn't resolve.
    This allows the same code to work both locally and in Docker.
    """
    redis_host = config.REDIS_HOST
    if redis_host == "redis":
        try:
            # Try to resolve redis hostname
            socket.gethostbyname("redis")
            return "redis"  # Running in Docker
        except socket.gaierror:
            return "localhost"  # Running locally
    return redis_host


def get_redis_port():
    """
    Get Redis port, adjusting for Docker port mapping when running locally.
    Docker maps Redis 6379 -> 6380 on host.
    """
    redis_host = get_redis_host()
    if redis_host == "localhost":
        # When connecting to Docker Redis from localhost, use mapped port
        return 6380  # Docker port mapping
    return config.REDIS_PORT  # Use configured port (6379 in Docker)


# Build Redis URL for Celery client
redis_host = get_redis_host()
redis_port = get_redis_port()
redis_url = f"redis://"
if config.REDIS_PASSWORD:
    redis_url += f":{config.REDIS_PASSWORD}@"
redis_url += f"{redis_host}:{redis_port}/{config.REDIS_DB}"

print(f"🔗 Connecting to Redis at: {redis_host}:{redis_port}")

# Create Celery client (same config as worker)
celery_client = Celery(
    'vrp_scanner',
    broker=redis_url,
    backend=redis_url,
)

celery_client.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='Asia/Kolkata',
    enable_utc=False,
)


def check_redis_connection():
    """Check if Redis is accessible"""
    try:
        import redis
        r = redis.Redis(
            host=redis_host,
            port=redis_port,
            db=config.REDIS_DB,
            password=config.REDIS_PASSWORD,
            socket_connect_timeout=3,
            decode_responses=False  # Keep binary for compatibility
        )
        r.ping()
        print(f"✅ Redis connection successful")
        return True
    except ImportError:
        print("⚠️  redis package not installed, skipping connection check")
        print("   Install with: pip install redis")
        return None  # Don't fail, just warn
    except Exception as e:
        print(f"❌ Cannot connect to Redis: {e}")
        print(f"   Make sure Redis is running:")
        print(f"   - Docker: docker compose up -d redis")
        print(f"   - Local: Check Redis service status")
        return False


def check_worker_connection():
    """Check if Celery worker is running"""
    try:
        # First, verify we can actually connect to Redis
        # If Redis is down, workers can't register
        try:
            import redis
            r = redis.Redis(
                host=redis_host,
                port=redis_port,
                db=config.REDIS_DB,
                password=config.REDIS_PASSWORD,
                socket_connect_timeout=2,
                decode_responses=False
            )
            r.ping()
        except Exception as redis_err:
            print("⚠️  Cannot connect to Redis - workers cannot register without Redis")
            print(f"   Redis error: {redis_err}")
            print("   This is why workers aren't detected!")
            print("\n   Fix Redis connection first:")
            print("   - Docker: docker compose up -d redis")
            print("   - Check Redis logs: docker compose logs redis")
            print("   - Verify Redis is healthy: docker compose ps redis")
            return False
        
        # Try to inspect workers with timeout
        inspect = celery_client.control.inspect(timeout=5.0)
        
        # Try multiple inspection methods
        # 1. Check registered workers (most reliable)
        registered = inspect.registered()
        if registered:
            worker_names = list(registered.keys())
            print(f"✅ Found {len(worker_names)} registered Celery worker(s): {', '.join(worker_names)}")
            return True
        
        # 2. Check active workers
        active_workers = inspect.active()
        if active_workers:
            worker_names = list(active_workers.keys())
            print(f"✅ Found {len(worker_names)} active Celery worker(s): {', '.join(worker_names)}")
            return True
        
        # 3. Check stats (another way to detect workers)
        stats = inspect.stats()
        if stats:
            worker_names = list(stats.keys())
            print(f"✅ Found {len(worker_names)} Celery worker(s) (via stats): {', '.join(worker_names)}")
            return True
        
        # If all checks return None, workers might not be responding
        print("⚠️  No active Celery workers found")
        print("   Redis is accessible, but workers aren't responding to control commands")
        print("   This could mean:")
        print("   - Workers are not running")
        print("   - Workers are not connected to Redis (check worker logs)")
        print("   - Workers are still starting up (wait a few seconds)")
        print("   - Network connectivity issue between containers")
        print("\n   Troubleshooting:")
        print("   - Docker: docker compose logs engine")
        print("   - Check for Redis connection errors in worker logs")
        print("   - Verify workers are running: docker compose ps engine")
        print("\n   Note: Tasks can still be queued even if workers aren't detected")
        return False
    except Exception as e:
        print(f"⚠️  Could not check worker status: {e}")
        print("   This might be a network/connection issue")
        print("   Will attempt to send task anyway (tasks will queue if workers are running)...")
        return None


if __name__ == "__main__":
    print("="*60)
    print("🔄 Testing Daily Upstox Instruments Refresh Task (via Celery)")
    print("="*60)
    print("\nThis will send a task to the Celery worker which will:")
    print("  1. Fetch NSE instruments from Upstox API (gzipped JSON)")
    print("  2. Normalize and validate the data")
    print("  3. Delete old instruments from database")
    print("  4. Insert new instruments into database")
    print("\n⚠️  Note: This may take several minutes for large instrument files")
    print("="*60)
    print()
    
    # Check connections
    redis_status = check_redis_connection()
    if redis_status is False:
        sys.exit(1)
    elif redis_status is None:
        response = input("\n⚠️  Could not verify Redis connection. Continue anyway? (y/N): ")
        if response.lower() != 'y':
            print("Aborted.")
            sys.exit(1)
    
    worker_status = check_worker_connection()
    if worker_status is False:
        response = input("\n⚠️  No active workers found. Continue anyway? (y/N): ")
        if response.lower() != 'y':
            print("Aborted.")
            sys.exit(1)
    
    print("\n📤 Sending task to Celery worker...")
    print(f"   Task: refresh_upstox_instruments_daily")
    print(f"   Broker: {redis_url}")
    print()
    
    try:
        # Send task to Celery worker
        task = celery_client.send_task(
            'calculate_30day_realized_volatility',
            queue=None,  # Use default queue
        )
        
        print(f"✅ Task sent successfully!")
        print(f"   Task ID: {task.id}")
        print(f"\n⏳ Waiting for task to complete...")
        print("   (This may take several minutes for large instrument files)")
        print()
        
        # Wait for result with timeout
        timeout = 600  # 10 minutes
        start_time = time.time()
        
        while True:
            if task.ready():
                break
            
            elapsed = time.time() - start_time
            if elapsed > timeout:
                print(f"\n⏱️  Timeout after {timeout} seconds")
                print(f"   Task ID: {task.id}")
                print(f"   Check worker logs for progress")
                sys.exit(1)
            
            # Show progress every 10 seconds
            if int(elapsed) % 10 == 0 and elapsed > 0:
                print(f"   ... still running ({int(elapsed)}s elapsed)")
            
            time.sleep(1)
        
        # Get result
        if task.successful():
            result = task.result
            elapsed = time.time() - start_time
            
            print("\n" + "="*60)
            print("📊 Task Execution Result")
            print("="*60)
            print(f"   Task ID: {task.id}")
            print(f"   Duration: {int(elapsed)}s")
            print()
            
            # Pretty print the result
            if isinstance(result, dict):
                status = result.get("status", "unknown")
                print(f"Status: {status.upper()}")
                
                if status == "success":
                    print("✅ Instruments refresh successful!")
                    print(f"   Deleted: {result.get('deleted_count', 0)} old records")
                    print(f"   Inserted: {result.get('inserted_count', 0)} new records")
                    print(f"   Total fetched: {result.get('total_fetched', 0)}")
                    if result.get('skipped_count', 0) > 0:
                        print(f"   Skipped: {result.get('skipped_count', 0)} invalid records")
                    if "data_date" in result:
                        print(f"   Data date: {result['data_date']}")
                    print("\n⚠️  IMPORTANT: The instruments database has been updated")
                    print("   All old instruments were deleted and replaced with new data")
                elif status == "skipped":
                    print(f"⚠️  Task skipped: {result.get('reason', 'Unknown reason')}")
                elif status == "failed":
                    print(f"❌ Task failed: {result.get('message', result.get('reason', 'Unknown error'))}")
                elif status == "error":
                    print(f"❌ Task error: {result.get('error', 'Unknown error')}")
                
                if "timestamp" in result:
                    print(f"\nTimestamp: {result['timestamp']}")
                
                print("\n" + "="*60)
                print("Full result (JSON):")
                print("="*60)
                print(json.dumps(result, indent=2))
            else:
                print("✅ Task completed successfully")
                print(f"Result: {result}")
        else:
            print("\n" + "="*60)
            print("❌ Task Failed")
            print("="*60)
            print(f"Task ID: {task.id}")
            try:
                error = task.result
                print(f"Error: {error}")
            except Exception as e:
                print(f"Could not retrieve error: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
        
    except KeyboardInterrupt:
        print("\n\n⚠️  Task interrupted by user")
        if 'task' in locals():
            print(f"   Task ID: {task.id}")
            print(f"   Task may still be running in worker")
        sys.exit(1)
    except Exception as e:
        print("\n" + "="*60)
        print("❌ Error sending task")
        print("="*60)
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

