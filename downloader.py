from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse
from typing import Any, Callable
import threading
import time

import imageio_ffmpeg
import yt_dlp
from mega_client import MegaClient


MEGA_FORMAT_LABEL = "Original file (MEGA)"
MEGA_FOLDER_FORMAT_LABEL = "Original files (MEGA folder)"


FORMAT_CHOICES = {
    "Best available": "bestvideo*+bestaudio/best",
    "Up to 2160p (4K)": "bestvideo[height<=2160]+bestaudio/best[height<=2160]/best",
    "Up to 1080p": "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
    "Up to 720p": "bestvideo[height<=720]+bestaudio/best[height<=720]/best",
    "Audio only (MP3)": "bestaudio/best",
}


def is_mega_url(url: str) -> bool:
    """Return whether a URL is a public MEGA file or folder link."""
    try:
        host = (urlparse(url.strip()).hostname or "").lower().rstrip(".")
    except ValueError:
        return False
    return host in {"mega.nz", "www.mega.nz", "mega.co.nz", "www.mega.co.nz"}


def is_mega_folder_url(url: str) -> bool:
    """Return whether a public MEGA URL points to a folder."""
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return False
    return parsed.path.rstrip("/").lower().startswith("/folder/") or parsed.fragment.startswith(("F!", "!F!"))


def is_itv_url(url: str) -> bool:
    """Return whether a URL belongs to ITV/ITVX."""
    try:
        host = (urlparse(url.strip()).hostname or "").lower().rstrip(".")
    except ValueError:
        return False
    return host == "itv.com" or host.endswith(".itv.com") or host == "itv.co.uk" or host.endswith(".itv.co.uk")


def normalize_source_url(url: str) -> str:
    """Translate current ITVX /watch links to the legacy path yt-dlp's ITV extractor matches."""
    value = url.strip()
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower().rstrip(".")
    if host in {"itv.com", "www.itv.com"}:
        parts = [part for part in parsed.path.split("/") if part]
        # Current ITVX episode URLs: /watch/<programme-slug>/<programme-id>/<episode-id>
        if len(parts) == 4 and parts[0].lower() == "watch":
            slug, _programme_id, episode_id = parts[1:]
            if slug and episode_id:
                return parsed._replace(path=f"/hub/{slug}/{episode_id}").geturl()
    return value


def validate_url(url: str) -> str:
    value = url.strip()
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Enter a complete HTTP or HTTPS URL.")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing embedded usernames or passwords are not accepted.")
    return value


def _base_options() -> dict[str, Any]:
    return {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "ffmpeg_location": imageio_ffmpeg.get_ffmpeg_exe(),
        "socket_timeout": 20,
        "retries": 3,
        "fragment_retries": 3,
        # Fetch independent HLS/DASH fragments in parallel instead of serially.
        "concurrent_fragment_downloads": 8,
    }


