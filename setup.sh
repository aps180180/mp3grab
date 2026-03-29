#!/usr/bin/env bash
set -e

echo "==> Setting up yt-mp3-extractor"

python -m venv .venv
# Activate for the rest of this script
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "win32" || "$OSTYPE" == "cygwin" ]]; then
    source .venv/Scripts/activate
else
    source .venv/bin/activate
fi

pip install --upgrade pip -q
pip install -r requirements.txt -q

if ! command -v ffmpeg &>/dev/null; then
    echo ""
    echo "WARNING: ffmpeg not found on PATH."
    echo "  Windows: winget install Gyan.FFmpeg"
    echo "  macOS:   brew install ffmpeg"
    echo "  Linux:   sudo apt install ffmpeg"
    echo ""
else
    echo "ffmpeg: $(ffmpeg -version 2>&1 | head -1)" || true
fi

mkdir -p downloads data

if [ ! -f .env ]; then
    cp .env.example .env
    echo ".env created from .env.example"
fi

echo ""
echo "==> Setup complete!"
echo "    Activate: source .venv/bin/activate  (Linux/macOS)"
echo "              .venv/Scripts/activate      (Windows)"
echo "    Run:      python -m desktop.main"
