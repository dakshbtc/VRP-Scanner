"""
Celery tasks for VRP Scanner Engine
"""
import requests
from typing import List, Dict, Optional
from datetime import datetime
from celery_app import celery_app
from connectors import UpstoxConnector
from connectors.base import BaseConnector
from vrp_calculator import VRPCalculator
import config

# Import SQLAlchemy database utilities from shared module
from database_utils import get_access_token


# Global connector instance (initialized once per worker)
_connector: Optional[BaseConnector] = None
_calculator: Optional[VRPCalculator] = None


def refresh_connector():
    """Reset the connector singleton to force re-initialization with new token."""
    global _connector, _calculator
    _connector = None
    _calculator = None
    print("🔄 Connector reset - will use new token on next access")


def get_connector() -> BaseConnector:
    """Get or initialize connector (singleton per worker)"""
    global _connector, _calculator
    
    if _connector is None:
        connector_type = config.CONNECTOR_TYPE.lower()
        
        if connector_type == "upstox":
            # Try to get access token from database first (using SQLAlchemy), then fall back to env var
            access_token = get_access_token("upstox")
            if not access_token:
                access_token = config.UPSTOX_ACCESS_TOKEN
                print("⚠️  Using access token from environment variable")
            
            if not access_token:
                raise ValueError("UPSTOX_ACCESS_TOKEN not found in database or environment")
            
            _connector = UpstoxConnector(
                api_key=config.UPSTOX_API_KEY,
                access_token=access_token,
            )
            # connect() initializes Upstox SDK client
            _connector.connect()
        else:
            raise ValueError(f"Unknown connector type: {connector_type}. Only 'upstox' is supported.")
        
        _calculator = VRPCalculator(
            connector=_connector,
            risk_free_rate=config.RISK_FREE_RATE
        )
    
    return _connector


def get_calculator() -> VRPCalculator:
    """Get calculator instance"""
    if _calculator is None:
        get_connector()  # This will initialize calculator too
    return _calculator


@celery_app.task(bind=True, name='scan_vrp')
def scan_vrp_task(self, symbols: Optional[List[str]] = None, lookback_days: Optional[int] = None):
    """
    Celery task to scan and calculate VRP for a list of symbols.
    
    Args:
        symbols: List of symbols to scan (e.g., ["NSE:RELIANCE", "NSE:TCS"]).
                 If None or empty, scans all available equity symbols.
        lookback_days: Optional number of days for realized volatility (default: 30)
    
    Returns:
        Dict with task results
    """
    task_id = self.request.id
    lookback_days = lookback_days or config.REALIZED_VOL_LOOKBACK_DAYS
    
    try:
        # Get connector and calculator
        connector = get_connector()
        calculator = get_calculator()
        
        # If no symbols provided, get all equity symbols
        if not symbols:
            print(f"\n{'='*60}")
            print(f"📋 Processing Celery Task: {task_id}")
            print(f"   No symbols provided - fetching all NSE equity symbols...")
            print(f"   Lookback Days: {lookback_days}")
            print(f"{'='*60}\n")
            
            # Get all instruments and filter for equity stocks
            all_instruments = connector.get_instruments()
            symbols = [
                f"{inst['exchange']}:{inst['symbol']}"
                for inst in all_instruments
                if inst.get('instrument_type') == 'EQ'  # EQ = Equity stocks
                and inst.get('exchange') == 'NSE'  # Only NSE
            ]
            
            print(f"✅ Found {len(symbols)} equity symbols to scan")
            if len(symbols) > 100:
                print(f"⚠️  Large number of symbols ({len(symbols)}). This may take a while...")
        else:
            print(f"\n{'='*60}")
            print(f"📋 Processing Celery Task: {task_id}")
            print(f"   Symbols: {len(symbols)}")
            print(f"   Lookback Days: {lookback_days}")
            print(f"{'='*60}\n")
        
        results = []
        
        for i, symbol in enumerate(symbols, 1):
            # Update task state
            self.update_state(
                state='PROGRESS',
                meta={
                    'current': i,
                    'total': len(symbols),
                    'symbol': symbol,
                    'status': 'processing'
                }
            )
            
            print(f"[{i}/{len(symbols)}] Processing {symbol}...")
            try:
                result = calculator.calculate_vrp(
                    symbol=symbol,
                    lookback_days=lookback_days
                )
                
                if result:
                    results.append(result)
                    print(f"  ✅ VRP: {result['vrp']:.4f} ({result['vrp_percentage']:.2f}%)")
                    print(f"     IV: {result['implied_volatility']:.4f}, RV: {result['realized_volatility']:.4f}")
                else:
                    print(f"  ⚠️  Could not calculate VRP for {symbol}")
                    results.append({
                        "symbol": symbol,
                        "error": "Could not calculate VRP",
                        "status": "failed"
                    })
            except Exception as e:
                print(f"  ❌ Error processing {symbol}: {e}")
                results.append({
                    "symbol": symbol,
                    "error": str(e),
                    "status": "failed"
                })
        
        # Save successful results to database
        successful_results = [
            r for r in results 
            if "error" not in r and "status" not in r
        ]
        
        if successful_results:
            save_vrp_to_db(successful_results)
            send_vrp_to_backend(successful_results)
        
        # Return final result
        return {
            "task_id": task_id,
            "status": "completed",
            "results": results,
            "successful": len(successful_results),
            "failed": len([r for r in results if "error" in r or r.get("status") == "failed"])
        }
        
    except Exception as e:
        print(f"❌ Task error: {e}")
        self.update_state(
            state='FAILURE',
            meta={'error': str(e)}
        )
        raise


