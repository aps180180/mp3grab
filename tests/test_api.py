import json
from unittest.mock import patch, MagicMock
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport


@pytest.fixture
def app():
    from api.main import create_app
    return create_app()


@pytest_asyncio.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


# ── Health ──────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_health_returns_ok(client) -> None:
    response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# ── POST /api/downloads — single video ──────────────────────────────────────

@pytest.mark.asyncio
async def test_start_download_invalid_url_returns_422(client, tmp_path) -> None:
    from extractor.exceptions import InvalidURLError
    with patch("api.routes.downloads.detect_url_type",
               side_effect=InvalidURLError("bad-url")), \
         patch("api.routes.downloads._DATA_FILE", tmp_path / "downloads.json"):
        response = await client.post(
            "/api/downloads",
            json={"url": "bad-url", "quality": 192, "format": "mp3"},
        )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_start_download_success_returns_id(client, tmp_path) -> None:
    with patch("api.routes.downloads.detect_url_type", return_value={"type": "video"}), \
         patch("api.routes.downloads._start_download_thread"), \
         patch("api.routes.downloads._DATA_FILE", tmp_path / "downloads.json"):
        response = await client.post(
            "/api/downloads",
            json={"url": "https://youtube.com/watch?v=abc", "quality": 192, "format": "mp3"},
        )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "pending"
    assert len(data["id"]) == 36  # UUID


@pytest.mark.asyncio
async def test_start_download_persists_to_json(client, tmp_path) -> None:
    json_path = tmp_path / "downloads.json"
    with patch("api.routes.downloads.detect_url_type", return_value={"type": "video"}), \
         patch("api.routes.downloads._start_download_thread"), \
         patch("api.routes.downloads._DATA_FILE", json_path):
        await client.post(
            "/api/downloads",
            json={"url": "https://youtube.com/watch?v=abc", "quality": 320, "format": "mp3"},
        )
    assert json_path.exists()
    saved = json.loads(json_path.read_text())
    entries = list(saved.values())
    assert len(entries) == 1
    assert entries[0]["quality"] == 320


# ── POST /api/downloads — playlist ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_start_playlist_returns_playlist_result(client, tmp_path) -> None:
    playlist_info = {
        "type": "playlist",
        "title": "My Playlist",
        "entries": [
            {"url": "https://youtube.com/watch?v=1", "title": "Song 1"},
            {"url": "https://youtube.com/watch?v=2", "title": "Song 2"},
        ],
    }
    with patch("api.routes.downloads.detect_url_type", return_value=playlist_info), \
         patch("api.routes.downloads._start_playlist_thread"), \
         patch("api.routes.downloads._DATA_FILE", tmp_path / "downloads.json"):
        response = await client.post(
            "/api/downloads",
            json={"url": "https://youtube.com/playlist?list=abc", "quality": 192, "format": "mp3"},
        )
    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "playlist"
    assert data["total"] == 2
    assert len(data["child_ids"]) == 2


@pytest.mark.asyncio
async def test_start_playlist_persists_playlist_and_children(client, tmp_path) -> None:
    json_path = tmp_path / "downloads.json"
    playlist_info = {
        "type": "playlist",
        "title": "My Playlist",
        "entries": [
            {"url": "https://youtube.com/watch?v=1", "title": "Song 1"},
            {"url": "https://youtube.com/watch?v=2", "title": "Song 2"},
        ],
    }
    with patch("api.routes.downloads.detect_url_type", return_value=playlist_info), \
         patch("api.routes.downloads._start_playlist_thread"), \
         patch("api.routes.downloads._DATA_FILE", json_path):
        await client.post(
            "/api/downloads",
            json={"url": "https://youtube.com/playlist?list=abc", "quality": 192, "format": "mp3"},
        )
    saved = json.loads(json_path.read_text())
    entries = list(saved.values())
    assert len(entries) == 3  # 1 playlist + 2 children
    playlist_entries = [e for e in entries if e.get("type") == "playlist"]
    assert len(playlist_entries) == 1
    assert playlist_entries[0]["total"] == 2
    assert len(playlist_entries[0]["child_ids"]) == 2


# ── GET /api/downloads/{id}/stream ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_stream_not_found_returns_404(client, tmp_path) -> None:
    with patch("api.routes.downloads._DATA_FILE", tmp_path / "downloads.json"):
        (tmp_path / "downloads.json").write_text("{}")
        response = await client.get("/api/downloads/nonexistent/stream")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_stream_completed_download_emits_event_and_closes(client, tmp_path) -> None:
    import uuid
    json_path = tmp_path / "downloads.json"
    dl_id = str(uuid.uuid4())
    entry = {
        "id": dl_id,
        "type": "download",
        "playlist_id": None,
        "url": "https://youtube.com/watch?v=abc",
        "status": "completed",
        "progress": 100.0,
        "speed": 0.0,
        "eta": 0,
        "title": "Test",
        "output_path": "/downloads/Test.mp3",
        "error": None,
        "format": "mp3",
        "quality": 192,
        "created_at": "2026-03-29T12:00:00",
    }
    json_path.write_text(json.dumps({dl_id: entry}))

    with patch("api.routes.downloads._DATA_FILE", json_path):
        response = await client.get(f"/api/downloads/{dl_id}/stream")

    assert response.status_code == 200
    assert "completed" in response.text
    assert dl_id in response.text


@pytest.mark.asyncio
async def test_stream_playlist_emits_event_and_closes(client, tmp_path) -> None:
    import uuid
    json_path = tmp_path / "downloads.json"
    pl_id = str(uuid.uuid4())
    entry = {
        "id": pl_id,
        "type": "playlist",
        "url": "https://youtube.com/playlist?list=abc",
        "title": "My Playlist",
        "total": 2,
        "completed": 2,
        "failed": 0,
        "status": "completed",
        "child_ids": [],
        "format": "mp3",
        "quality": 192,
        "created_at": "2026-03-29T12:00:00",
    }
    json_path.write_text(json.dumps({pl_id: entry}))

    with patch("api.routes.downloads._DATA_FILE", json_path):
        response = await client.get(f"/api/downloads/{pl_id}/stream")

    assert response.status_code == 200
    assert "completed" in response.text
    assert pl_id in response.text


@pytest.mark.asyncio
async def test_stream_playlist_completed_with_errors_closes(client, tmp_path) -> None:
    import uuid
    json_path = tmp_path / "downloads.json"
    pl_id = str(uuid.uuid4())
    entry = {
        "id": pl_id,
        "type": "playlist",
        "url": "https://youtube.com/playlist?list=abc",
        "title": "My Playlist",
        "total": 2,
        "completed": 1,
        "failed": 1,
        "status": "completed_with_errors",
        "child_ids": [],
        "format": "mp3",
        "quality": 192,
        "created_at": "2026-03-29T12:00:00",
    }
    json_path.write_text(json.dumps({pl_id: entry}))

    with patch("api.routes.downloads._DATA_FILE", json_path):
        response = await client.get(f"/api/downloads/{pl_id}/stream")

    assert response.status_code == 200
    assert "completed_with_errors" in response.text
