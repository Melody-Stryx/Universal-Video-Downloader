from __future__ import annotations

import faulthandler
import logging
import sys
from pathlib import Path

# Keep diagnostics beside the extracted project so they are easy to find.
# In a PyInstaller build, the executable lives in the project's dist folder.
if getattr(sys, "frozen", False):
    PROJECT_DIR = Path(sys.executable).resolve().parent
    if PROJECT_DIR.name.lower() == "dist":
        PROJECT_DIR = PROJECT_DIR.parent
else:
    PROJECT_DIR = Path(__file__).resolve().parent

LOG_DIR = PROJECT_DIR / "log"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "crash.log"

logging.basicConfig(
    filename=str(LOG_FILE),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(threadName)s: %(message)s",
    encoding="utf-8",
)
_CRASH_STREAM = LOG_FILE.open("a", encoding="utf-8")
faulthandler.enable(file=_CRASH_STREAM, all_threads=True)
logging.info("Application starting")


def _handle_unhandled_exception(exc_type, exc_value, exc_traceback) -> None:
    logging.critical("Unhandled application exception", exc_info=(exc_type, exc_value, exc_traceback))
    sys.__excepthook__(exc_type, exc_value, exc_traceback)


sys.excepthook = _handle_unhandled_exception


from platformdirs import user_downloads_dir
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from downloader import FORMAT_CHOICES, MEGA_FORMAT_LABEL, MEGA_FOLDER_FORMAT_LABEL, format_size, is_itv_url
from worker import DownloadWorker, InspectWorker


