# VRP Scanner

A comprehensive Volatility Risk Premium (VRP) analysis system for Indian equity and index options. This system calculates and tracks VRP metrics by comparing Implied Volatility (IV) from options markets with Realized Volatility (RV) from historical price data.

## 🎯 Overview

VRP Scanner is a production-ready system that:
- Fetches and stores historical candle data for equities and indices
- Calculates 30-day Realized Volatility (RV) using rolling window methodology
- Calculates 30-day At-The-Money (ATM) Implied Volatility (IV) using VIX-style constant-maturity construction
- Computes Volatility Risk Premium (VRP = IV - RV) with percentile rankings
- Provides RESTful API and web interface for data access
- Runs automated daily tasks using Celery Beat scheduler

## 🏗️ Architecture

The system is built as a microservices architecture with the following components:

### Services

1. **vrp_backend** - FastAPI backend service
   - RESTful API endpoints
   - Database migrations (Alembic)
   - Health checks and monitoring

2. **vrp_engine** - Celery worker and beat scheduler
   - Scheduled tasks for data collection and calculations
   - Historical data synchronization
   - RV and IV calculations
   - VRP computation

3. **vrp_client** - Streamlit frontend
   - Web interface for data visualization
   - Interactive dashboards

4. **vrp_shared** - Shared Python package
   - SQLAlchemy models
   - Common utilities

### Infrastructure

- **TimescaleDB** - PostgreSQL extension for time-series data
- **Redis** - Message broker and cache
- **Celery** - Distributed task queue
- **Flower** - Celery monitoring tool

## 📊 Features

### Data Collection
- **Daily Historical Data Sync**: Automatically syncs daily candle data from Upstox API V3
- **Instrument Management**: Daily refresh of NSE instrument data
- **Symbol Cache**: Redis-based caching for fast symbol-to-instrument mapping

### Volatility Calculations
- **30-Day Realized Volatility**: Rolling 30-day annualized standard deviation of log returns
- **30-Day ATM Implied Volatility**: Constant-maturity IV using variance interpolation (VIX-style)
- **VRP Metrics**: Ratio (IV/RV) and difference (IV-RV) calculations
- **RV Percentile**: Historical percentile ranking of current RV

### Scheduled Tasks
- **3:31 AM IST** - Refresh Upstox access token
- **6:15 AM IST** - Refresh NSE instruments
- **6:45 AM IST** - Sync daily historical candle data
- **7:00 AM IST** - Calculate 30-day realized volatility
- **7:15 AM IST** - Calculate 30-day ATM implied volatility
- **7:30 AM IST** - Calculate daily VRP metrics

## 🚀 Quick Start

### Prerequisites

- Docker and Docker Compose
- Upstox API credentials (API key, API secret, redirect URI)
- CSV file with symbols (placed in `data/` directory)

### Installation

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd vrp_scanner
   ```

2. **Set up environment variables**

   Create `.env` files for each service:

   **vrp_backend/.env**:
   ```env
   DB_HOST=timescaledb
   DB_PORT=5432
   DB_NAME=vrp_db
   DB_USER=vrp_user
   DB_PASSWORD=your_password
   REDIS_HOST=redis
   REDIS_PORT=6379
   REDIS_DB=0
   REDIS_PASSWORD=
   ```

   **vrp_engine/.env**:
   ```env
   DB_HOST=timescaledb
   DB_PORT=5432
   DB_NAME=vrp_db
   DB_USER=vrp_user
   DB_PASSWORD=your_password
   REDIS_HOST=redis
   REDIS_PORT=6379
   REDIS_DB=0
   REDIS_PASSWORD=
   UPSTOX_API_KEY=your_api_key
   UPSTOX_API_SECRET=your_api_secret
   UPSTOX_REDIRECT_URI=your_redirect_uri
   ```

3. **Prepare symbols CSV**

   Place your symbols CSV file in the `data/` directory. The file should have a "Symbol" column with symbol names (e.g., "RELIANCE", "TCS", "Nifty 50").

   Example: `data/LA-MOST-ACTIVE-UNDERLYING-27-Dec-2025.csv`

4. **Start services**
   ```bash
   docker-compose up -d
   ```

5. **Run database migrations**
   ```bash
   docker-compose exec backend alembic upgrade head
   ```

6. **Initialize database schema** (if needed)
   ```bash
   docker-compose exec backend python -m database.migrations init
   ```

### Verify Installation

- **Backend API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs
- **Frontend**: http://localhost:8501
- **Flower (Celery Monitor)**: http://localhost:5555
- **Redis**: localhost:6379
- **TimescaleDB**: localhost:5433

## 📖 Usage

### API Endpoints

#### Health Check
```bash
GET /health
```

#### Get VRP Data
```bash
GET /vrp/data?symbol=RELIANCE&limit=100
```

#### Get Historical Candle Data
```bash
GET /api/candle-data?instrument_key=NSE_EQ|INE002A01018&from_date=2025-01-01&to_date=2025-12-31
```

#### Get Realized Volatility
```bash
GET /api/rv-data?instrument_key=NSE_EQ|INE002A01018&from_date=2025-01-01&to_date=2025-12-31
```

### Manual Task Execution

You can manually trigger tasks using the test scripts:

```bash
# Test historical data sync
docker-compose exec engine python test/test_historical_data_sync.py

# Test RV calculation
docker-compose exec engine python test/test_rv_calculation.py

# Test ATM IV calculation
docker-compose exec engine python test/test_atm_iv_calculation.py

