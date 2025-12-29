#!/usr/bin/env python
"""
Start Celery Beat scheduler for periodic tasks (e.g., daily token refresh)
"""
import subprocess
import sys
import os

if __name__ == "__main__":
    # Change to script directory
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    
    # Start Celery Beat
    cmd = [
        sys.executable, "-m", "celery",
        "-A", "celery_app",
        "beat",
        "--loglevel=info"
    ]
    
    print("Starting Celery Beat scheduler...")
    print(f"Command: {' '.join(cmd)}")
    print("="*60)
    print("Scheduled tasks:")
    print("  - Daily Upstox token refresh: 3:31 AM IST")
    print("="*60)
    
    try:
        subprocess.run(cmd, check=True)
    except KeyboardInterrupt:
        print("\n🛑 Beat scheduler stopped by user")
    except Exception as e:
        print(f"❌ Error starting beat scheduler: {e}")
        sys.exit(1)

