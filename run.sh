#!/usr/bin/env bash
# palm-birds one-command setup + run:   ./run.sh
# Creates .venv if missing, installs requirements if needed, then launches.
set -e
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
    echo "[palm-birds] creating virtualenv (.venv)..."
    python3 -m venv .venv
fi

if ! .venv/bin/python -c "import cv2, mediapipe, numpy, pygame" 2>/dev/null; then
    echo "[palm-birds] installing dependencies into .venv..."
    .venv/bin/pip install --quiet --upgrade pip
    .venv/bin/pip install --quiet -r requirements.txt
fi

exec .venv/bin/python main.py
