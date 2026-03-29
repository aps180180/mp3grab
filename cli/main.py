from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)

from extractor.config import Config
from extractor.downloader import download_audio
from extractor.exceptions import DownloadError, ExtractorError, InvalidURLError

console = Console()


@click.group()
def cli() -> None:
    """yt-mp3-extractor — download YouTube audio from the terminal."""


@cli.command()
@click.argument("url")
@click.option(
    "--quality", "-q",
    default="192",
    type=click.Choice(["320", "256", "192", "128", "0"]),
    show_default=True,
    help="Audio bitrate in kbps. Use 0 for best available.",
)
@click.option(
    "--format", "-f", "fmt",
    default="mp3",
    type=click.Choice(["mp3", "m4a", "ogg", "wav"]),
    show_default=True,
    help="Output audio format.",
)
@click.option(
    "--output", "-o",
    default="downloads",
    type=click.Path(),
    show_default=True,
    help="Destination directory for the audio file.",
)
def download(url: str, quality: str, fmt: str, output: str) -> None:
    """Download audio from YouTube URL."""
    config = Config(
        default_quality=int(quality),
        default_format=fmt,
        output_dir=Path(output),
    )

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description:<50}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TransferSpeedColumn(),
        TimeRemainingColumn(),
        console=console,
        transient=True,
    ) as progress:
        task_id = progress.add_task("Starting...", total=100)

        def _callback(data: dict) -> None:
            status = data.get("status")
            if status == "downloading":
                total = data.get("total_bytes") or 0
                downloaded = data.get("downloaded_bytes") or 0
                pct = (downloaded / total * 100) if total > 0 else 0
                title = (data.get("title") or "Downloading")[:50]
                progress.update(task_id, completed=pct, description=title)
            elif status == "processing":
                progress.update(task_id, completed=99, description="Converting...")

        try:
            output_path = download_audio(url, config, _callback)
            progress.update(task_id, completed=100, description="Done!")

        except InvalidURLError as exc:
            console.print(f"\n[red bold]Invalid URL:[/red bold] {exc}")
            raise SystemExit(1)
        except DownloadError as exc:
            console.print(f"\n[red bold]Download failed:[/red bold] {exc}")
            raise SystemExit(1)
        except ExtractorError as exc:
            console.print(f"\n[red bold]Extractor error:[/red bold] {exc}")
            raise SystemExit(1)

    console.print(f"\n[green bold]Saved:[/green bold] {output_path}")


if __name__ == "__main__":
    cli()
