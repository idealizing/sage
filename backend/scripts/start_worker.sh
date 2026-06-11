#!/bin/bash
# RAG Worker startup script

cd "$(dirname "$0")/.."

# Check if virtualenv exists
if [ ! -d ".venv" ]; then
    echo "Error: Virtual environment not found"
    exit 1
fi

# Activate virtualenv
source .venv/bin/activate

# Run worker
echo "Starting RAG Worker..."
python -m sage.modules.knowledge.worker