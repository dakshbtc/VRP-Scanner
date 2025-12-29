# VRP Engine

Volatility Risk Premium (VRP) Scanner Engine that calculates VRP for stocks using:
- **Implied Volatility (IV)**: Calculated from options using MFIV (Model-Free Implied Volatility)
- **Realized Volatility (RV)**: Calculated from historical price returns
- **VRP = IV - RV**: The premium investors pay for volatility insurance

## Architecture

The engine uses a **connector-based architecture** that makes it easy to switch between different data providers:

```
vrp_engine/
├── connectors/
│   ├── base.py              # Abstract base class for all connectors
│   └── upstox_connector.py  # Upstox API implementation
├── celery_app.py            # Celery application configuration
├── celery_tasks.py          # Celery task definitions
├── vrp_calculator.py        # VRP calculation logic
├── mfiv.py                 # MFIV calculation
├── main.py                 # Utility functions (for direct use)
└── start_worker.py         # Helper script to start Celery worker
```

## Connector System

### Base Connector Interface

All connectors implement `BaseConnector` which defines:
- `connect()` - Establish API connection
- `get_underlying_price()` - Get current asset price
- `get_option_chain()` - Get option chain data
- `get_historical_data()` - Get historical OHLCV data
- `get_instruments()` - Get list of available instruments
- `convert_to_option_data()` - Convert to standard format

### Switching Connectors

To add a new provider:

1. **Create a new connector** implementing `BaseConnector`:
   ```python
   # connectors/your_connector.py
   from connectors.base import BaseConnector
   
   class YourConnector(BaseConnector):
       def connect(self) -> bool:
           # Your connection logic
           pass
       # ... implement other methods
   ```

2. **Update config.py**:
   ```python
   CONNECTOR_TYPE = "your_provider"
   ```

3. **Update celery_tasks.py** to import and use your connector:
   ```python
   from connectors.your_connector import YourConnector
   
   def initialize_connector():
       if connector_type == "your_provider":
           return YourConnector(api_key=..., api_secret=...)
   ```

The VRP calculation logic remains unchanged - it works with any connector!

## Configuration

Set environment variables:

```bash
# Connector Type
CONNECTOR_TYPE=upstox  # Currently only "upstox" is supported

# Upstox Configuration
UPSTOX_API_KEY=your_api_key
UPSTOX_ACCESS_TOKEN=your_access_token
UPSTOX_CLIENT_ID=your_client_id
UPSTOX_CLIENT_SECRET=your_client_secret
UPSTOX_REDIRECT_URI=your_redirect_uri

# VRP Settings
RISK_FREE_RATE=0.05  # 5% annual
REALIZED_VOL_LOOKBACK_DAYS=30

# Database
DB_HOST=timescaledb
DB_PORT=5432
DB_NAME=vrp_db
DB_USER=vrp_user
DB_PASSWORD=vrp_password

# Backend API
API_URL=http://backend:8000

# Scanning
SCAN_INTERVAL_SECONDS=3600  # 1 hour
```

## Usage

### Running the Engine

```bash
cd vrp_engine
python start_worker.py
# or
celery -A celery_app worker --loglevel=info
```

The engine will:
1. Connect to the configured API provider
2. Scan all configured symbols
3. Calculate VRP for each symbol
4. Save results to database
5. Send results to backend API
6. Repeat at configured intervals

### Calculating VRP Programmatically

```python
from connectors import UpstoxConnector
from vrp_calculator import VRPCalculator

# Initialize connector
connector = UpstoxConnector(api_key="...", access_token="...")
connector.connect()

# Create calculator
calculator = VRPCalculator(connector, risk_free_rate=0.05)

# Calculate VRP for a symbol
result = calculator.calculate_vrp("NSE:RELIANCE", lookback_days=30)
print(f"VRP: {result['vrp']:.4f}")
print(f"IV: {result['implied_volatility']:.4f}")
print(f"RV: {result['realized_volatility']:.4f}")
```

## Adding a New Connector

1. Create `connectors/your_connector.py`:
   ```python
   from connectors.base import BaseConnector
   
   class YourConnector(BaseConnector):
       def __init__(self, ...):
           # Initialize your API client
           pass
       
       def connect(self) -> bool:
           # Connect to API
           return True
       
       # Implement all abstract methods
   ```

2. Update `connectors/__init__.py`:
   ```python
   from .your_connector import YourConnector
   ```

3. Update `celery_tasks.py`:
   ```python
   from connectors import YourConnector
   
   def initialize_connector():
       if config.CONNECTOR_TYPE == "your_provider":
           return YourConnector(...)
   ```

4. Set `CONNECTOR_TYPE=your_provider` in config

## Data Flow

```
API Provider (Upstox)
    ↓
Connector (Standardizes data format)
    ↓
VRP Calculator
    ├── MFIV Calculation (from options)
    └── Realized Vol Calculation (from historical prices)
    ↓
VRP = IV - RV
    ↓
Database + Backend API
```

## Notes

- The connector system ensures **data format consistency** regardless of provider
- VRP calculation logic is **provider-agnostic**
- Easy to add new providers by implementing the base interface
- All connectors return data in the same format, making switching seamless

