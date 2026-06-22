#!/bin/bash
# MindSpider Web App Launcher (Linux/Mac)
# Starts Redis check, Celery worker, and Flask server

set -e

# Go to project root (parent of MindSpider directory)
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR/.."

echo "================================================"
echo "  MindSpider Web App Launcher"
echo "================================================"
echo ""

# Check Redis
echo "[1/3] Checking Redis..."
if ! redis-cli ping > /dev/null 2>&1; then
    echo "  Redis not running. Attempting to start..."
    redis-server --daemonize yes 2>/dev/null || true
    sleep 2
    if ! redis-cli ping > /dev/null 2>&1; then
        echo "  WARNING: Cannot start Redis. Continuing without it."
    else
        echo "  Redis OK."
    fi
else
    echo "  Redis OK."
fi

# Start Celery worker
echo ""
echo "[2/3] Starting Celery worker..."
celery -A MindSpider.webapp.celery_app worker \
    --pool=solo \
    -Q crawl,export,celery \
    -l info \
    &
CELERY_PID=$!
echo "  Celery worker started (PID: $CELERY_PID)."

# Start Flask
echo ""
echo "[3/3] Starting Flask server..."
echo ""
echo "================================================"
echo "  MindSpider Web App is running:"
echo "  Frontend + API: http://localhost:8080"
echo "================================================"
echo ""

cleanup() {
    echo ""
    echo "Shutting down..."
    kill $CELERY_PID 2>/dev/null || true
    exit 0
}
trap cleanup INT TERM

python -m MindSpider.webapp.run
