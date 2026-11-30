"""Submission handoff smoke guards: protect reproducible paths and honesty.

These tests are offline and do not access VPS, Telegram, NEO or market data.
"""
from pathlib import Path
from unittest import TestCase


ROOT = Path(__file__).resolve().parents[1]


class SubmissionSourceHandoffTests(TestCase):
    def test_entrypoint_runs_ws_collector_not_legacy_rest_polling(self):
        runner=(ROOT/"run_collector.sh").read_text(encoding="utf-8")
        self.assertIn("src.data.ws_collector",runner)
        self.assertNotIn('"$PYTHON" src/data/collector.py',runner)
        self.assertIn("systemctl is-active --quiet vn-breadth-ws.service",runner)
        self.assertIn("flock",runner)

    def test_dashboard_service_matches_actual_production_entrypoint(self):
        unit=(ROOT/"deploy/vn-breadth-streamlit.service").read_text(encoding="utf-8")
        self.assertIn("src/app/ws_dashboard.py",unit)
        self.assertIn("--server.address=127.0.0.1",unit)
        self.assertIn("--server.port=8502",unit)
        self.assertIn("WorkingDirectory=/root/neo-api-project",unit)
        self.assertNotIn("src/app/dashboard.py",unit)

    def test_retention_units_use_guarded_ten_session_rollover_after_hours(self):
        unit=(ROOT/"deploy/vn-breadth-retention.service").read_text(encoding="utf-8")
        timer=(ROOT/"deploy/vn-breadth-retention.timer").read_text(encoding="utf-8")
        self.assertIn("src.data.ws_retention --sessions 10 --apply",unit)
        self.assertIn("OnCalendar=Mon..Fri *-*-* 16:30:00 Asia/Ho_Chi_Minh",timer)
        self.assertIn("Persistent=false",timer)

    def test_readme_does_not_promise_reproduction_without_market_data(self):
        readme=(ROOT/"README.md").read_text(encoding="utf-8")
        self.assertIn("chưa có SQLite mẫu",readme)
        self.assertIn("không chứa dữ liệu thị trường riêng từ VPS",readme)
        self.assertIn("deploy/vn-breadth-streamlit.service",readme)
        self.assertIn("src.data.ws_collector",readme)
        self.assertIn("data_sample/README.md",readme)
        self.assertIn("chỉ trên máy chưa có systemd web đang chạy",readme)

    def test_telegram_chart_has_explicit_pillow_dependency(self):
        chart=(ROOT/"src/alerts/telegram_chart.py").read_text(encoding="utf-8")
        requirements=(ROOT/"requirements_full_market.txt").read_text(encoding="utf-8")
        self.assertIn("from PIL import Image, ImageDraw",chart)
        self.assertIn("Pillow>=",requirements)

    def test_dashboard_docs_are_current_and_single_lookup_is_preserved(self):
        doc=(ROOT/"docs/WS_DASHBOARD_SETUP.md").read_text(encoding="utf-8")
        self.assertIn("src/app/ws_dashboard.py",doc)
        self.assertIn("một ô",doc)
        self.assertIn("không có `data/vn_breadth.db`",doc)
        self.assertNotIn("Upload `VN_Breadth_WS_Dashboard.zip`",doc)
        collector=(ROOT/"docs/WS_COLLECTOR_SETUP.md").read_text(encoding="utf-8")
        self.assertIn("src/data/ws_collector.py",collector)
        self.assertIn("không phải lệnh chạy", (ROOT/"README.md").read_text(encoding="utf-8"))
