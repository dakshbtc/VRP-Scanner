# VRP Backend API

FastAPI backend for the VRP Scanner system.

## Quick Start

### Option 1: Using the start script
```bash
./start.sh
```

### Option 2: Using Python
```bash
python main.py
```

### Option 3: Using uvicorn directly
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## Server URLs

Once started, the API will be available at:
- **API Base**: http://localhost:8000
- **API Docs (Swagger)**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **Health Check**: http://localhost:8000/health

## Environment Variables

Make sure to set up your `.env` file (see `ENV_SETUP.md` in project root):
- `REDIS_HOST` - Redis hostname (localhost for local, redis for Docker)
- `REDIS_PORT` - Redis port (default: 6379)
- `DB_HOST` - Database hostname
- `DB_PORT` - Database port

## API Endpoints

### Health Check
```bash
GET /health
```

### Trigger VRP Scan
```bash
POST /api/v1/vrp/scan
Content-Type: application/json

{
  "symbols": ["NSE:RELIANCE", "NSE:TCS"],
  "lookback_days": 30
}
```

### Check Task Status
```bash
GET /api/v1/vrp/task/{task_id}
```

### Get VRP Data
```bash
GET /api/v1/vrp/data?symbol=NSE:RELIANCE&limit=100
```

## Development

For development with auto-reload:
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## Production

For production, use a proper ASGI server like:
```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4
```

Or use gunicorn with uvicorn workers:
```bash
gunicorn main:app -w 4 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
```

