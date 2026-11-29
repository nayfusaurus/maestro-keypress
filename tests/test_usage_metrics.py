# SPDX-License-Identifier: MPL-2.0
import json
import sqlite3
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from unittest.mock import Mock

import requests

from maestro.gui.privacy import WelcomeDialog, review_choices
from maestro.metrics import UsageMetrics


def test_welcome_requires_terms_but_sharing_is_optional(qtbot):
    dialog = WelcomeDialog()
    qtbot.addWidget(dialog)
    assert not dialog.proceed.isEnabled()
    assert dialog.sharing.isChecked()
    dialog.sharing.setChecked(False)
    dialog.terms.setChecked(True)
    dialog.proceed.click()
    assert dialog.result() == dialog.DialogCode.Accepted
    assert not dialog.sharing.isChecked()


def test_offline_retry_and_opt_out(tmp_path, monkeypatch):
    post = Mock(side_effect=requests.ConnectionError)
    monkeypatch.setattr("maestro.metrics.requests.post", post)
    store = UsageMetrics(tmp_path, "https://metrics.example/report")
    store.configure(False)
    store.record()
    store.flush()
    assert not store.path.exists()
    post.assert_not_called()

    store.configure(True)
    store.context = {"windows": "11/26100", "language": "en-US", "width": 5, "height": 3}
    store.record()
    store._send(store.generation)
    baseline = json.loads(post.call_args.kwargs["data"])
    assert baseline["groups"] == {}
    store.record("HEARTOPIA", "KEYS_22", ("attempt", "started"))
    post.side_effect = None
    post.return_value.status_code = 204
    store._send(store.generation)
    report = json.loads(post.call_args.kwargs["data"])
    assert report["installation"] == baseline["installation"]
    public = Ed25519PublicKey.from_public_bytes(bytes.fromhex(report["installation"]))
    public.verify(bytes.fromhex(post.call_args.kwargs["headers"]["X-Maestro-Signature"]),
                  b"Maestro/report/v1\0" + post.call_args.kwargs["data"])
    restarted = UsageMetrics(tmp_path, store.url)
    restarted.configure(True)
    assert restarted.signer.public_key().public_bytes_raw().hex() == report["installation"]
    assert report["revision"] > baseline["revision"]
    assert report["groups"] == {"HEARTOPIA/KEYS_22": {"attempt": 1, "started": 1}}
    assert set(report) == {
        "schema",
        "installation",
        "day",
        "version",
        "revision",
        "device",
        "groups",
    }
    post.reset_mock()
    store._send(store.generation)
    post.assert_not_called()

    old_generation = store.generation
    store.configure(False)
    store.record("HEARTOPIA", "KEYS_22", ("completed",), generation=old_generation)
    store.flush()
    assert not store.path.exists()
    store.configure(True)
    with sqlite3.connect(store.path) as db:
        assert store.signer.public_key().public_bytes_raw().hex() != report["installation"]
        assert db.execute("SELECT count(*) FROM daily").fetchone()[0] == 0


def test_upgrade_cancel_accept_without_sharing_and_restart(monkeypatch):
    dialog = Mock()
    factory = Mock(return_value=dialog)
    monkeypatch.setattr("maestro.gui.privacy.WelcomeDialog", factory)
    config = {"disclaimer_accepted": True}
    dialog.exec.return_value = 0
    assert not review_choices(config)
    assert config == {"disclaimer_accepted": True}
    dialog.exec.return_value = 1
    dialog.sharing.isChecked.return_value = False
    assert review_choices(config)
    assert config["share_usage"] is False
    assert review_choices(config.copy())
    assert factory.call_count == 2


def test_diagnostics_send_categories_and_preview_without_message_text(tmp_path, monkeypatch):
    import logging
    from maestro.metrics import ErrorCounts, preferences

    prefs = preferences({"show_preview": True, "play_key": "private text"})
    assert prefs["note_preview"] and prefs["play_key"] == "unknown"
    errors = ErrorCounts()
    errors.handle(logging.LogRecord("maestro", logging.ERROR, "parser.py", 4,
                                    "private text", (), None, "read_midi"))
    assert errors.drain(False) == {"error_midi_read": 1}
    assert errors.drain(True) == {"sessions_one": 1, "closed_session_errors": 1}
    store = UsageMetrics(tmp_path, "https://example.test/report")
    store.configure(True)
    store.context = dict(windows="unknown", language="unknown", width=5, height=3, preferences=prefs)
    store.record("HEARTOPIA", "KEYS_22", ("attempt", "double_click", "preview_on"))
    store.record(activity={"kofi": 1})
    post = Mock()
    post.return_value.status_code = 204
    monkeypatch.setattr("maestro.metrics.requests.post", post)
    store._send(store.generation)
    body = json.loads(post.call_args.kwargs["data"])
    assert body["schema"] == 2
    assert body["device"]["activity"] == {"kofi": 1}
    assert body["groups"]["HEARTOPIA/KEYS_22"]["preview_on"] == 1
    assert "private text" not in str(body)


def test_upgrade_to_signed_identity_preserves_only_unsent_snapshots(tmp_path):
    store = UsageMetrics(tmp_path, "")
    with sqlite3.connect(store.path) as db:
        db.execute("CREATE TABLE identity (slot INTEGER PRIMARY KEY, id TEXT)")
        db.execute("INSERT INTO identity VALUES (1,'legacy')")
        db.execute("CREATE TABLE daily (day TEXT, version TEXT, revision INTEGER, sent INTEGER, payload TEXT, PRIMARY KEY(day,version))")
        db.executemany("INSERT INTO daily VALUES (?, '2.1.0', 2, ?, '{}')",
                       [("2026-11-28", 1), ("2026-11-29", 0)])
    store.configure(True)
    with sqlite3.connect(store.path) as db:
        assert db.execute("SELECT day FROM daily").fetchall() == [("2026-11-29",)]
        assert db.execute("SELECT count(*) FROM signing_key").fetchone() == (1,)
