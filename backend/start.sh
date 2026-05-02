#!/bin/bash
# TrustEngine Backend Start Script
# Production-ready server startup for TrustEngine API
# 
# Usage: bash start.sh
# 
# Environment variables:
#   API_PORT - Server port (default: 8001)
#   WARM_MODELS_ON_STARTUP - Preload models (default: false)
#   LOG_LEVEL - Logging level (default: info)

set -e

echo "╔════════════════════════════════════════════════════════╗"
echo "║       TrustEngine API - Production Backend             ║"
echo "║        Version 2.0.0 - Real Working Code               ║"
echo "╚════════════════════════════════════════════════════════╝"
echo ""

# Determine virtual environment
if [ -d "venv" ]; then
    echo "✓ Activating virtual environment..."
    source venv/bin/activate
elif [ -d ".venv" ]; then
    echo "✓ Activating virtual environment..."
    source .venv/bin/activate
else
    echo "⚠ No virtual environment found"
    echo "  Create one with: python -m venv venv && source venv/bin/activate"
fi

# Initialize database
echo "✓ Initializing database..."
python -c "from db.database import init_db; init_db(); print('Database ready')"

# Set defaults
PORT=${API_PORT:-8001}
WORKERS=${WORKERS:-2}
LOG_LEVEL=${LOG_LEVEL:-info}

echo ""
echo "Starting API server..."
echo "  Host:       127.0.0.1"
echo "  Port:       $PORT"
echo "  Workers:    $WORKERS"
echo "  Log Level:  $LOG_LEVEL"
echo ""
echo "Server running at: http://127.0.0.1:$PORT"
echo "Health check:      http://127.0.0.1:$PORT/api/v1/healthz"
echo ""

# Start uvicorn with production settings
exec uvicorn main:app \
    --host 127.0.0.1 \
    --port "$PORT" \
    --workers "$WORKERS" \
    --log-level "$LOG_LEVEL" \
    --timeout-keep-alive 60
