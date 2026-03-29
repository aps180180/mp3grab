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


# ── POST /api/downloads ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_start_download_invalid_url_returns_422(client, tmp_path) -> None:
    from extractor.exceptions import InvalidURLError
    with patch("api.routes.downloads._validate_url",
               side_effect=InvalidURLError("bad-url")), \
         patch("api.routes.downloads._DATA_FILE", tmp_path / "downloads.json"):
        response = await client.post(
            "/api/downloads",
            json={"url": "bad-url", "quality": 192, "format": "mp3"},
        )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_start_download_success_returns_id(client, tmp_path) -> None:
    with patch("api.routes.downloads._validate_url"), \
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
    with patch("api.routes.downloads._validate_url"), \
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
    body = response.text
    assert "completed" in body
    assert dl_id in body
