from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from api.routes.downloads import router as downloads_router

_FRONTEND = Path(__file__).parent.parent / "frontend" / "index.html"


def create_app() -> FastAPI:
    app = FastAPI(title="yt-mp3-extractor", version="1.0.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(downloads_router, prefix="/api")

    @app.get("/api/health")
    async def health():
        return {"status": "ok"}

    @app.get("/")
    async def serve_frontend():
        return FileResponse(_FRONTEND)

    return app


app = create_app()