# Test VRP calculation
docker-compose exec engine python test/test_vrp_calculator.py
```

## 🗄️ Database Schema

### Tables

1. **instrument** - NSE instrument data
   - Stores equity, futures, options, and index instruments
   - Refreshed daily at 6:15 AM IST

2. **daily_candle_data** - Daily OHLCV candle data
   - TimescaleDB hypertable partitioned by timestamp
   - Stores open, high, low, close, volume, open interest

3. **realized_volatility_30day** - 30-day RV calculations
   - TimescaleDB hypertable partitioned by calculation_date
   - Stores RV, mean return, std return

4. **vrp_data** - VRP metrics
   - TimescaleDB hypertable partitioned by calculation_datetime
   - Stores IV, RV, VRP ratio, VRP difference, RV percentile

5. **credential** - Access tokens
   - Stores Upstox access tokens

## 🔧 Configuration

### Timezone
All timestamps use IST (Asia/Kolkata) timezone. Docker containers are configured with IST timezone.

### Redis Cache
- Symbol-to-instrument mapping cached with no expiration
- ATM IV values cached with 24-hour TTL

### TimescaleDB
- Hypertables for efficient time-series queries
- Compression enabled for data older than 90 days
- Chunk intervals optimized for query performance

## 📈 Data Flow

1. **Symbol CSV** → Redis cache (symbol → instrument_key mapping)
2. **Historical Data Sync** → Daily candle data → TimescaleDB
3. **RV Calculation** → 30-day rolling RV → TimescaleDB
4. **IV Calculation** → 30-day ATM IV → Redis cache
5. **VRP Calculation** → VRP metrics → TimescaleDB

## 🧪 Testing

Test scripts are available in `vrp_engine/test/`:

- `test_historical_data_sync.py` - Test historical data synchronization
- `test_rv_calculation.py` - Test realized volatility calculation
- `test_atm_iv_calculation.py` - Test ATM implied volatility calculation
- `test_vrp_calculator.py` - Test VRP calculation

## 📝 Development

### Project Structure

```
vrp_scanner/
├── vrp_backend/          # FastAPI backend service
│   ├── routes/           # API routes
│   ├── database/         # Database utilities and migrations
│   └── schemas/          # Pydantic schemas
├── vrp_engine/           # Celery worker and tasks
│   ├── utils/            # Utility modules
│   ├── test/             # Test scripts
│   └── connectors/       # Broker connectors
├── vrp_client/           # Streamlit frontend
├── vrp_shared/           # Shared models and utilities
└── data/                 # Symbols CSV files
```

### Local Development

1. **Install dependencies**
   ```bash
   cd vrp_backend && pip install -r requirements.txt
   cd ../vrp_engine && pip install -r requirements.txt
   cd ../vrp_shared && pip install -e .
   ```

2. **Set up local database** (optional, for local testing)
   ```bash
   # Use Docker Compose for infrastructure
   docker-compose up -d timescaledb redis
   ```

3. **Run migrations**
   ```bash
   cd vrp_backend
   alembic upgrade head
   ```

## 🔍 Monitoring

### Celery Tasks
- Monitor tasks via Flower: http://localhost:5555
- Check task logs: `docker-compose logs -f engine`

### Database
- Connect to TimescaleDB: `psql -h localhost -p 5433 -U vrp_user -d vrp_db`
- Check hypertables: `SELECT * FROM timescaledb_information.hypertables;`

### Redis
- Monitor Redis: `docker-compose exec redis redis-cli`
- Check cache keys: `KEYS symbol_to_instrument_key:*`

## 🐛 Troubleshooting

### Common Issues

1. **Database connection errors**
   - Ensure TimescaleDB is running: `docker-compose ps timescaledb`
   - Check credentials in `.env` files

2. **Redis connection errors**
   - Ensure Redis is healthy: `docker-compose ps redis`
   - Check Redis logs: `docker-compose logs redis`

3. **Task failures**
   - Check Celery worker logs: `docker-compose logs -f engine`
   - Verify Upstox API credentials
   - Check if symbols CSV file exists in `data/` directory

4. **Missing data**
   - Ensure scheduled tasks are running: Check Flower dashboard
   - Verify CSV file format (must have "Symbol" column)
   - Check Redis cache for symbol mappings

## 📚 Methodology

### Realized Volatility (RV)
- **Method**: Rolling 30-day annualized standard deviation of daily log returns
- **Formula**: `RV = std(ln(P_t / P_{t-1})) × √252`
- **Window**: 30 trading days

### Implied Volatility (IV)
- **Method**: Constant-maturity 30-day ATM IV using variance interpolation
- **Process**:
  1. Average call and put ATM IVs for each expiry
  2. Convert to variance × time: `Var_i = σ²_ATM,i × T_i`
  3. Interpolate variance across expiries to get 30-day variance
  4. Convert back to IV: `σ_30d = √(Var_30d / 30d)`

### Volatility Risk Premium (VRP)
- **VRP Ratio**: `IV / RV`
- **VRP Difference**: `IV - RV`
- **RV Percentile**: Current RV's percentile in historical distribution

## 🤝 Contributing

Contributions are welcome! Please follow these guidelines:

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## 📄 License

[Add your license here]

## 🙏 Acknowledgments

- Upstox API for market data
- TimescaleDB for time-series database capabilities
- Celery for distributed task processing

## 📧 Support

For issues and questions, please open an issue on GitHub.

---

**Note**: This system is designed for Indian markets (NSE) and uses IST timezone throughout. Ensure all timestamps and schedules are configured for IST.

