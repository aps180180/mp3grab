from typing import Literal, Optional
from pydantic import BaseModel


class DownloadRequest(BaseModel):
    url: str
    quality: int = 192
    format: str = "mp3"


class DownloadResult(BaseModel):
    id: str
    status: str
    url: str


class DownloadProgress(BaseModel):
    id: str
    url: str
    status: str
    progress: float = 0.0
    speed: float = 0.0
    eta: int = 0
    title: str = ""
    output_path: Optional[str] = None
    error: Optional[str] = None
    format: str = "mp3"
    quality: int = 192
    created_at: str


class PlaylistResult(BaseModel):
    id: str
    status: str
    url: str
    type: Literal["playlist"]
    total: int
    child_ids: list[str]
