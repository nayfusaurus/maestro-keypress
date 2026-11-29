# SPDX-License-Identifier: MPL-2.0
"""Responsive settings for playback, library, updates and privacy."""

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeyEvent, QResizeEvent
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from maestro.config import WINDOW_SIZES
from maestro.gui.constants import BINDABLE_KEYS_QT, DISCLAIMER_TEXT
from maestro.gui.privacy import DISCLOSURE, show_example, show_privacy_text
from maestro.gui.theme import SPACING
from maestro.gui.toggle_switch import ToggleSwitch
from maestro.gui.utils import check_hotkey_conflict

# ---------------------------------------------------------------------------
# Human-readable display names for config key values
# ---------------------------------------------------------------------------

_KEY_DISPLAY: dict[str, str] = {v: v.upper().replace("_", " ") for v in BINDABLE_KEYS_QT.values()}


class SettingsPage(QWidget):
    """Settings page containing Library, Appearance, Hotkeys, Demucs, and Updates cards.

    Parameters
    ----------
    config : dict
        Application configuration dictionary.  Expected keys include
        ``theme``, ``start_fullscreen``, ``auto_minimize_on_play``,
        ``check_updates_on_launch``, ``play_key``, ``stop_key``,
        ``emergency_stop_key``.
    parent : QWidget | None
        Optional parent widget.
    """

    # ------------------------------------------------------------------
    # Signals
    # ------------------------------------------------------------------

    theme_changed = Signal(str)  # "dark" or "light"
    folder_browse_requested = Signal()
    hotkey_changed = Signal(str, str)  # (config_key, new_value)
    fullscreen_changed = Signal(bool)
    auto_minimize_changed = Signal(bool)
    check_updates_changed = Signal(bool)
    resolution_changed = Signal(str)
    sharing_changed = Signal(bool)
    countdown_delay_changed = Signal(int)
    check_now_requested = Signal()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(self, config: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._config = config

        # Hotkey binding state
        self._listening_for: str | None = None
        self._play_key: str = config.get("play_key", "f2")
        self._stop_key: str = config.get("stop_key", "f3")
        self._emergency_key: str = config.get("emergency_stop_key", "escape")

        self._setup_ui()

    # ------------------------------------------------------------------
    # UI setup
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(scroll.Shape.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(16, 12, 16, 12)
        title = QLabel("Settings")
        title.setProperty("class", "title")
        layout.addWidget(title)
        self._grid = QGridLayout()
        self._grid.setSpacing(10)
        layout.addLayout(self._grid)
        layout.addStretch()
        self._cards = [
            self._build_appearance_card(),
            self._build_hotkeys_card(),
            self._build_library_card(),
            self._build_updates_card(),
            self._build_privacy_card(),
        ]
        self._columns = 0
        self._arrange_cards(self.width())
        scroll.setWidget(content)
        outer.addWidget(scroll)

    def _arrange_cards(self, width: int) -> None:
        columns = 3 if width >= 1080 else 2 if width >= 640 else 1
        if columns == self._columns:
            return
        for item in self._cards:
            self._grid.removeWidget(item)
        for col in range(3):
            self._grid.setColumnStretch(col, int(col < columns))
        for index, item in enumerate(self._cards):
            row, col = divmod(index, columns)
            span = columns - col if index == len(self._cards) - 1 else 1
            self._grid.addWidget(item, row, col, 1, span)
        self._columns = columns

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._arrange_cards(event.size().width())

    # ------------------------------------------------------------------
    # Card builders
    # ------------------------------------------------------------------

    def _build_privacy_card(self) -> QWidget:
        card = QWidget()
        card.setProperty("class", "surface-card")
        layout = QVBoxLayout(card)
        heading = QLabel("Privacy & usage")
        heading.setProperty("class", "section-heading")
        layout.addWidget(heading)
        toggle = ToggleSwitch(checked=self._config.get("share_usage") is True)
        self.sharing_toggle = toggle
        toggle.toggled.connect(self.sharing_changed.emit)
        layout.addLayout(self._toggle_row("Share usage statistics", toggle))
        actions = QHBoxLayout()
        details = QPushButton("Data shared")
        details.clicked.connect(lambda: show_privacy_text(self, "Usage statistics", DISCLOSURE))
        example = QPushButton("Example")
        example.clicked.connect(lambda: show_example(self))
        terms = QPushButton("Terms")
        terms.clicked.connect(lambda: show_privacy_text(self, "Usage terms", DISCLAIMER_TEXT))
        for button in (details, example, terms):
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)
        return card

    def _build_library_card(self) -> QWidget:
        """Build the Library card with folder path and browse button."""
        card = QWidget()
        card.setProperty("class", "surface-card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(4)

        heading = QLabel("Library")
        heading.setProperty("class", "section-heading")
        lay.addWidget(heading)

        self._folder_label = QLabel("No folder selected")
        self._folder_label.setProperty("class", "caption")
        self._folder_label.setWordWrap(True)
        lay.addWidget(self._folder_label)

        self._song_count_label = QLabel("")
        self._song_count_label.setProperty("class", "caption")
        lay.addWidget(self._song_count_label)

        self._browse_btn = QPushButton("Browse")
        self._browse_btn.clicked.connect(self.folder_browse_requested.emit)
        lay.addWidget(self._browse_btn, alignment=Qt.AlignmentFlag.AlignLeft)

        return card

    def _build_appearance_card(self) -> QWidget:
        """Build the Appearance card with theme, fullscreen, and minimize toggles."""
        card = QWidget()
        card.setProperty("class", "surface-card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(4)

        heading = QLabel("Appearance")
        heading.setProperty("class", "section-heading")
        lay.addWidget(heading)

        # Dark mode toggle
        self._theme_toggle = ToggleSwitch(checked=(self._config.get("theme", "dark") == "dark"))
        self._theme_toggle.toggled.connect(self._on_theme_toggled)
        lay.addLayout(self._toggle_row("Dark mode", self._theme_toggle))

        # Start fullscreen toggle
        self._fullscreen_toggle = ToggleSwitch(
            checked=bool(self._config.get("start_fullscreen", False))
        )
        self._fullscreen_toggle.toggled.connect(self.fullscreen_changed.emit)
        lay.addLayout(self._toggle_row("Start fullscreen", self._fullscreen_toggle))

        # Auto-minimize on play toggle
        self._minimize_toggle = ToggleSwitch(
            checked=bool(self._config.get("auto_minimize_on_play", True))
        )
        self._minimize_toggle.toggled.connect(self.auto_minimize_changed.emit)
        lay.addLayout(self._toggle_row("Auto-minimize on play", self._minimize_toggle))

        resolution = QComboBox()
        resolution.addItems(WINDOW_SIZES)
        resolution.setCurrentText(self._config.get("window_resolution", "Automatic"))
        resolution.currentTextChanged.connect(self.resolution_changed.emit)
        row = QHBoxLayout()
        row.addWidget(QLabel("Window resolution"))
        row.addStretch()
        row.addWidget(resolution)
        lay.addLayout(row)

        # Countdown delay spinner
        self._countdown_spin = QSpinBox()
        self._countdown_spin.setRange(0, 10)
        self._countdown_spin.setSuffix(" sec")
        self._countdown_spin.setValue(self._config.get("countdown_delay", 3))
        self._countdown_spin.setFixedWidth(110)
        self._countdown_spin.valueChanged.connect(self.countdown_delay_changed.emit)
        lay.addLayout(self._spin_row("Countdown delay", self._countdown_spin))

        return card

    def _build_hotkeys_card(self) -> QWidget:
        """Build the Hotkeys card with bind rows for play, stop, emergency."""
        card = QWidget()
        card.setProperty("class", "surface-card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(4)

        heading = QLabel("Hotkeys")
        heading.setProperty("class", "section-heading")
        lay.addWidget(heading)

        # Play key row
        self._hotkey_play_label = QLabel(self._display_key(self._play_key))
        play_row, self._play_bind_btn = self._hotkey_row(
            "Play", self._hotkey_play_label, "play_key"
        )
        lay.addLayout(play_row)

        # Stop key row
        self._hotkey_stop_label = QLabel(self._display_key(self._stop_key))
        stop_row, self._stop_bind_btn = self._hotkey_row(
            "Stop", self._hotkey_stop_label, "stop_key"
        )
        lay.addLayout(stop_row)

        # Emergency stop key row
        self._hotkey_emergency_label = QLabel(self._display_key(self._emergency_key))
        emergency_row, self._emergency_bind_btn = self._hotkey_row(
            "Emergency stop", self._hotkey_emergency_label, "emergency_stop_key"
        )
        lay.addLayout(emergency_row)

        return card

    def _build_updates_card(self) -> QWidget:
        """Build the Updates card with toggle, status, and check button."""
        card = QWidget()
        card.setProperty("class", "surface-card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(4)

        heading = QLabel("Updates")
        heading.setProperty("class", "section-heading")
        lay.addWidget(heading)

        # Check on launch toggle
        self._update_toggle = ToggleSwitch(
            checked=bool(self._config.get("check_updates_on_launch", True))
        )
        self._update_toggle.toggled.connect(self.check_updates_changed.emit)
        lay.addLayout(self._toggle_row("Check on launch", self._update_toggle))

        self._update_status = QLabel("")
        self._update_status.setWordWrap(True)
        self._update_status.setProperty("class", "caption")
        self._update_status.hide()
        lay.addWidget(self._update_status)

        self._update_progress = QProgressBar()
        self._update_progress.setRange(0, 0)
        self._update_progress.hide()
        lay.addWidget(self._update_progress)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(SPACING["sm"])

        self._check_now_btn = QPushButton("Check Now")
        self._check_now_btn.clicked.connect(self.check_now_requested.emit)
        btn_row.addWidget(self._check_now_btn)

        self._view_release_btn = QPushButton("View Release")
        self._view_release_btn.setProperty("class", "primary")
        self._view_release_btn.clicked.connect(self._open_release_page)
        self._view_release_btn.hide()
        btn_row.addWidget(self._view_release_btn)

        btn_row.addStretch()
        lay.addLayout(btn_row)

        self._release_url: str | None = None

        return card

    # ------------------------------------------------------------------
    # Layout helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _toggle_row(label_text: str, toggle: ToggleSwitch) -> QHBoxLayout:
        """Create a horizontal row: label on left, toggle on right."""
        row = QHBoxLayout()
        row.setSpacing(SPACING["sm"])
        lbl = QLabel(label_text)
        row.addWidget(lbl)
        row.addStretch()
        row.addWidget(toggle)
        return row

    @staticmethod
    def _spin_row(label_text: str, spin: QSpinBox) -> QHBoxLayout:
        """Create a horizontal row: label on left, spin box on right."""
        row = QHBoxLayout()
        row.setSpacing(SPACING["sm"])
        lbl = QLabel(label_text)
        row.addWidget(lbl)
        row.addStretch()
        row.addWidget(spin)
        return row

    def _hotkey_row(
        self, action_text: str, badge_label: QLabel, config_key: str
    ) -> tuple[QHBoxLayout, QPushButton]:
        """Create a hotkey binding row.

        Returns the layout and the Bind button for external reference.
        """
        row = QHBoxLayout()
        row.setSpacing(SPACING["sm"])

        action_label = QLabel(action_text)
        action_label.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred)
        row.addWidget(action_label, 1)

        badge_label.setProperty("class", "key-badge")
        badge_label.setMinimumWidth(80)
        badge_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(badge_label)

        bind_btn = QPushButton("Bind")
        bind_btn.setFixedWidth(72)
        bind_btn.clicked.connect(lambda: self._start_listening(config_key))
        row.addWidget(bind_btn)

        return row, bind_btn

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    def set_folder(self, path: str, count: int) -> None:
        """Update the library folder display."""
        self._folder_label.setText(path or "No folder selected")
        self._song_count_label.setText(f"{count} songs" if count else "")

    def set_update_status(self, text: str) -> None:
        """Update the update check status text."""
        self._update_status.setText(text)
        self._update_status.setVisible(bool(text))

    def set_release_url(self, url: str | None) -> None:
        """Set the release URL and show/hide the View Release button."""
        self._release_url = url
        self._view_release_btn.setVisible(url is not None)

    def set_update_progress_visible(self, visible: bool) -> None:
        """Show or hide the indeterminate progress bar."""
        self._update_progress.setVisible(visible)

    # ------------------------------------------------------------------
    # Hotkey binding
    # ------------------------------------------------------------------

    def _start_listening(self, config_key: str) -> None:
        """Enter hotkey-listen mode for the given config key."""
        self._listening_for = config_key
        # Update the badge to indicate listening
        badge = self._badge_for_key(config_key)
        if badge:
            badge.setText("Press a key...")
        self.grabKeyboard()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """Capture a key press during hotkey binding."""
        if self._listening_for is None:
            super().keyPressEvent(event)
            return

        config_key = self._listening_for
        qt_key = event.key()

        # Check if the pressed key is bindable
        if qt_key not in BINDABLE_KEYS_QT:
            self._stop_listening()
            return

        new_value = BINDABLE_KEYS_QT[qt_key]

        # Check for conflicts
        conflict = check_hotkey_conflict(
            new_value,
            config_key,
            self._play_key,
            self._stop_key,
            self._emergency_key,
        )
        if conflict is not None:
            self._stop_listening()
            QMessageBox.warning(
                self,
                "Hotkey Conflict",
                f"'{self._display_key(new_value)}' is already bound to {conflict}.",
            )
            return

        # Apply the new binding
        if config_key == "play_key":
            self._play_key = new_value
        elif config_key == "stop_key":
            self._stop_key = new_value
        elif config_key == "emergency_stop_key":
            self._emergency_key = new_value

        badge = self._badge_for_key(config_key)
        if badge:
            badge.setText(self._display_key(new_value))

        self._stop_listening()
        self.hotkey_changed.emit(config_key, new_value)

    def _stop_listening(self) -> None:
        """Exit hotkey-listen mode and restore the badge if unchanged."""
        config_key = self._listening_for
        self._listening_for = None
        self.releaseKeyboard()

        # Restore badge text if it still says "Press a key..."
        if config_key:
            badge = self._badge_for_key(config_key)
            if badge and badge.text() == "Press a key...":
                current = self._current_key_for(config_key)
                badge.setText(self._display_key(current))

    def _badge_for_key(self, config_key: str) -> QLabel | None:
        """Return the badge label for the given config key."""
        mapping = {
            "play_key": self._hotkey_play_label,
            "stop_key": self._hotkey_stop_label,
            "emergency_stop_key": self._hotkey_emergency_label,
        }
        return mapping.get(config_key)

    def _current_key_for(self, config_key: str) -> str:
        """Return the current key value for the given config key."""
        mapping = {
            "play_key": self._play_key,
            "stop_key": self._stop_key,
            "emergency_stop_key": self._emergency_key,
        }
        return mapping.get(config_key, "")

    # ------------------------------------------------------------------
    # Theme callback
    # ------------------------------------------------------------------

    def _open_release_page(self) -> None:
        """Open the GitHub releases page in the default browser."""
        if self._release_url:
            QDesktopServices.openUrl(QUrl(self._release_url))

    def _on_theme_toggled(self, checked: bool) -> None:
        """Emit theme_changed with 'dark' or 'light'."""
        self.theme_changed.emit("dark" if checked else "light")

    # ------------------------------------------------------------------
    # Static helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _display_key(key_value: str) -> str:
        """Return a human-readable display string for a key config value."""
        return _KEY_DISPLAY.get(key_value, key_value.upper())