def inspect_media(url: str) -> dict[str, Any]:
    url = validate_url(url)
    if is_mega_url(url):
        with MegaClient() as client:
            if is_mega_folder_url(url):
                folder = client.get_folder_info(url)
                nodes = list(folder.nodes)
                files = [node for node in nodes if node.is_file]
                video_exts = {".3g2", ".3gp", ".asf", ".avi", ".flv", ".m2ts", ".m4v", ".mkv", ".mov", ".mp4", ".mpeg", ".mpg", ".mts", ".mxf", ".ogv", ".ts", ".vob", ".webm", ".wmv"}
                videos = [node for node in files if Path(node.name or "").suffix.lower() in video_exts]
                return {
                    "title": getattr(folder, "name", None) or "MEGA folder",
                    "extractor": "MEGA_FOLDER",
                    "uploader": "",
                    "duration": None,
                    "duration_text": "Folder",
                    "webpage_url": url,
                    "formats": [],
                    "file_count": len(files),
                    "video_count": len(videos),
                    "is_live": False,
                }
            info = client.get_file_info(url)
        return {
            "title": info.name or "MEGA file",
            "extractor": "MEGA",
            "uploader": "",
            "duration": None,
            "duration_text": "Not applicable",
            "webpage_url": url,
            "formats": [{
                "format_id": "original",
                "ext": Path(info.name or "").suffix.lstrip(".") or "original",
                "resolution": "Original file",
                "filesize": info.size,
                "vcodec": None,
                "acodec": None,
            }],
            "is_live": False,
        }

    url = normalize_source_url(url)
    options = _base_options() | {"skip_download": True}
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError as exc:
        if is_itv_url(url) and "unsupported url" in str(exc).lower():
            raise ValueError(
                "ITVX URL detected, but the ITV extractor could not retrieve this programme using "
                "the legacy ITV page route. The programme may be region-restricted or "
                "use a protected stream."
            ) from exc
        raise

    formats = []
    for item in info.get("formats") or []:
        if not item.get("url"):
            continue
        formats.append({
            "format_id": item.get("format_id", "?"),
            "ext": item.get("ext", "?"),
            "resolution": item.get("resolution") or (
                f"{item.get('width')}x{item.get('height')}"
                if item.get("width") and item.get("height") else "audio/unknown"
            ),
            "filesize": item.get("filesize") or item.get("filesize_approx"),
            "vcodec": item.get("vcodec"),
            "acodec": item.get("acodec"),
        })

    duration = info.get("duration")
    return {
        "title": info.get("title") or "Untitled media",
        "extractor": info.get("extractor_key") or info.get("extractor") or "Unknown source",
        "uploader": info.get("uploader") or info.get("channel") or "",
        "duration": duration,
        "duration_text": _format_duration(duration),
        "webpage_url": info.get("webpage_url") or url,
        "formats": formats,
        "is_live": bool(info.get("is_live")),
    }


