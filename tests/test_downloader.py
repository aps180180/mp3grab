from pathlib import Path
from unittest.mock import MagicMock, patch, call
import pytest
import yt_dlp

from extractor.config import Config
from extractor.downloader import download_audio, detect_url_type
from extractor.exceptions import InvalidURLError, DownloadError, ExtractorError


@pytest.fixture
def config(tmp_path: Path) -> Config:
    return Config(output_dir=tmp_path, default_quality=192, default_format="mp3")


def _mock_ydl(mock_cls: MagicMock, title: str = "Test Video", ext: str = "webm", out_dir: str = "/tmp") -> MagicMock:
    """Helper: configure MockYDL to return a fake successful extraction."""
    instance = MagicMock()
    mock_cls.return_value.__enter__.return_value = instance
    instance.extract_info.return_value = {"title": title, "ext": ext, "id": "abc123"}
    instance.prepare_filename.return_value = f"{out_dir}/{title}.{ext}"
    return instance


class TestDownloadAudio:
    def test_returns_path_with_target_extension(self, config: Config) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            _mock_ydl(MockYDL, out_dir=str(config.output_dir))
            result = download_audio("https://youtube.com/watch?v=abc", config)
        assert result.endswith(".mp3")

    def test_calls_extract_info_with_url(self, config: Config) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            instance = _mock_ydl(MockYDL, out_dir=str(config.output_dir))
            download_audio("https://youtube.com/watch?v=abc", config)
        instance.extract_info.assert_called_once_with(
            "https://youtube.com/watch?v=abc", download=True
        )

    def test_ydl_opts_include_ffmpeg_postprocessor(self, config: Config) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            _mock_ydl(MockYDL, out_dir=str(config.output_dir))
            download_audio("https://youtube.com/watch?v=abc", config)
        opts = MockYDL.call_args[0][0]
        pp = opts["postprocessors"][0]
        assert pp["key"] == "FFmpegExtractAudio"
        assert pp["preferredcodec"] == "mp3"
        assert pp["preferredquality"] == "192"

    def test_quality_zero_maps_to_zero_string(self, tmp_path: Path) -> None:
        cfg = Config(output_dir=tmp_path, default_quality=0, default_format="mp3")
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            _mock_ydl(MockYDL, out_dir=str(tmp_path))
            download_audio("https://youtube.com/watch?v=abc", cfg)
        opts = MockYDL.call_args[0][0]
        assert opts["postprocessors"][0]["preferredquality"] == "0"

    def test_extractor_error_with_unsupported_url_raises_invalid_url(self, config: Config) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            instance = MagicMock()
            MockYDL.return_value.__enter__.return_value = instance
            instance.extract_info.side_effect = yt_dlp.utils.ExtractorError(
                "Unsupported URL: not-a-video", expected=True
            )
            with pytest.raises(InvalidURLError):
                download_audio("not-a-url", config)

    def test_download_error_raises_download_error(self, config: Config) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            instance = MagicMock()
            MockYDL.return_value.__enter__.return_value = instance
            instance.extract_info.side_effect = yt_dlp.utils.DownloadError(
                "ERROR: Network failure"
            )
            with pytest.raises(DownloadError):
                download_audio("https://youtube.com/watch?v=abc", config)

    def test_download_error_with_unsupported_url_raises_invalid_url(self, config: Config) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            instance = MagicMock()
            MockYDL.return_value.__enter__.return_value = instance
            instance.extract_info.side_effect = yt_dlp.utils.DownloadError(
                "ERROR: Unsupported URL: https://example.com"
            )
            with pytest.raises(InvalidURLError):
                download_audio("https://example.com", config)

    def test_generic_exception_raises_extractor_error(self, config: Config) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            instance = MagicMock()
            MockYDL.return_value.__enter__.return_value = instance
            instance.extract_info.side_effect = RuntimeError("unexpected crash")
            with pytest.raises(ExtractorError):
                download_audio("https://youtube.com/watch?v=abc", config)

    def test_progress_callback_receives_downloading_and_processing_events(
        self, config: Config
    ) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            _mock_ydl(MockYDL, out_dir=str(config.output_dir))
            events: list[dict] = []
            download_audio("https://youtube.com/watch?v=abc", config, lambda d: events.append(d))

            hook = MockYDL.call_args[0][0]["progress_hooks"][0]
            hook({
                "status": "downloading",
                "downloaded_bytes": 500,
                "total_bytes": 1000,
                "speed": 50000,
                "eta": 10,
                "filename": "test.webm",
                "info_dict": {"title": "Test Video"},
            })
            hook({
                "status": "finished",
                "filename": "test.webm",
                "info_dict": {"title": "Test Video"},
            })

        assert any(e["status"] == "downloading" for e in events)
        assert any(e["status"] == "processing" for e in events)

    def test_progress_callback_none_does_not_crash(self, config: Config) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            _mock_ydl(MockYDL, out_dir=str(config.output_dir))
            # Should not raise even with no callback
            download_audio("https://youtube.com/watch?v=abc", config, None)


class TestDetectUrlType:
    def test_returns_video_for_single_video(self) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            instance = MagicMock()
            MockYDL.return_value.__enter__.return_value = instance
            instance.extract_info.return_value = {"title": "Test", "id": "abc"}
            result = detect_url_type("https://youtube.com/watch?v=abc")
        assert result == {"type": "video"}

    def test_returns_playlist_info_with_entries(self) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            instance = MagicMock()
            MockYDL.return_value.__enter__.return_value = instance
            instance.extract_info.return_value = {
                "_type": "playlist",
                "title": "My Playlist",
                "entries": [
                    {"url": "https://youtube.com/watch?v=1", "title": "Song 1"},
                    {"url": "https://youtube.com/watch?v=2", "title": "Song 2"},
                ],
            }
            result = detect_url_type("https://youtube.com/playlist?list=PL123")
        assert result["type"] == "playlist"
        assert result["title"] == "My Playlist"
        assert len(result["entries"]) == 2
        assert result["entries"][0] == {"url": "https://youtube.com/watch?v=1", "title": "Song 1"}

    def test_playlist_entry_without_url_uses_id(self) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            instance = MagicMock()
            MockYDL.return_value.__enter__.return_value = instance
            instance.extract_info.return_value = {
                "_type": "playlist",
                "title": "Playlist",
                "entries": [{"id": "abc123", "title": "Song"}],
            }
            result = detect_url_type("https://youtube.com/playlist?list=PL123")
        assert result["entries"][0]["url"] == "https://www.youtube.com/watch?v=abc123"

    def test_raises_invalid_url_when_info_is_none(self) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            instance = MagicMock()
            MockYDL.return_value.__enter__.return_value = instance
            instance.extract_info.return_value = None
            with pytest.raises(InvalidURLError):
                detect_url_type("bad-url")

    def test_raises_invalid_url_on_extractor_error(self) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            instance = MagicMock()
            MockYDL.return_value.__enter__.return_value = instance
            instance.extract_info.side_effect = yt_dlp.utils.ExtractorError(
                "Unsupported URL", expected=True
            )
            with pytest.raises(InvalidURLError):
                detect_url_type("bad-url")

    def test_raises_invalid_url_on_download_error(self) -> None:
        with patch("extractor.downloader.yt_dlp.YoutubeDL") as MockYDL:
            instance = MagicMock()
            MockYDL.return_value.__enter__.return_value = instance
            instance.extract_info.side_effect = yt_dlp.utils.DownloadError("ERROR: bad")
            with pytest.raises(InvalidURLError):
                detect_url_type("bad-url")
