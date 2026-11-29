# SPDX-License-Identifier: MPL-2.0
"""Tests for the Settings page."""

from maestro.gui.pages.settings_page import SettingsPage


class TestSettingsPage:
    def test_theme_toggle_emits_signal(self, qtbot):
        page = SettingsPage(config={"theme": "dark"})
        qtbot.addWidget(page)
        with qtbot.waitSignal(page.theme_changed, timeout=1000):
            page._theme_toggle.setChecked(False)

    def test_set_update_status(self, qtbot):
        page = SettingsPage(config={"theme": "dark"})
        qtbot.addWidget(page)
        page.set_update_status("Up to date")
        assert page._update_status.text() == "Up to date"


    def test_emergency_stop_label_fits_after_font_change(self, qtbot):
        from PySide6.QtWidgets import QLabel
        page = SettingsPage(config={})
        qtbot.addWidget(page)
        page.resize(1000, 680)
        page.show()
        label = next(w for w in page.findChildren(QLabel) if w.text() == "Emergency stop")
        font = label.font()
        font.setPointSize(16)
        label.setFont(font)
        qtbot.waitUntil(lambda: label.width() >= label.sizeHint().width())