def download_media(
    url: str,
    destination: str,
    format_label: str,
    progress_callback: Callable[[dict[str, Any]], None],
) -> str:
    url = validate_url(url)
    output_dir = Path(destination).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    if is_mega_url(url):
        if is_mega_folder_url(url):
            if format_label != MEGA_FOLDER_FORMAT_LABEL:
                raise ValueError("MEGA folders are downloaded in their original file formats.")
            with MegaClient() as client:
                folder = client.get_folder_info(url)
                nodes = list(folder.nodes)
                files = [node for node in nodes if node.is_file]
                total_bytes = sum(int(getattr(node, "size", 0) or 0) for node in files)
                total_files = len(files)

                def directory_bytes() -> int:
                    total = 0
                    try:
                        for path in output_dir.rglob("*"):
                            if path.is_file():
                                try:
                                    total += path.stat().st_size
                                except OSError:
                                    pass
                    except OSError:
                        pass
                    return total

                stop_monitor = threading.Event()
                initial_bytes = directory_bytes()
                transfer_started = time.monotonic()
                speed_samples: list[float] = []

                def monitor_folder_progress() -> None:
                    previous_bytes = directory_bytes()
                    previous_time = time.monotonic()
                    while not stop_monitor.wait(1.0):
                        current_bytes = directory_bytes()
                        current_time = time.monotonic()
                        elapsed = max(current_time - previous_time, 0.001)
                        transferred = max(0, current_bytes - initial_bytes)
                        interval_speed = max(0.0, (current_bytes - previous_bytes) / elapsed)
                        if interval_speed > 0:
                            speed_samples.append(interval_speed)
                        total_elapsed = max(current_time - transfer_started, 0.001)
                        average_speed = transferred / total_elapsed
                        percent = int(min(100, transferred * 100 / total_bytes)) if total_bytes else 0
                        eta = max(0, (total_bytes - transferred) / average_speed) if average_speed > 0 and total_bytes else None
                        progress_callback({
                            "status": "downloading",
                            "percent": percent,
                            "speed": interval_speed or None,
                            "speed_min": min(speed_samples) if speed_samples else None,
                            "speed_max": max(speed_samples) if speed_samples else None,
                            "speed_avg": average_speed or None,
                            "eta": eta,
                            "filename": "Downloading MEGA folder contents…",
                            "downloaded_bytes": transferred,
                            "total_bytes": total_bytes,
                            "file_count": total_files,
                        })
                        previous_bytes = current_bytes
                        previous_time = current_time

                monitor = threading.Thread(target=monitor_folder_progress, name="MegaFolderProgress", daemon=True)
                progress_callback({
                    "status": "downloading",
                    "percent": int(min(100, initial_bytes * 100 / total_bytes)) if total_bytes else 0,
                    "speed": None,
                    "eta": None,
                    "filename": "Downloading MEGA folder contents…",
                    "downloaded_bytes": 0,
                    "total_bytes": total_bytes,
                    "speed_min": None,
                    "speed_max": None,
                    "speed_avg": None,
                    "file_count": total_files,
                })
                monitor.start()
                try:
                    results = client.download_folder(url, str(output_dir))
                finally:
                    stop_monitor.set()
                    monitor.join(timeout=2)

            paths = [str(item.path) for item in results]
            progress_callback({
                "status": "processing",
                "percent": 100,
                "filename": f"{len(paths)} files saved",
                "speed": None,
                "eta": 0,
            })
            return f"{len(paths)} files saved to: {output_dir}"

        if format_label != MEGA_FORMAT_LABEL:
            raise ValueError("MEGA links are saved in their original file format.")

        def on_mega_progress(done: int, total: int | None) -> None:
            percent = int(done * 100 / total) if total else 0
            progress_callback({
                "status": "downloading",
                "percent": max(0, min(percent, 100)),
                "speed": None,
                "eta": None,
                "filename": "",
            })

        with MegaClient() as client:
            result = client.download_file(url, str(output_dir), progress=on_mega_progress)
        progress_callback({"status": "processing", "percent": 100, "filename": str(result.path)})
        return str(result.path)

    url = normalize_source_url(url)
    if format_label not in FORMAT_CHOICES:
        raise ValueError("The selected format is not recognised.")
    audio_only = format_label == "Audio only (MP3)"

    def on_progress(data: dict[str, Any]) -> None:
        status = data.get("status")
        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate")
            downloaded = data.get("downloaded_bytes", 0)
            percent = int(downloaded * 100 / total) if total else 0
            progress_callback({
                "status": "downloading",
                "percent": max(0, min(percent, 100)),
                "speed": data.get("speed"),
                "eta": data.get("eta"),
                "filename": data.get("filename", ""),
            })
        elif status == "finished":
            progress_callback({"status": "processing", "percent": 100, "filename": data.get("filename", "")})

    options = _base_options() | {
        "format": FORMAT_CHOICES[format_label],
        "outtmpl": str(output_dir / "%(title).200B [%(id)s].%(ext)s"),
        "progress_hooks": [on_progress],
        "continuedl": True,
        "overwrites": False,
    }
    if audio_only:
        options["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }]

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            result = ydl.extract_info(url, download=True)
    except yt_dlp.utils.DownloadError as exc:
        if is_itv_url(url) and "unsupported url" in str(exc).lower():
            raise ValueError(
                "ITVX URL detected, but the ITV extractor could not retrieve this programme "
                "using the legacy ITV page route. The programme may be region-restricted or "
                "use a protected stream."
            ) from exc
        raise

    # yt-dlp may merge separate streams or convert audio, changing the final path.
    filename = result.get("filepath") or ydl.prepare_filename(result)
    if audio_only and not result.get("filepath"):
        filename = str(Path(filename).with_suffix(".mp3"))
    return filename


def _format_duration(seconds: int | float | None) -> str:
    if seconds is None:
        return "Unknown duration"
    seconds = int(seconds)
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def format_size(size: int | float | None) -> str:
    if not size:
        return "Unknown size"
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}"
        value /= 1024
    return "Unknown size"
