class ExtractorError(Exception):
    """Base exception for all extractor errors."""


class InvalidURLError(ExtractorError):
    def __init__(self, url: str) -> None:
        self.url = url
        super().__init__(f"Invalid or unsupported URL: {url}")


class DownloadError(ExtractorError):
    """Network failure, private video, geo-blocked, or removed video."""


class FFmpegNotFoundError(ExtractorError):
    """ffmpeg binary is not installed or not on PATH."""