APP_STYLE = """
QMainWindow, QWidget { background: #111318; color: #e8eaf0; font-family: 'Segoe UI'; font-size: 10pt; }
QFrame#panel { background: #1a1e26; border: 1px solid #2b303b; border-radius: 12px; }
QLabel#muted { color: #9aa3b2; }
QLabel#heading { font-size: 22pt; font-weight: 650; color: #f5f6fa; }
QLineEdit, QComboBox, QTextEdit { background: #12151b; border: 1px solid #343b49; border-radius: 7px; padding: 10px; color: #f1f3f8; selection-background-color: #536dfe; }
QLineEdit:focus, QComboBox:focus { border: 1px solid #8293ff; }
QPushButton { background: #303746; border: 0; border-radius: 7px; padding: 10px 16px; color: #f5f6fa; font-weight: 600; }
QPushButton:hover { background: #3b4558; }
QPushButton:disabled { background: #242a34; color: #697283; }
QPushButton#primary { background: #6578f6; color: white; }
QPushButton#primary:hover { background: #7889ff; }
QProgressBar { background: #12151b; border: 0; border-radius: 5px; height: 12px; text-align: center; }
QProgressBar::chunk { background: #6578f6; border-radius: 5px; }
QTextEdit { color: #cbd2df; }
"""


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Universal Video Downloader")
        self.setMinimumSize(760, 650)
        self.resize(900, 720)
        self.inspect_worker: InspectWorker | None = None
        self.download_worker: DownloadWorker | None = None
        self.media_info: dict | None = None
        self.destination = str(Path(user_downloads_dir()) / "Universal Video Downloader")

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(30, 26, 30, 24)
        layout.setSpacing(16)

        header = QVBoxLayout()
        title = QLabel("Universal Video Downloader")
        title.setObjectName("heading")
        subtitle = QLabel("Inspect a media URL. Choose a format. Save it locally.")
        subtitle.setObjectName("muted")
        header.addWidget(title)
        header.addWidget(subtitle)
        layout.addLayout(header)

        source_panel = self._panel()
        source_layout = QVBoxLayout(source_panel)
        source_layout.setContentsMargins(18, 16, 18, 18)
        source_layout.addWidget(self._section_label("SOURCE URL"))
        url_row = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Paste a video or media URL…")
        self.url_input.returnPressed.connect(self.inspect_url)
        self.inspect_button = QPushButton("Inspect")
        self.inspect_button.setObjectName("primary")
        self.inspect_button.clicked.connect(self.inspect_url)
        url_row.addWidget(self.url_input, 1)
        url_row.addWidget(self.inspect_button)
        source_layout.addLayout(url_row)
        layout.addWidget(source_panel)

        details_panel = self._panel()
        details_layout = QVBoxLayout(details_panel)
        details_layout.setContentsMargins(18, 16, 18, 18)
        details_layout.addWidget(self._section_label("MEDIA DETAILS"))
        self.media_title = QLabel("Nothing inspected yet")
        self.media_title.setWordWrap(True)
        self.media_title.setStyleSheet("font-size: 13pt; font-weight: 600;")
        self.media_meta = QLabel("Paste a URL above and select Inspect.")
        self.media_meta.setObjectName("muted")
        self.media_meta.setWordWrap(True)
        details_layout.addWidget(self.media_title)
        details_layout.addWidget(self.media_meta)
        layout.addWidget(details_panel)

        download_panel = self._panel()
        download_layout = QVBoxLayout(download_panel)
        download_layout.setContentsMargins(18, 16, 18, 18)
        download_layout.setSpacing(12)
        download_layout.addWidget(self._section_label("DOWNLOAD SETTINGS"))
        download_layout.addWidget(QLabel("Quality / format"))
        self.format_combo = QComboBox()
        self.format_combo.addItems(list(FORMAT_CHOICES))
        download_layout.addWidget(self.format_combo)
        download_layout.addWidget(QLabel("Save location"))
        folder_row = QHBoxLayout()
        self.folder_label = QLineEdit(self.destination)
        self.folder_label.setReadOnly(True)
        self.folder_button = QPushButton("Choose folder")
        self.folder_button.clicked.connect(self.choose_folder)
        folder_row.addWidget(self.folder_label, 1)
        folder_row.addWidget(self.folder_button)
        download_layout.addLayout(folder_row)
        self.download_button = QPushButton("Download")
        self.download_button.setObjectName("primary")
        self.download_button.setEnabled(False)
        self.download_button.clicked.connect(self.start_download)
        download_layout.addWidget(self.download_button)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFormat("%p%")
        download_layout.addWidget(self.progress)
        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("muted")
        download_layout.addWidget(self.status_label)
        layout.addWidget(download_panel)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(105)
        self.log.setPlaceholderText("Activity and errors will appear here.")
        layout.addWidget(self.log)
        self._log(f"Diagnostic log: {LOG_FILE}")
        footer = QLabel("Downloads are processed on this PC. DRM-protected streams are not supported.")
        footer.setObjectName("muted")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(footer)

    @staticmethod
    def _panel() -> QFrame:
        frame = QFrame()
        frame.setObjectName("panel")
        return frame

    @staticmethod
    def _section_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet("color: #9aa3b2; font-size: 8pt; font-weight: 700; letter-spacing: 1px;")
        return label

    def _log(self, message: str) -> None:
        self.log.append(message)

    def _set_busy(self, busy: bool) -> None:
        self.inspect_button.setEnabled(not busy)
        self.download_button.setEnabled(not busy and self.media_info is not None)
        self.folder_button.setEnabled(not busy)
        self.format_combo.setEnabled(not busy)

    def inspect_url(self) -> None:
        url = self.url_input.text().strip()
        if not url:
            self._log("Paste a URL first.")
            return
        self.media_info = None
        self.download_button.setEnabled(False)
        self.media_title.setText("Inspecting…")
        self.media_meta.setText(
            "ITVX URL detected. Checking programme availability…" if is_itv_url(url)
            else "Contacting the source and reading available media information."
        )
        self.status_label.setText("Inspecting URL…")
        self._set_busy(True)
        self.inspect_worker = InspectWorker(url)
        self.inspect_worker.succeeded.connect(self._inspection_succeeded)
        self.inspect_worker.failed.connect(self._worker_failed)
        self.inspect_worker.finished.connect(lambda: self._set_busy(False))
        self.inspect_worker.start()

    def _inspection_succeeded(self, info: dict) -> None:
        self.media_info = info
        self.format_combo.clear()
        if info.get("extractor") == "MEGA":
            self.format_combo.addItem(MEGA_FORMAT_LABEL)
        elif info.get("extractor") == "MEGA_FOLDER":
            self.format_combo.addItem(MEGA_FOLDER_FORMAT_LABEL)
        else:
            self.format_combo.addItems(list(FORMAT_CHOICES))
        self.media_title.setText(info["title"])
        if info.get("extractor") == "MEGA_FOLDER":
            self.media_meta.setText(
                f"MEGA folder · {info['file_count']} files · {info['video_count']} recognised video files. "
                "The folder download preserves its complete folder structure."
            )
        else:
            uploader = f" · {info['uploader']}" if info.get("uploader") else ""
            self.media_meta.setText(f"{info['extractor']}{uploader} · {info['duration_text']} · {len(info['formats'])} formats detected")
        self.status_label.setText("Ready to download")
        self.download_button.setEnabled(True)
        self._log(f"Inspected: {info['title']} ({info['extractor']})")
        if info.get("extractor") == "MEGA_FOLDER":
            self._log(
                f"MEGA folder contains {info['file_count']} files, including "
                f"{info['video_count']} recognised video files. Folder download includes all files."
            )
        elif not info["formats"]:
            self._log("The source did not expose a list of downloadable formats. A download may still be possible.")

    def _worker_failed(self, message: str) -> None:
        logging.error("Background operation failed: %s", message)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.download_button.setText("Download")
        self.media_title.setText("Unable to process this URL")
        self.media_meta.setText("Check the URL and source availability, then try again.")
        self.status_label.setText("Operation failed")
        self._log(f"Error: {message}")

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose download folder", self.destination)
        if folder:
            self.destination = folder
            self.folder_label.setText(folder)

    def start_download(self) -> None:
        if not self.media_info:
            return
        is_folder = self.media_info.get("extractor") == "MEGA_FOLDER"
        if is_folder:
            # Show visible activity immediately, before the worker contacts MEGA.
            self.progress.setRange(0, 0)
            self.status_label.setText("Connecting to MEGA folder…")
            self._log("MEGA folder download requested. Connecting to MEGA…")
        else:
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
            self.status_label.setText("Starting download…")
        self.download_button.setText("Downloading…")
        self._set_busy(True)
        self.download_worker = DownloadWorker(
            self.url_input.text().strip(), self.destination, self.format_combo.currentText()
        )
        self.download_worker.progress.connect(self._download_progress)
        self.download_worker.succeeded.connect(self._download_succeeded)
        self.download_worker.failed.connect(self._worker_failed)
        self.download_worker.finished.connect(self._download_worker_finished)
        self.download_worker.start()

    def _download_progress(self, data: dict) -> None:
        if data.get("status") == "downloading":
            filename = data.get("filename", "")
            if filename.startswith("Downloading MEGA folder"):
                self.progress.setRange(0, 100)
                self.progress.setValue(data.get("percent", 0))
                speed = data.get("speed")
                eta = data.get("eta")
                details = []
                if speed:
                    details.append(f"Current {format_size(speed)}/s")
                speed_min = data.get("speed_min")
                speed_max = data.get("speed_max")
                speed_avg = data.get("speed_avg")
                speed_stats = []
                if speed_min is not None:
                    speed_stats.append(f"Slowest {format_size(speed_min)}/s")
                if speed_max is not None:
                    speed_stats.append(f"Fastest {format_size(speed_max)}/s")
                if speed_avg is not None:
                    speed_stats.append(f"Average {format_size(speed_avg)}/s")
                if speed_stats:
                    details.extend(speed_stats)
                if eta is not None:
                    seconds = max(0, int(eta))
                    minutes, remainder = divmod(seconds, 60)
                    hours, minutes = divmod(minutes, 60)
                    eta_text = f"{hours}h {minutes}m" if hours else (f"{minutes}m {remainder}s" if minutes else f"{remainder}s")
                    details.append(f"ETA {eta_text}")
                detail_text = " · ".join(details)
                total_bytes = data.get("total_bytes")
                downloaded_bytes = data.get("downloaded_bytes")
                size_text = ""
                if total_bytes:
                    size_text = f" · {format_size(downloaded_bytes) if downloaded_bytes else '0 B'} / {format_size(total_bytes)}"
                self.status_label.setText(
                    f"Downloading MEGA folder {data.get('percent', 0)}%{size_text}"
                    + (f" · {detail_text}" if detail_text else "")
                )
                return
            self.progress.setRange(0, 100)
            self.progress.setValue(data.get("percent", 0))
            speed = data.get("speed")
            eta = data.get("eta")
            details = []
            if speed:
                details.append(f"{format_size(speed)}/s")
            if eta is not None:
                details.append(f"ETA {int(eta)}s")
            suffix = " · ".join(details)
            self.status_label.setText(f"Downloading {data.get('percent', 0)}%" + (f" · {suffix}" if suffix else ""))
        else:
            self.progress.setRange(0, 100)
            self.status_label.setText("Download complete; processing media…")

    def _download_worker_finished(self) -> None:
        self._set_busy(False)
        self.download_button.setText("Download")

    def _download_succeeded(self, filename: str) -> None:
        self.progress.setRange(0, 100)
        self.progress.setValue(100)
        self.status_label.setText("Download finished")
        self._log(f"Saved: {filename}")
        QMessageBox.information(self, "Download complete", f"Your download has finished.\n\n{filename}")


def main() -> int:
    try:
        app = QApplication(sys.argv)
        app.setApplicationName("Universal Video Downloader")
    except Exception:
        logging.exception("Failed while creating the application")
        raise
    app.setStyleSheet(APP_STYLE)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
