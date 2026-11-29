# SPDX-License-Identifier: MPL-2.0
"""Error Log page with built-in log viewer.

Displays the application log file in a read-only monospace text viewer
with refresh and open-in-editor capabilities.
"""

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont, QHideEvent, QShowEvent, QTextCursor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from maestro.gui.theme import SPACING
from maestro.logger import clear_all_logs, get_log_path, open_log_file


class LogPage(QWidget):
    """Page widget for viewing the application error log."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._stamp: tuple[int, int, int] | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(1500)
        self._timer.timeout.connect(self.load_log)
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Build the page layout."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING["xl"], SPACING["md"], SPACING["xl"], SPACING["md"])
        layout.setSpacing(SPACING["md"])

        # --- Header row ---
        header = QHBoxLayout()
        header.setSpacing(8)

        title = QLabel("ERROR LOG")
        title.setProperty("class", "title")
        header.addWidget(title)

        header.addStretch()

        clear = QPushButton("Clear all logs")
        clear.clicked.connect(self._clear_logs)
        header.addWidget(clear)

        self._open_btn = QPushButton("Open in Editor")
        self._open_btn.setProperty("class", "ghost")
        self._open_btn.clicked.connect(open_log_file)
        header.addWidget(self._open_btn)

        self._refresh_btn = QPushButton("Refresh")
        self._refresh_btn.clicked.connect(self.load_log)
        header.addWidget(self._refresh_btn)

        layout.addLayout(header)

        # --- Log viewer ---
        self._log_viewer = QTextEdit()
        self._log_viewer.setReadOnly(True)
        copy = QPushButton("Copy selection")
        copy.setEnabled(False)
        copy.setToolTip("Select lines to copy, then review them before sharing.")
        self._log_viewer.copyAvailable.connect(copy.setEnabled)
        copy.clicked.connect(self._log_viewer.copy)
        header.addWidget(copy)
        self._log_viewer.setProperty("class", "surface-card")

        mono_font = QFont()
        mono_font.setStyleHint(QFont.StyleHint.Monospace)
        mono_font.setFamily("monospace")
        self._log_viewer.setFont(mono_font)

        layout.addWidget(self._log_viewer)

    def _clear_logs(self) -> None:
        if (
            QMessageBox.question(self, "Clear all logs", "Clear Maestro logs from all downloads?")
            != QMessageBox.StandardButton.Yes
        ):
            return
        try:
            clear_all_logs()
        except OSError as error:
            QMessageBox.warning(self, "Could not clear all logs", str(error))
        self._stamp = None
        self.load_log()

    def load_log(self) -> None:
        """Read the log file from disk and display its contents."""
        log_path = get_log_path()
        try:
            stat = log_path.stat()
            stamp = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
            if stamp == self._stamp:
                return
            text = log_path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            stamp = None
            text = ""
        except OSError:
            return
        self._stamp = stamp
        bar = self._log_viewer.verticalScrollBar()
        position = bar.value()
        follow = position == bar.maximum()
        self._log_viewer.setPlainText(text or "No log entries")
        if not follow:
            bar.setValue(position)
            return

        # Auto-scroll to bottom
        cursor = self._log_viewer.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self._log_viewer.setTextCursor(cursor)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        """Auto-load log contents when the page becomes visible."""
        super().showEvent(event)
        self.load_log()
        self._timer.start()

    def hideEvent(self, event: QHideEvent) -> None:
        self._timer.stop()
        super().hideEvent(event)
