import asyncio
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from extractor.config import Config
from extractor.downloader import download_audio
from extractor.exceptions import DownloadError, ExtractorError, InvalidURLError
from api.schemas import DownloadRequest, DownloadResult

router = APIRouter()

_DATA_FILE = Path("data/downloads.json")
_lock = threading.Lock()


# ── Store helpers ────────────────────────────────────────────────────────────

def _load() -> Dict[str, Any]:
    if not _DATA_FILE.exists():
        return {}
    with open(_DATA_FILE, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _save(data: Dict[str, Any]) -> None:
    _DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(_DATA_FILE, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)


def _update(download_id: str, fields: Dict[str, Any]) -> None:
    with _lock:
        data = _load()
        if download_id in data:
            data[download_id].update(fields)
            _save(data)


def _get(download_id: str) -> Optional[Dict[str, Any]]:
    with _lock:
        return _load().get(download_id)


# ── URL validation (synchronous, runs in executor) ──────────────────────────

def _validate_url(url: str) -> None:
    """Raises InvalidURLError if yt-dlp cannot extract info from *url*."""
    import yt_dlp

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "skip_download": True,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if info is None:
                raise InvalidURLError(url)
    except yt_dlp.utils.ExtractorError as exc:
        raise InvalidURLError(url) from exc
    except yt_dlp.utils.DownloadError as exc:
        raise InvalidURLError(url) from exc
    except InvalidURLError:
        raise
    except Exception as exc:
        raise InvalidURLError(url) from exc


# ── Background download ──────────────────────────────────────────────────────

def _run_download(download_id: str, url: str, quality: int, fmt: str) -> None:
    config = Config(default_quality=quality, default_format=fmt)

    def callback(data: Dict[str, Any]) -> None:
        fields: Dict[str, Any] = {"status": data["status"]}
        if data["status"] == "downloading":
            total = data.get("total_bytes") or 0
            downloaded = data.get("downloaded_bytes") or 0
            fields["progress"] = round((downloaded / total * 100) if total > 0 else 0.0, 1)
            fields["speed"] = data.get("speed") or 0.0
            fields["eta"] = data.get("eta") or 0
            if data.get("title"):
                fields["title"] = data["title"]
        _update(download_id, fields)

    try:
        output_path = download_audio(url, config, callback)
        _update(download_id, {
            "status": "completed",
            "progress": 100.0,
            "output_path": output_path,
        })
    except (InvalidURLError, DownloadError, ExtractorError) as exc:
        _update(download_id, {"status": "error", "error": str(exc)})
    except Exception as exc:
        _update(download_id, {"status": "error", "error": str(exc)})


def _start_download_thread(download_id: str, url: str, quality: int, fmt: str) -> None:
    thread = threading.Thread(
        target=_run_download,
        args=(download_id, url, quality, fmt),
        daemon=True,
    )
    thread.start()


# ── Routes ──────────────────────────────────────────────────────────────────

@router.post("/downloads", response_model=DownloadResult)
async def start_download(request: DownloadRequest) -> DownloadResult:
    loop = asyncio.get_event_loop()
    try:
        await loop.run_in_executor(None, _validate_url, request.url)
    except InvalidURLError:
        raise HTTPException(status_code=422, detail=f"Invalid or unsupported URL: {request.url}")

    download_id = str(uuid.uuid4())
    entry: Dict[str, Any] = {
        "id": download_id,
        "url": request.url,
        "status": "pending",
        "progress": 0.0,
        "speed": 0.0,
        "eta": 0,
        "title": "",
        "output_path": None,
        "error": None,
        "format": request.format,
        "quality": request.quality,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    with _lock:
        data = _load()
        data[download_id] = entry
        _save(data)

    _start_download_thread(download_id, request.url, request.quality, request.format)
    return DownloadResult(id=download_id, status="pending", url=request.url)


@router.get("/downloads/{download_id}/stream")
async def stream_progress(download_id: str) -> StreamingResponse:
    if _get(download_id) is None:
        raise HTTPException(status_code=404, detail="Download not found")

    async def _generate():
        while True:
            entry = _get(download_id)
            if entry is None:
                yield f"data: {json.dumps({'error': 'not found'})}\n\n"
                break
            yield f"data: {json.dumps(entry)}\n\n"
            if entry["status"] in ("completed", "error"):
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(
        _generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
