import asyncio
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Union

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from extractor.config import Config
from extractor.downloader import download_audio, detect_url_type
from extractor.exceptions import InvalidURLError
from api.schemas import DownloadRequest, DownloadResult, PlaylistResult

router = APIRouter()

_DATA_FILE = Path("data/downloads.json")
_lock = threading.Lock()
_TERMINAL_STATUSES = {"completed", "error", "completed_with_errors"}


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


def _update(entry_id: str, fields: Dict[str, Any]) -> None:
    with _lock:
        data = _load()
        if entry_id in data:
            data[entry_id].update(fields)
            _save(data)


def _get(entry_id: str) -> Any:
    with _lock:
        return _load().get(entry_id)


# ── Background download (single video) ──────────────────────────────────────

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
    except Exception as exc:
        _update(download_id, {"status": "error", "error": str(exc)})


def _start_download_thread(download_id: str, url: str, quality: int, fmt: str) -> None:
    thread = threading.Thread(
        target=_run_download,
        args=(download_id, url, quality, fmt),
        daemon=True,
    )
    thread.start()


# ── Background download (playlist) ──────────────────────────────────────────

def _run_playlist_thread(playlist_id: str) -> None:
    playlist = _get(playlist_id)
    if not playlist:
        return

    _update(playlist_id, {"status": "downloading"})

    for child_id in playlist["child_ids"]:
        child = _get(child_id)
        if not child:
            continue
        _run_download(child_id, child["url"], child["quality"], child["format"])
        child = _get(child_id)
        with _lock:
            data = _load()
            pl = data[playlist_id]
            if child and child["status"] == "completed":
                pl["completed"] = pl.get("completed", 0) + 1
            else:
                pl["failed"] = pl.get("failed", 0) + 1
            _save(data)

    with _lock:
        data = _load()
        pl = data[playlist_id]
        failed = pl.get("failed", 0)
        total = pl["total"]
        if failed == total:
            pl["status"] = "error"
        elif failed > 0:
            pl["status"] = "completed_with_errors"
        else:
            pl["status"] = "completed"
        _save(data)


def _start_playlist_thread(playlist_id: str) -> None:
    thread = threading.Thread(
        target=_run_playlist_thread,
        args=(playlist_id,),
        daemon=True,
    )
    thread.start()


# ── Routes ──────────────────────────────────────────────────────────────────

@router.post("/downloads")
async def start_download(request: DownloadRequest) -> Union[DownloadResult, PlaylistResult]:
    loop = asyncio.get_running_loop()
    try:
        url_info = await loop.run_in_executor(None, detect_url_type, request.url)
    except InvalidURLError:
        raise HTTPException(status_code=422, detail=f"Invalid or unsupported URL: {request.url}")

    now = datetime.now(timezone.utc).isoformat()

    if url_info["type"] == "playlist":
        playlist_id = str(uuid.uuid4())
        entries = url_info["entries"]
        child_ids = [str(uuid.uuid4()) for _ in entries]

        with _lock:
            data = _load()
            data[playlist_id] = {
                "id": playlist_id,
                "type": "playlist",
                "url": request.url,
                "title": url_info.get("title", ""),
                "total": len(entries),
                "completed": 0,
                "failed": 0,
                "status": "pending",
                "child_ids": child_ids,
                "format": request.format,
                "quality": request.quality,
                "created_at": now,
            }
            for child_id, entry in zip(child_ids, entries):
                data[child_id] = {
                    "id": child_id,
                    "type": "download",
                    "playlist_id": playlist_id,
                    "url": entry["url"],
                    "status": "pending",
                    "progress": 0.0,
                    "speed": 0.0,
                    "eta": 0,
                    "title": entry.get("title", ""),
                    "output_path": None,
                    "error": None,
                    "format": request.format,
                    "quality": request.quality,
                    "created_at": now,
                }
            _save(data)

        _start_playlist_thread(playlist_id)
        return PlaylistResult(
            id=playlist_id,
            status="pending",
            url=request.url,
            type="playlist",
            total=len(entries),
            child_ids=child_ids,
        )

    # Single video
    download_id = str(uuid.uuid4())
    with _lock:
        data = _load()
        data[download_id] = {
            "id": download_id,
            "type": "download",
            "playlist_id": None,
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
            "created_at": now,
        }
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
            if entry["status"] in _TERMINAL_STATUSES:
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
