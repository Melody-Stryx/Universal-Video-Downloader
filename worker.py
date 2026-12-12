from __future__ import annotations

import logging
from typing import Any

from PySide6.QtCore import QThread, Signal

from downloader import download_media, inspect_media


class InspectWorker(QThread):
    succeeded = Signal(dict)
    failed = Signal(str)

    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url

    def run(self) -> None:
        try:
            self.succeeded.emit(inspect_media(self.url))
        except Exception as exc:  # surfaced in the UI and persistent diagnostic log
            logging.exception("URL inspection failed")
            self.failed.emit(str(exc))


class DownloadWorker(QThread):
    progress = Signal(dict)
    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(self, url: str, destination: str, format_label: str) -> None:
        super().__init__()
        self.url = url
        self.destination = destination
        self.format_label = format_label

    def run(self) -> None:
        try:
            filename = download_media(
                self.url,
                self.destination,
                self.format_label,
                self.progress.emit,
            )
            self.succeeded.emit(filename)
        except Exception as exc:
            logging.exception("Media download failed")
            self.failed.emit(str(exc))
