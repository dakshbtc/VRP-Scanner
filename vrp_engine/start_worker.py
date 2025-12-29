#!/usr/bin/env python
"""
Start Celery worker for VRP Scanner Engine
"""
import subprocess
import sys
import os

if __name__ == "__main__":
    # Change to script directory
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    
    # Start Celery worker
    cmd = [
        sys.executable, "-m", "celery",
        "-A", "celery_app",
        "worker",
        "--loglevel=info",
        "--concurrency=1",  # Process one task at a time
        "--pool=solo"  # Use solo pool for better compatibility
    ]
    
    print("Starting Celery worker...")
    print(f"Command: {' '.join(cmd)}")
    print("="*60)
    
    try:
        subprocess.run(cmd, check=True)
    except KeyboardInterrupt:
        print("\n🛑 Worker stopped by user")
    except Exception as e:
        print(f"❌ Error starting worker: {e}")
        sys.exit(1)