def save_vrp_to_db(vrp_results: List[Dict]):
    """
    Save VRP results to database.
    
    Note: Currently uses raw SQL. Will be migrated to SQLAlchemy when VRPData model is uncommented.
    For now, VRP data is primarily sent to backend API which uses SQLAlchemy.
    """
    try:
        import psycopg2
        conn = psycopg2.connect(
            host=config.DB_HOST,
            port=config.DB_PORT,
            dbname=config.DB_NAME,
            user=config.DB_USER,
            password=config.DB_PASSWORD,
        )
        cur = conn.cursor()
        
        # Create table if it doesn't exist
        cur.execute("""
            CREATE TABLE IF NOT EXISTS vrp_data (
                id SERIAL PRIMARY KEY,
                symbol VARCHAR(50) NOT NULL,
                implied_volatility FLOAT,
                realized_volatility FLOAT,
                vrp FLOAT,
                vrp_percentage FLOAT,
                underlying_price FLOAT,
                time_to_expiration FLOAT,
                calculation_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Insert VRP data
        for result in vrp_results:
            cur.execute("""
                INSERT INTO vrp_data 
                (symbol, implied_volatility, realized_volatility, vrp, vrp_percentage,
                 underlying_price, time_to_expiration, calculation_timestamp)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                result['symbol'],
                result['implied_volatility'],
                result['realized_volatility'],
                result['vrp'],
                result['vrp_percentage'],
                result['underlying_price'],
                result['time_to_expiration'],
                result['calculation_timestamp']
            ))
        
        conn.commit()
        cur.close()
        conn.close()
        print(f"✅ Saved {len(vrp_results)} VRP records to database")
    except Exception as e:
        print(f"❌ Error saving to database: {e}")


def send_vrp_to_backend(vrp_results: List[Dict]):
    """Send VRP results to backend API"""
    try:
        response = requests.post(
            f"{config.API_URL}/api/v1/vrp/data",
            json={"vrp_data": vrp_results},
            timeout=10
        )
        if response.status_code == 200:
            print(f"✅ Sent {len(vrp_results)} VRP records to backend")
        else:
            print(f"⚠️  Backend returned status {response.status_code}")
    except Exception as e:
        print(f"⚠️  Error sending to backend: {e}")

