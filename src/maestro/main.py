# SPDX-License-Identifier: MPL-2.0
"""Main entry point for Maestro.

Coordinates hotkey listening, GUI, and playback.
"""

from __future__ import annotations

import signal
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PySide6.QtCore import QTimer

    from maestro.gui import MainWindow

from pynput import keyboard

from maestro.config import get_config_dir, load_config, save_config
from maestro.game_mode import GameMode
from maestro.key_layout import KeyLayout, WwmLayout
from maestro.logger import setup_logger
from maestro.metrics import ErrorCounts, UsageMetrics, endpoint, environment, preferences
from maestro.parser import parse_midi
from maestro.player import PlaybackState, Player

KEY_NAME_MAP = {
    "f1": keyboard.Key.f1,
    "f2": keyboard.Key.f2,
    "f3": keyboard.Key.f3,
    "f4": keyboard.Key.f4,
    "f5": keyboard.Key.f5,
    "f6": keyboard.Key.f6,
    "f7": keyboard.Key.f7,
    "f8": keyboard.Key.f8,
    "f9": keyboard.Key.f9,
    "f10": keyboard.Key.f10,
    "f11": keyboard.Key.f11,
    "f12": keyboard.Key.f12,
    "escape": keyboard.Key.esc,
    "home": keyboard.Key.home,
    "end": keyboard.Key.end,
    "insert": keyboard.Key.insert,
    "delete": keyboard.Key.delete,
    "page_up": keyboard.Key.page_up,
    "page_down": keyboard.Key.page_down,
}


