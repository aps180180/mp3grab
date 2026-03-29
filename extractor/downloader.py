from pathlib import Path
from typing import Callable, Optional

import yt_dlp

from .config import Config
from .exceptions import DownloadError, ExtractorError, InvalidURLError

_UNSUPPORTED_PHRASES = ("unsupported url", "unable to extract", "is not a valid url", "no video formats")


def detect_url_type(url: str) -> dict:
    """Return type info for *url* using a single yt-dlp flat-extract call.

    Returns:
        {"type": "video"} for single videos.
        {"type": "playlist", "title": str, "entries": [{"url": str, "title": str}]}

    Raises:
        InvalidURLError: if the URL is invalid or unsupported.
    """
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
            if info.get("_type") == "playlist":
                entries = [
                    {
                        "url": (
                            e.get("url")
                            or f"https://www.youtube.com/watch?v={e['id']}"
                        ),
                        "title": e.get("title", ""),
                    }
                    for e in (info.get("entries") or [])
                    if e
                ]
                return {
                    "type": "playlist",
                    "title": info.get("title", ""),
                    "entries": entries,
                }
            return {"type": "video"}
    except yt_dlp.utils.ExtractorError as exc:
        raise InvalidURLError(url) from exc
    except yt_dlp.utils.DownloadError as exc:
        raise InvalidURLError(url) from exc
    except InvalidURLError:
        raise
    except Exception as exc:
        raise InvalidURLError(url) from exc


def download_audio(
    url: str,
    config: Config,
    progress_callback: Optional[Callable[[dict], None]] = None,
) -> str:
    """Download audio from *url*, convert with ffmpeg, return output file path."""
    config.output_dir.mkdir(parents=True, exist_ok=True)

    def _progress_hook(d: dict) -> None:
        if progress_callback is None:
            return
        status = d.get("status")
        if status == "downloading":
            progress_callback({
                "status": "downloading",
                "downloaded_bytes": d.get("downloaded_bytes") or 0,
                "total_bytes": d.get("total_bytes") or d.get("total_bytes_estimate") or 0,
                "speed": d.get("speed") or 0,
                "eta": d.get("eta") or 0,
                "filename": d.get("filename", ""),
                "title": (d.get("info_dict") or {}).get("title", ""),
            })
        elif status == "finished":
            progress_callback({
                "status": "processing",
                "filename": d.get("filename", ""),
                "title": (d.get("info_dict") or {}).get("title", ""),
            })

    quality_str = str(config.default_quality)  # "0" means best for ffmpeg

    ydl_opts: dict = {
        "format": "bestaudio/best",
        "outtmpl": str(config.output_dir / "%(title)s.%(ext)s"),
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": config.default_format,
                "preferredquality": quality_str,
            }
        ],
        "progress_hooks": [_progress_hook],
        "quiet": True,
        "no_warnings": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if info is None:
                raise InvalidURLError(url)
            filename = ydl.prepare_filename(info)
            return str(Path(filename).with_suffix(f".{config.default_format}"))
    except yt_dlp.utils.ExtractorError as exc:
        msg = str(exc).lower()
        if any(phrase in msg for phrase in _UNSUPPORTED_PHRASES):
            raise InvalidURLError(url) from exc
        raise ExtractorError(str(exc)) from exc
    except yt_dlp.utils.DownloadError as exc:
        msg = str(exc).lower()
        if any(phrase in msg for phrase in _UNSUPPORTED_PHRASES):
            raise InvalidURLError(url) from exc
        raise DownloadError(str(exc)) from exc
    except Exception as exc:
        raise ExtractorError(str(exc)) from exc
