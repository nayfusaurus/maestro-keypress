# SPDX-License-Identifier: MPL-2.0
"""Daily usage snapshots. Only open this store after the user enables sharing."""

import json
import locale
import logging
import os
import sqlite3
import sys
import threading
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import requests
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from maestro.gui.constants import APP_VERSION, BINDABLE_KEYS


def endpoint() -> str:
    url = os.getenv("MAESTRO_METRICS_URL", "").strip()
    bundled = Path(__file__).with_name("metrics_endpoint.txt")
    if not url and bundled.is_file():
        url = bundled.read_text(encoding="utf-8-sig").strip()
    return url if url.startswith("https://") and url.endswith("/report") else ""


def environment(width: int, height: int) -> dict:
    windows = language = "unknown"
    if sys.platform == "win32":
        import ctypes

        build = sys.getwindowsversion().build
        windows = f"{'11' if build >= 22000 else '10' if build >= 10240 else 'older'}/{build}"
        lang_id = ctypes.windll.user32.GetKeyboardLayout(0) & 0xFFFF
        language = locale.windows_locale.get(lang_id, "unknown").replace("_", "-")
    # Logical pixel ranges, in increments of 200. Never inspect other windows.
    return {
        "windows": windows,
        "language": language,
        "width": min(width // 200, 50),
        "height": min(height // 200, 50),
    }


def preferences(config: dict) -> dict:
    values = {
        "note_preview": config.get("show_preview") is True,
        "theme": "light" if config.get("theme") == "light" else "dark",
        "fullscreen": config.get("start_fullscreen") is True,
        "auto_minimize": config.get("auto_minimize_on_play", True) is True,
    }
    for action, fallback in (
        ("play_key", "f2"),
        ("stop_key", "f3"),
        ("emergency_stop_key", "escape"),
    ):
        key = config.get(action, fallback)
        values[action] = key if key in BINDABLE_KEYS.values() else "unknown"
    return values


class ErrorCounts(logging.Handler):
    """Keep fixed diagnostic categories in memory, without formatting log messages."""

    def __init__(self):
        super().__init__(logging.ERROR)
        self.pending: Counter[str] = Counter()
        self.total = 0

    def emit(self, record: logging.LogRecord) -> None:
        category = {
            ("parser", "read_midi"): "midi_read",
            ("main", "_on_play"): "song_load",
            ("player", "_key_down"): "key_down",
            ("player", "_release_unused"): "key_release",
            ("player", "_export_played_notes"): "export",
            ("midi_trim", "_atomic_save"): "midi_save",
            ("workers", "run"): "processing",
        }.get((record.module, record.funcName), "other")
        self.pending["error_" + category] += 1
        self.total += 1

    def drain(self, closing_session: bool) -> dict[str, int]:
        self.acquire()
        try:
            counts = dict(self.pending)
            self.pending.clear()
            if closing_session:
                bucket = (
                    "zero"
                    if not self.total
                    else "one"
                    if self.total == 1
                    else "two_to_four"
                    if self.total <= 4
                    else "five_plus"
                )
                counts["sessions_" + bucket] = 1
                counts["closed_session_errors"] = self.total
            return counts
        finally:
            self.release()


class UsageMetrics:
    def __init__(self, directory: Path, url: str):
        self.path = directory / "usage.sqlite"
        self.url = url
        self.enabled = False
        self.lock = threading.RLock()
        self.upload: threading.Thread | None = None
        self.context: dict = {}
        self.generation = 0
        self.signer: Ed25519PrivateKey | None = None

    def configure(self, enabled: bool) -> None:
        with self.lock:
            self.generation += 1
            self.enabled = False
            self.signer = None
            if not enabled:
                self.context = {}
                self.path.unlink(missing_ok=True)
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("""CREATE TABLE IF NOT EXISTS daily (
                    day TEXT, version TEXT, revision INTEGER, sent INTEGER, payload TEXT,
                    PRIMARY KEY(day,version))""")
                db.execute(
                    "CREATE TABLE IF NOT EXISTS signing_key (slot INTEGER PRIMARY KEY, secret BLOB NOT NULL)"
                )
                row = db.execute("SELECT secret FROM signing_key WHERE slot=1").fetchone()
                if row is None:
                    secret = Ed25519PrivateKey.generate().private_bytes_raw()
                    if sys.platform == "win32":
                        import win32crypt

                        try:
                            secret = win32crypt.CryptProtectData(
                                secret, "Maestro reporting", None, None, None, 1
                            )
                        except Exception as error:
                            raise OSError("Cannot protect local reporting key") from error
                    db.execute("INSERT INTO signing_key VALUES (1,?)", (secret,))
                    # Already reported snapshots belong to the old unsigned identity.
                    db.execute("DELETE FROM daily WHERE sent > 0")
                    db.execute("DROP TABLE IF EXISTS identity")
                else:
                    secret = row[0]
                if sys.platform == "win32":
                    import win32crypt

                    try:
                        _, secret = win32crypt.CryptUnprotectData(secret, None, None, None, 1)
                    except Exception as error:
                        raise OSError("Cannot unlock local reporting key") from error
                try:
                    signer = Ed25519PrivateKey.from_private_bytes(secret)
                except (ValueError, TypeError) as error:
                    raise OSError("Invalid local reporting key") from error
            self.signer = signer
            self.enabled = True

    def record(
        self,
        game: str = "",
        layout: str = "",
        counters: tuple[str, ...] = (),
        *,
        generation: int | None = None,
        activity: dict[str, int] | None = None,
    ) -> None:
        with self.lock:
            if not self.enabled or (generation is not None and generation != self.generation):
                return
            day = datetime.now(UTC).date().isoformat()
            try:
                with closing(sqlite3.connect(self.path, isolation_level="IMMEDIATE")) as db, db:
                    db.execute("DELETE FROM daily WHERE day < date('now','-7 days')")
                    row = db.execute(
                        "SELECT payload FROM daily WHERE day=? AND version=?", (day, APP_VERSION)
                    ).fetchone()
                    payload = json.loads(row[0]) if row else {"groups": {}}
                    changed = payload.get("device") != self.context
                    if not counters and not activity and not changed:
                        return
                    payload["device"] = self.context
                    if activity:
                        totals = payload.setdefault("activity", {})
                        for name, amount in activity.items():
                            totals[name] = min(100000, totals.get(name, 0) + amount)
                    if counters:
                        group = payload["groups"].setdefault(f"{game}/{layout}", {})
                        for name in counters:
                            group[name] = min(100000, group.get(name, 0) + 1)
                    db.execute(
                        """INSERT INTO daily VALUES (?,?,1,0,?)
                        ON CONFLICT(day,version) DO UPDATE SET revision=revision+1,payload=excluded.payload""",
                        (day, APP_VERSION, json.dumps(payload)),
                    )
            except (sqlite3.Error, OSError):
                return  # Telemetry storage must never interrupt playback.

    def flush(self) -> None:
        with self.lock:
            if not self.enabled or not self.url or (self.upload and self.upload.is_alive()):
                return
            self.upload = threading.Thread(target=self._send, args=(self.generation,), daemon=True)
            self.upload.start()

    def _send(self, generation: int) -> None:
        try:
            with self.lock:
                if not self.enabled or self.generation != generation:
                    return
                with closing(sqlite3.connect(self.path)) as db:
                    signer = self.signer
                    if signer is None:
                        return
                    iid = signer.public_key().public_bytes_raw().hex()
                    rows = db.execute("""SELECT day,version,revision,payload FROM daily
                        WHERE revision>sent ORDER BY day LIMIT 16""").fetchall()
            for day, version, revision, raw in rows:
                with self.lock:
                    if not self.enabled or self.generation != generation:
                        return
                body: dict = {
                    "schema": 1,
                    "installation": iid,
                    "day": day,
                    "version": version,
                    "revision": revision,
                    **json.loads(raw),
                }
                if "preferences" in body["device"]:
                    body["schema"] = 2
                    body["device"]["activity"] = body.pop("activity", {})
                encoded = json.dumps(body, separators=(",", ":")).encode("utf-8")
                signature = signer.sign(b"Maestro/report/v1\0" + encoded).hex()
                response = requests.post(
                    self.url,
                    data=encoded,
                    timeout=(2, 3),
                    allow_redirects=False,
                    headers={
                        "User-Agent": f"Maestro/{APP_VERSION}",
                        "Content-Type": "application/json",
                        "X-Maestro-Signature": signature,
                    },
                )
                if response.status_code != 204:
                    return
                with self.lock:
                    if not self.enabled or self.generation != generation:
                        return
                    with closing(sqlite3.connect(self.path)) as db, db:
                        db.execute(
                            "UPDATE daily SET sent=? WHERE day=? AND version=?",
                            (revision, day, version),
                        )
        except (requests.RequestException, sqlite3.Error, OSError):
            return  # Retry on the next timer or launch.
