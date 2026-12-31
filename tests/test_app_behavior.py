from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock, patch

import app


class AppBehaviorTests(TestCase):
    def setUp(self):
        self.controller = app.QuotaTrayApp.__new__(app.QuotaTrayApp)
        c = self.controller
        c.detected = {"codex": "Codex", "gemini": "Antigravity", "claude": "Claude Code"}
        c.running_sources = frozenset()
        c.cfg = {"slots": ["gemini", "claude"], "sources": [], "hidden": []}
        c.subscription_names = Mock(return_value={"codex": "", "gemini": ""})
        c.readings = {}
        c.ag_groups = {}
        c.ag_error = ""
        c._last_install_scan = 100
        c.checked = {"claude": 95}
        c.last_ag = 95
        c.jobs = {}
        c.worker = Mock()
        c.worker.isRunning.return_value = False
        c.ag_worker = Mock()
        c.ag_worker.isRunning.return_value = False
        c.flyout = Mock()
        c.flyout.isVisible.return_value = False
        c.flyout.isActiveWindow.return_value = False
        c.flyout.isMinimized.return_value = False
        c.flyout.snap = NS(primary=None, secondary=None, error="")
        c.flyout.buttons = {"refresh": Mock()}
        c.button, c.pill, c.tray = Mock(), Mock(), Mock()
        c.button.isVisible.return_value = False
        c.pill.isVisible.return_value = False
        c.tray.isVisible.return_value = True
        c.tray.geometry.return_value.contains.return_value = False
        c.dock = Mock()
        c.menu = Mock()
        c.menu.isVisible.return_value = False
        c.dialog = None
        c.act_toggle = Mock()
        c.position_flyout = Mock()
        c._pinned = False
        c._resume_panel = False
        c._panel_open_guard = 0
        c._panel_open_foreground = None
        c._tray_last_toggle = -1000
        c.mode = "icon"

    def test_dashboard_and_settings_are_separate(self):
        c = self.controller
        self.assertEqual(set(c.source_names()), {"codex", "gemini", "claude"})
        self.assertEqual(set(c.dashboard_source_names()), {"codex"})
        self.assertEqual(c.slot_ids(), ["gemini", "claude"])
        self.assertEqual(c.slot_ids(runtime_only=True), ["", ""])
        c.running_sources = frozenset({"gemini"})
        self.assertEqual(c.slot_ids(runtime_only=True), ["gemini", ""])

    def test_cached_closed_source_does_not_reappear(self):
        c = self.controller
        quota = NS(expired=False, remaining_percent=60)
        c.readings["claude"] = app.Reading("Claude Code", "原生订阅", quota)
        with patch("app.make_tray_icon"):
            c.render_rows()
            self.assertEqual([row.name for row in c.flyout.rows], ["Codex"])
            c.running_sources = frozenset({"claude", "gemini"})
            c.render_rows()
            self.assertEqual({row.name for row in c.flyout.rows}, {"Codex", "Claude Code", "Antigravity"})
            c.cfg["hidden"] = ["gemini"]
            c.render_rows()
            self.assertEqual({row.name for row in c.flyout.rows}, {"Codex", "Claude Code"})

    def test_open_and_close_trigger_render_and_refresh(self):
        c = self.controller
        c.render_rows, c.refresh = Mock(), Mock()
        with patch("app.running_source_ids", side_effect=[frozenset({"claude", "gemini"}), None,
                    frozenset()]), patch("app.discover", return_value=c.detected), patch("app.time.monotonic", return_value=103):
            c.detect_changes()
            self.assertEqual(c.running_sources, {"claude", "gemini"})
            self.assertNotIn("claude", c.checked)
            self.assertEqual(c.last_ag, -1000)
            c.detect_changes()  # Failed enumeration must not erase the known state.
            self.assertEqual(c.render_rows.call_count, 1)
            c.detect_changes()
        self.assertEqual(c.running_sources, frozenset())
        self.assertEqual(c.render_rows.call_count, 2)
        self.assertEqual(c.refresh.call_count, 2)

    def test_closed_clients_not_polled(self):
        c = self.controller
        with patch("app.SourceWorker") as source_worker:
            c.refresh(force=True)
            source_worker.assert_not_called()
            c.ag_worker.start.assert_not_called()
            c.worker.start.assert_called_once()
            c.running_sources = frozenset({"claude", "gemini"})
            c.refresh(force=True)
            source_worker.assert_called_once_with("claude", None)
            c.ag_worker.start.assert_called_once()

    def test_tray_double_click_debounce(self):
        c = self.controller
        c.toggle_flyout = Mock()
        with patch("app.QApplication") as application, patch("app.time.monotonic", side_effect=[100, 100.1, 101]):
            application.doubleClickInterval.return_value = 500
            c._on_tray_activated(app.QSystemTrayIcon.Trigger)
            c._on_tray_activated(app.QSystemTrayIcon.DoubleClick)
            c._on_tray_activated(app.QSystemTrayIcon.Trigger)
        self.assertEqual(c.toggle_flyout.call_count, 2)

    def test_show_restores_minimized_and_defers_refresh(self):
        c = self.controller
        c.flyout.isVisible.return_value = True
        c.flyout.isMinimized.return_value = True
        c.flyout.drag_offset = "stale"
        c.refresh = Mock()
        with patch("app.QTimer") as timer, patch("app.foreground_window", return_value=42), patch("app.time.monotonic", return_value=100):
            c.toggle_flyout()
            c.flyout.showNormal.assert_called_once()
            c.flyout.raise_.assert_called_once()
            self.assertIsNone(c.flyout.drag_offset)
            self.assertGreater(c._panel_open_guard, 100)
            c.refresh.assert_not_called()
            timer.singleShot.assert_called_once_with(100, c.refresh)

    def test_foreground_guard_and_other_screen(self):
        c = self.controller
        c.flyout.isVisible.return_value = True
        c.hide_flyout = Mock()
        c._panel_open_foreground = 42
        with patch("app.time.monotonic", return_value=100), patch("app.foreground_window", return_value=42), patch("app.fullscreen_on_monitor", return_value=True) as full:
            c.sync_visibility()
            full.assert_called_once_with(c.flyout)
        c.hide_flyout.assert_not_called()
        with patch("app.time.monotonic", return_value=103), patch("app.foreground_window", return_value=43), patch("app.fullscreen_on_monitor", return_value=True):
            c.sync_visibility()
        c.hide_flyout.assert_called_once()

    def test_focus_loss_during_open_does_not_hide(self):
        c = self.controller
        c.flyout.isVisible.return_value = True
        c.hide_flyout = Mock()
        c._panel_open_guard = 101.2
        with patch("app.QApplication") as application, patch("app.time.monotonic", side_effect=[100, 102]):
            application.activePopupWidget.return_value = None
            c._handle_flyout_deactivate()
            c.hide_flyout.assert_not_called()
            c._handle_flyout_deactivate()
        c.hide_flyout.assert_called_once()
