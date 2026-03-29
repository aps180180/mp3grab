"""Desktop entry point: starts the FastAPI server in a daemon thread, then
opens a pywebview window pointing at http://127.0.0.1:{port}/.
"""
import sys
import threading
import time
import urllib.request
from urllib.error import URLError

import uvicorn
import webview

from extractor.config import get_config


def _wait_for_server(port: int, timeout: float = 15.0) -> bool:
    url = f"http://127.0.0.1:{port}/api/health"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            urllib.request.urlopen(url, timeout=1)
            return True
        except (URLError, OSError):
            time.sleep(0.2)
    return False


def _run_server(port: int) -> None:
    from api.main import create_app
    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="error")


def main() -> None:
    config = get_config()
    port = config.api_port

    server_thread = threading.Thread(target=_run_server, args=(port,), daemon=True)
    server_thread.start()

    if not _wait_for_server(port):
        print(f"ERROR: API server did not start on port {port}", file=sys.stderr)
        sys.exit(1)

    window = webview.create_window(
        title="yt-mp3-extractor",
        url=f"http://127.0.0.1:{port}/",
        width=960,
        height=700,
        min_size=(700, 520),
    )

    # Inject API base URL so frontend JS can use window.__API_BASE__
    def _on_loaded():
        window.evaluate_js(f"window.__API_BASE__ = 'http://127.0.0.1:{port}';")

    window.events.loaded += _on_loaded
    webview.start(debug=False)


if __name__ == "__main__":
    main()
