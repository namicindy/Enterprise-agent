#!/bin/bash

# start.sh — Container startup script

#
# This script runs when the Docker container starts.
# It does 4 things in order:
#   1. Starts Qdrant in the background (&)
#   2. Waits for Qdrant to be ready (otherwise the ETL pipeline fails)
#   3. Creates the SQLite DB and fills Qdrant (first run only)
#   4. Starts the FastAPI API on port 7860 (foreground process)

set -e  # Stop the script if any command fails

echo "════════════════════════════════════════════════"
echo " Starting the Multi-Modal Enterprise Agent"
echo "════════════════════════════════════════════════"

#  1. Start Qdrant in the background 
echo " [1/4] Starting Qdrant..."
qdrant --storage-dir /app/qdrant_storage > /app/qdrant.log 2>&1 &
QDRANT_PID=$!

#  2. Wait for Qdrant to be ready 
echo " [2/4] Waiting for Qdrant (port 6333)..."
for i in $(seq 1 30); do
    if curl -sf http://localhost:6333/collections > /dev/null 2>&1; then
        echo " Qdrant is ready!"
        break
    fi
    sleep 1
done

# 3. Create the SQLite database if it doesn't exist
if [ ! -f /app/database/financial_data.db ]; then
    echo "  [3/4] Creating SQLite database..."
    python database/create_database.py
fi

#  4. Fill Qdrant if the collection is empty 
COLLECTION_INFO=$(curl -s http://localhost:6333/collections/enterprise_docs 2>/dev/null || echo "")
if [[ "$COLLECTION_INFO" != *"\"status\":\"ok\""* ]]; then
    echo " [3/4] Empty Qdrant collection → running the ETL pipeline..."
    echo "   (This can take 2-3 minutes on first startup)"
    python phase1_etl/etl_pipeline.py
else
    echo " [3/4] Qdrant collection already filled, ETL skipped"
fi

# 5. Start the FastAPI API (foreground = main process) 
echo " [4/4] Starting the FastAPI API on port 7860..."
exec uvicorn phase3_api.main:app --host 0.0.0.0 --port 7860