FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN pip install --no-cache-dir --upgrade pip

# Install shared package first (single source of truth for models)
COPY vrp_shared /vrp_shared
RUN pip install -e /vrp_shared

# Copy engine requirements and install
COPY vrp_engine/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy engine code
COPY vrp_engine/ .

# Default command (can be overridden in docker-compose.yml)
CMD ["celery", "-A", "celery_app", "worker", "--loglevel=info", "--concurrency=1", "--pool=solo"]


