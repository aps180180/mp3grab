# yt-mp3-extractor

Desktop app + CLI for downloading YouTube audio.

## Setup
```bash
bash setup.sh
source .venv/bin/activate   # Linux/macOS
# or
.venv\Scripts\activate      # Windows
```

## Run
```bash
python -m desktop.main                              # opens desktop window
python -m cli.main download <URL>                   # CLI only
python -m cli.main download <URL> --quality 320 --format m4a
pytest tests/ -v                                    # run tests
```

## Architecture
- `extractor/` — core: yt-dlp wrapper, config, exceptions
- `api/` — FastAPI: `/api/downloads` REST + SSE; `GET /` serves frontend
- `desktop/` — starts API in thread, opens pywebview window
- `cli/` — Click+Rich CLI, calls extractor directly
- `frontend/index.html` — single-file SPA loaded by pywebview

## Requirements
- Python 3.11+
- ffmpeg on PATH (`winget install Gyan.FFmpeg` on Windows)
- Windows 11: Edge WebView2 Runtime (pre-installed)

## Data
- `data/downloads.json` — persists download history
- `downloads/` — output audio files