class Maestro:
    """Main application coordinator."""

    SONGS_FOLDER = Path("songs")
    STARTUP_DELAY_DEFAULT = 3  # Seconds before playback starts (config overrides)

    def __init__(self, songs_folder: Path | None = None):
        """Initialize Maestro."""
        self.logger = setup_logger()
        self._config = load_config()
        self._error_counts: ErrorCounts | None = None
        self.metrics = UsageMetrics(get_config_dir(), endpoint())
        # Opt-out deletes the identity store even if config.json cannot be replaced.
        # Only an explicit sharing choice may create a new installation identity.
        if self._config.get("share_usage") is True and not self.metrics.path.is_file():
            self._config["share_usage"] = False

        # Use provided folder, or config folder, or default
        if songs_folder:
            self.songs_folder = songs_folder
        elif self._config.get("last_songs_folder"):
            self.songs_folder = Path(self._config["last_songs_folder"])
        else:
            self.songs_folder = self.SONGS_FOLDER

        self.songs_folder.mkdir(exist_ok=True)

        self.player = Player()
        self._listener: keyboard.Listener | None = None
        self._countdown: int = 0
        self._countdown_timer: QTimer | None = None
        self._update_timer: QTimer | None = None
        self._prev_push_state: str = "Stopped"
        self._exiting: bool = False

        # Apply saved settings
        game_mode_str = self._config.get("game_mode", "Heartopia")
        for mode in GameMode:
            if mode.value == game_mode_str:
                self.player.game_mode = mode
                break
        self.player.speed = self._config.get("speed", 1.0)
        self.player.transpose = self._config.get("transpose", False)

        # Restore key layout (Heartopia)
        layout_str = self._config.get("key_layout", "22-key (Full)")
        for layout in KeyLayout:
            if layout.value == layout_str:
                self.player.key_layout = layout
                break

        # Restore WWM key layout
        wwm_str = self._config.get("wwm_key_layout", "36-key (Full)")
        for wl in WwmLayout:
            if wl.value == wwm_str:
                self.player.wwm_layout = wl
                break

        # Restore sharp handling
        self.player.sharp_handling = self._config.get("sharp_handling", "skip")

        self.window: MainWindow | None = None  # Created in start()

    def _get_hotkey(self, config_key: str, default: str) -> keyboard.Key | None:
        """Get a pynput Key from config string name."""
        key_name = self._config.get(config_key, default)
        return KEY_NAME_MAP.get(key_name)

    def _save_config(self) -> bool:
        """Save current settings to config."""
        self._config["last_songs_folder"] = str(self.songs_folder)
        self._config["game_mode"] = self.player.game_mode.value
        self._config["speed"] = self.player.speed
        return save_config(self._config)

    def _connect_signals(self) -> None:
        """Wire GUI signals to Maestro slots."""
        assert self.window is not None  # nosec B101
        s = self.window.signals

        # User action signals
        s.play_requested.connect(self._on_play)
        s.stop_requested.connect(self.stop)
        s.exit_requested.connect(self._exit)
        s.game_mode_changed.connect(self._on_game_change)
        s.folder_changed.connect(self._on_folder_change)
        s.layout_changed.connect(self._on_layout_change)
        s.wwm_layout_changed.connect(self._on_wwm_layout_change)
        s.speed_changed.connect(self._on_speed_change)
        s.lookahead_changed.connect(self._on_lookahead_change)
        s.transpose_changed.connect(self._on_transpose_change)
        s.show_preview_changed.connect(self._on_show_preview_change)
        s.favorite_toggled.connect(self._on_favorite_toggle)
        s.sharp_handling_changed.connect(self._on_sharp_handling_change)
        s.hotkey_changed.connect(self._on_hotkey_change)
        s.theme_changed.connect(self._on_theme_change)
        s.countdown_delay_changed.connect(self._on_countdown_delay_change)
        s.note_compatibility_requested.connect(self._on_note_compatibility_requested)
        s.player_cache_invalidate_requested.connect(self.player._invalidate_cache)
        self.window._settings.sharing_changed.connect(self._set_sharing)
        self.window._settings.resolution_changed.connect(lambda _: self._save_config())
        self.window._info.link_clicked.connect(self._record_click)
        s.validation_issue.connect(self._record_validation)

        # Disclaimer acceptance from info page
        self.window._info.disclaimer_accepted.connect(self._on_disclaimer_accepted)

    def _push_state_updates(self) -> None:
        """Push current state to GUI via signals. Called every 200ms by QTimer."""
        if self.window is None:
            return

        # Skip GUI work when window is minimized or hidden — invisible repaints
        # still cost CPU/compositor time and can cause periodic glitches in
        # screen recorders (e.g. Xbox Game Bar) during playback.
        if self.window.isMinimized() or not self.window.isVisible():
            # Still need song-finished detection so the window can restore.
            state_str = self._get_state_string()
            if self._prev_push_state == "Playing" and state_str == "Stopped":
                self.window.signals.song_finished.emit()
            self._prev_push_state = state_str
            return

        s = self.window.signals

        # State
        state_str = self._get_state_string()
        s.state_updated.emit(state_str)

        # Position
        s.position_updated.emit(self.player.position, self.player.duration)

        # Current song
        name = self._get_current_song_name() or ""
        s.current_song_updated.emit(name)

        # Last key
        s.last_key_updated.emit(self.player.last_key)

        # Upcoming notes (for piano roll)
        lookahead = self._config.get("preview_lookahead", 5)
        notes = self.player.get_upcoming_notes(float(lookahead))
        s.upcoming_notes_updated.emit(notes)

        # Detect song finish (PLAYING -> STOPPED transition)
        if self._prev_push_state == "Playing" and state_str == "Stopped":
            s.song_finished.emit()
        self._prev_push_state = state_str

    def _on_folder_change(self, folder) -> None:
        """Handle folder change from GUI."""
        self.songs_folder = Path(folder) if not isinstance(folder, Path) else folder
        self._save_config()

    def _on_game_change(self, mode_str: str) -> None:
        """Handle game mode change from GUI."""
        for mode in GameMode:
            if mode.value == mode_str:
                self.player.game_mode = mode
                break
        self._save_config()
        print(f"Game mode: {mode_str}")

    def _on_speed_change(self, speed: float) -> None:
        """Handle speed change from GUI."""
        self.player.speed = speed
        self._save_config()

    def _on_lookahead_change(self, lookahead: int) -> None:
        """Handle lookahead change from GUI."""
        self._config["preview_lookahead"] = lookahead
        self._save_config()

    def _on_transpose_change(self, transpose: bool) -> None:
        """Handle transpose setting change from GUI."""
        self.player.transpose = transpose
        self._config["transpose"] = transpose
        self._save_config()

    def _on_show_preview_change(self, show_preview: bool) -> None:
        """Handle show preview setting change from GUI."""
        self._config["show_preview"] = show_preview
        self._save_config()

    def _on_layout_change(self, layout_str: str) -> None:
        """Handle key layout change from GUI."""
        for layout in KeyLayout:
            if layout.value == layout_str:
                self.player.key_layout = layout
                self._config["key_layout"] = layout.value
                break
        self._save_config()

    def _on_wwm_layout_change(self, layout_str: str) -> None:
        """Handle WWM key layout change from GUI."""
        for wl in WwmLayout:
            if wl.value == layout_str:
                self.player.wwm_layout = wl
                self._config["wwm_key_layout"] = wl.value
                break
        self._save_config()

    def _on_favorite_toggle(self, song_name: str, is_favorite: bool) -> None:
        """Handle favorite toggle from GUI."""
        favorites = self._config.get("favorites", [])
        if is_favorite and song_name not in favorites:
            favorites.append(song_name)
        elif not is_favorite and song_name in favorites:
            favorites.remove(song_name)
        self._config["favorites"] = favorites
        self._save_config()

    def _get_favorites(self) -> list[str]:
        """Get list of favorite song names."""
        favorites: list[str] = self._config.get("favorites", [])
        return favorites

    def _on_sharp_handling_change(self, handling: str) -> None:
        """Handle sharp handling change from GUI."""
        self.player.sharp_handling = handling
        self._config["sharp_handling"] = handling
        self._save_config()

    def _on_hotkey_change(self, config_key: str, key_name: str) -> None:
        """Handle hotkey change from GUI."""
        self._config[config_key] = key_name
        self._save_config()
        # Restart the pynput listener so new hotkeys take effect
        self._restart_listener()
        print(f"Hotkey '{config_key}' changed to '{key_name}'")

    def _on_theme_change(self, theme: str) -> None:
        """Handle theme change from GUI."""
        self._config["theme"] = theme
        self._save_config()

    def _on_countdown_delay_change(self, delay: int) -> None:
        """Handle countdown delay change from GUI."""
        self._config["countdown_delay"] = delay
        self._save_config()

    def _on_disclaimer_accepted(self) -> None:
        """Handle disclaimer acceptance from info page."""
        self._config["disclaimer_accepted"] = True
        self._save_config()
        # Send favorites to GUI now that disclaimer is accepted
        if self.window:
            self.window.signals.favorites_loaded.emit(self._get_favorites())

    def _on_note_compatibility_requested(self, song_path) -> None:
        """Calculate note compatibility and emit result back to GUI."""
        song_path = Path(song_path) if not isinstance(song_path, Path) else song_path
        playable, total = self._get_note_compatibility(song_path)
        if self.window:
            self.window.signals.note_compatibility_result.emit(playable, total)

    def _get_note_compatibility(self, song_path: Path) -> tuple[int, int]:
        """Calculate how many notes in a song are playable with current layout.

        Returns:
            Tuple of (playable_count, total_count)
        """
        try:
            notes = parse_midi(song_path)
        except Exception:
            return (0, 0)

        playable = 0
        total = len(notes)
        for note in notes:
            result = self.player._resolve_key(note.midi_note)
            if result is not None:
                playable += 1

        return (playable, total)

    def _metrics_group(self) -> tuple[str, str]:
        mode = self.player.game_mode
        if mode == GameMode.HEARTOPIA:
            layout = self.player.key_layout.name
        elif mode == GameMode.WHERE_WINDS_MEET:
            layout = self.player.wwm_layout.name
        else:
            layout = "DEFAULT"
        return mode.name, layout

    def _set_sharing(self, enabled: bool) -> None:
        self._config["share_usage"] = enabled
        if not enabled:
            self._configure_metrics(False)
        if not self._save_config():
            self._config["share_usage"] = False
            self._configure_metrics(False)
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(
                self.window,
                "Could not save privacy settings",
                "Usage sharing is off for this session. Maestro could not save your choice. "
                "Check write access to the settings folder and try again.",
            )
            if self.window:
                self.window.set_sharing_checked(False)
            return
        if enabled:
            self._configure_metrics(True)
            self._sample_metrics()

    def _configure_metrics(self, enabled: bool) -> None:
        import sqlite3

        try:
            if not enabled and self._error_counts is not None:
                self.logger.removeHandler(self._error_counts)
                self._error_counts = None
            self.metrics.configure(enabled)
        except (OSError, sqlite3.Error) as error:
            self.metrics.enabled = False
            self.logger.warning("Usage storage unavailable: %s", error)

    def _record_click(self, event: str) -> None:
        self.metrics.record(activity={event: 1})

    def _finish_metrics(self) -> None:
        self._collect_metrics(closing_session=True)

    def _sample_metrics(self) -> None:
        self._collect_metrics(closing_session=False)

    def _collect_metrics(self, closing_session: bool) -> None:
        if self.window and self.metrics.enabled:
            self.metrics.context = environment(self.window.width(), self.window.height())
            self.metrics.context["preferences"] = preferences(self._config)
            first_sample = self._error_counts is None
            if self._error_counts is None:
                self._error_counts = ErrorCounts()
                self.logger.addHandler(self._error_counts)
            activity = self._error_counts.drain(closing_session)
            if first_sample:
                activity["sessions"] = 1
            self.metrics.record(activity=activity)
            self.metrics.flush()

    def _record_validation(self, issue: str) -> None:
        if self.metrics.enabled:
            self.metrics.record(*self._metrics_group(), (issue,))

    def _on_play(self, song_path, source: str = "play_button") -> None:
        """Handle play request from GUI."""
        from PySide6.QtCore import QTimer

        # Ignore play requests that arrive while a countdown is already running
        # or while the player is active. The player.state check also covers
        # rapid double-click, and the countdown guard covers the "pre-play"
        # window where player.state is still STOPPED.
        if self._countdown > 0 or self.player.state != PlaybackState.STOPPED:
            return

        song_path = Path(song_path) if not isinstance(song_path, Path) else song_path
        self.player.stop()
        self.player.on_session_end = None
        if self.metrics.enabled:
            game, layout = self._metrics_group()
            generation = self.metrics.generation
            preview = "preview_on" if self._config.get("show_preview") else "preview_off"
            self.metrics.record(game, layout, ("attempt", source, preview))
            self.player.on_session_end = lambda outcomes: self.metrics.record(
                game, layout, outcomes, generation=generation
            )

        # Track recently played
        recently = self._config.get("recently_played", [])
        song_name = song_path.stem
        if song_name in recently:
            recently.remove(song_name)
        recently.insert(0, song_name)
        self._config["recently_played"] = recently[:20]  # Cap at 20
        self._save_config()

        try:
            self.player.load(song_path)
        except Exception as e:
            error_msg = f"Cannot play {song_path.name}: {e}"
            self.logger.error(f"Failed to load '{song_path}': {e}")
            if self.window:
                self.window.signals.error_occurred.emit(error_msg)
            return

        # Start countdown using QTimer instead of sleep-based thread
        self._countdown = self._config.get("countdown_delay", self.STARTUP_DELAY_DEFAULT)
        if self.window:
            self.window.signals.countdown_tick.emit(self._countdown)

        self._countdown_timer = QTimer()
        self._countdown_timer.timeout.connect(self._countdown_step)
        self._countdown_timer.start(1000)

    def _countdown_step(self) -> None:
        """Handle one tick of the countdown timer."""
        self._countdown -= 1

        if self.window:
            self.window.signals.countdown_tick.emit(self._countdown)

        if self._countdown <= 0:
            if self._countdown_timer:
                self._countdown_timer.stop()
                self._countdown_timer = None
            if self.player.state == PlaybackState.STOPPED:
                self.player.play()

    def _get_state_string(self) -> str:
        """Get current playback state as string."""
        if self._countdown > 0:
            return f"Starting in {self._countdown}..."
        return self.player.state.name.capitalize()

    def _get_current_song_name(self) -> str | None:
        """Get current song name."""
        if self.player.current_song:
            return self.player.current_song.stem
        return None

    def play(self) -> None:
        """Start playback of the currently selected song in the GUI."""
        if self.window is None:
            return
        song = self.window._dashboard._song_list.get_selected_song()
        if song is None:
            return
        # _on_play internally guards against countdown / active playback,
        # so the auto-minimize below only runs if a fresh countdown started.
        countdown_before = self._countdown
        self._on_play(song, "hotkey")
        if self._countdown != countdown_before and self.window._should_auto_minimize():
            self.window.showMinimized()
            self.window._auto_minimized = True

    def stop(self) -> None:
        """Stop playback."""
        if self._countdown > 0 and self.player.on_session_end:
            self.player.on_session_end(("stopped",))
        self._countdown = 0
        if self._countdown_timer:
            self._countdown_timer.stop()
            self._countdown_timer = None
        # Mark as stopped before player.stop() so _push_state_updates
        # won't detect a Playing→Stopped transition (which would falsely
        # emit song_finished on a manual stop).
        self._prev_push_state = "Stopped"
        self.player.stop()

    def _exit(self) -> None:
        """Exit the application."""
        from PySide6.QtWidgets import QApplication

        # Idempotency guard: rapid Ctrl+C or SIGINT+SIGTERM overlap can
        # otherwise re-enter mid-cleanup (joining listener / stopping workers).
        if self._exiting:
            return
        self._exiting = True

        print("\nExiting...")
        self._save_config()
        self.stop()
        if self.window is not None:
            self.window.stop_workers()
        if self._listener:
            # pynput Listener inherits from threading.Thread; stop() is
            # non-blocking, so join to ensure no late on_press callback
            # fires against torn-down Qt objects.
            self._listener.stop()
            self._listener.join(timeout=1.0)
        QApplication.quit()

    def start(self) -> None:
        """Start the application with Qt event loop on main thread."""
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication

        # Set AppUserModelID so Windows taskbar shows our icon instead of
        # the default Python/PyInstaller icon.
        if sys.platform == "win32":
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("maestro.app")

        app = QApplication(sys.argv)

        # Set app icon immediately — BEFORE any window is shown.
        # Windows assigns the taskbar icon when the first window appears,
        # so this must happen before the splash screen.
        from PySide6.QtGui import QIcon

        if getattr(sys, "frozen", False):
            _base = Path(getattr(sys, "_MEIPASS", ""))
        else:
            _base = Path(__file__).resolve().parent.parent.parent
        # Prefer .ico (multi-size, better for Windows taskbar), fall back to .png
        _icon_path = _base / "assets" / "icon.ico"
        if not _icon_path.exists():
            _icon_path = _base / "assets" / "icon.png"
        if _icon_path.exists():
            app.setWindowIcon(QIcon(str(_icon_path)))

        # Show splash screen immediately (before heavy imports)
        from maestro.gui.splash import SplashScreen

        splash = SplashScreen()
        splash.show()
        app.processEvents()

        # Stage 1: Load theme
        splash.set_progress(20, "Loading theme...")
        app.processEvents()
        from maestro.gui.theme import apply_theme

        apply_theme(app, dark=self._config.get("theme", "dark") == "dark")
        from maestro.gui.privacy import review_choices

        splash.hide()
        if not review_choices(self._config):
            splash.close()
            return
        self._set_sharing(self._config.get("share_usage") is True)
        splash.show()

        # Stage 2: Load GUI modules
        splash.set_progress(50, "Loading interface...")
        app.processEvents()
        from maestro.gui import MainWindow

        # Stage 3: Build main window (scans songs folder)
        splash.set_progress(80, "Preparing songs...")
        app.processEvents()
        self.window = MainWindow(
            songs_folder=self.songs_folder,
            config=self._config,
        )
        self._connect_signals()

        # Send initial favorites to GUI (skip if first launch — disclaimer not yet accepted)
        if self._config.get("disclaimer_accepted", False):
            self.window.signals.favorites_loaded.emit(self._get_favorites())

        # Stage 4: Show window and close splash
        splash.set_progress(100, "Ready")
        app.processEvents()
        self.window.show()
        self._sample_metrics()
        app.aboutToQuit.connect(self._finish_metrics)
        self._metrics_timer = QTimer()
        self._metrics_timer.timeout.connect(self._sample_metrics)
        self._metrics_timer.start(15 * 60 * 1000)
        splash.close()
        splash.deleteLater()

        # Start pynput listener (non-blocking, runs in its own thread)
        self._setup_listener()

        # Start 200ms update timer for state pushes
        self._update_timer = QTimer()
        self._update_timer.timeout.connect(self._push_state_updates)
        self._update_timer.start(200)

        # Signal handlers — need a timer for signal delivery in Qt
        def _handle_signal(signum, frame):
            self.player._release_all_keys()
            self._exit()

        signal.signal(signal.SIGINT, _handle_signal)
        signal.signal(signal.SIGTERM, _handle_signal)

        # Timer to allow Python signal handlers to fire within Qt event loop
        self._signal_timer = QTimer()
        self._signal_timer.timeout.connect(lambda: None)
        self._signal_timer.start(500)

        # Show help text
        play_name = self._config.get("play_key", "f2").upper()
        stop_name = self._config.get("stop_key", "f3").upper()
        emergency_name = self._config.get("emergency_stop_key", "escape").upper()

        print("Maestro ready!")
        print(f"  {play_name}: Play")
        print(f"  {stop_name}: Stop playback")
        print(f"  {emergency_name}: Emergency stop")
        print("  Ctrl+C: Exit")
        print()

        sys.exit(app.exec())

    def _restart_listener(self) -> None:
        """Stop the current listener and start a new one with updated hotkeys."""
        if self._listener:
            self._listener.stop()
            self._listener = None
        self._setup_listener()

    def _setup_listener(self) -> None:
        """Set up and start the pynput keyboard listener."""
        from PySide6.QtCore import QTimer

        play_key = self._get_hotkey("play_key", "f2")
        stop_key = self._get_hotkey("stop_key", "f3")
        emergency_key = self._get_hotkey("emergency_stop_key", "escape")

        def on_press(key):
            # pynput runs on a background thread — all Qt operations (QTimer
            # creation, widget access) must be dispatched to the main thread.
            # QTimer.singleShot(0, receiver, slot) is thread-safe and queues
            # the call on the receiver's (main) thread event loop.
            window = self.window
            if window is None:
                return
            if key == play_key:
                QTimer.singleShot(0, window, self.play)
            elif key == stop_key:
                QTimer.singleShot(0, window, self.stop)
            # Escape is ALWAYS an emergency stop, regardless of config
            if (
                key == keyboard.Key.esc
                or key == emergency_key
                and emergency_key != keyboard.Key.esc
            ):

                def _emergency():
                    self.player._release_all_keys()
                    self.stop()

                QTimer.singleShot(0, window, _emergency)

        self._listener = keyboard.Listener(on_press=on_press)
        self._listener.start()


def main():
    """Entry point."""
    app = Maestro()
    app.start()


if __name__ == "__main__":
    main()
