"""Offline regression checks for VN-Breadth multi-page Streamlit UX.

No Streamlit server, credentials, SQLite writes or external network required.
"""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PurpleThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.theme = (ROOT / "src/app/purple_theme.py").read_text(encoding="utf-8")
        cls.dashboard = (ROOT / "src/app/ws_dashboard.py").read_text(encoding="utf-8")
        tree = ast.parse(cls.theme)
        cls.pages = next(
            ast.literal_eval(node.value)
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "PAGES" for t in node.targets)
        )

    def test_python_files_parse(self):
        for path in ("src/app/purple_theme.py", "src/app/ws_dashboard.py"):
            with self.subTest(path=path):
                ast.parse((ROOT / path).read_text(encoding="utf-8"))

    def test_routes_are_real_pages_not_scroll_anchors(self):
        keys = [key for key, _ in self.pages]
        self.assertEqual(len(keys), len(set(keys)), "Duplicate page keys")
        self.assertEqual(set(keys), {
            "home", "overview", "market", "indicators", "history",
            "stocks", "reports", "quality", "support",
        })
        self.assertIn('href="?page={key}"', self.theme)
        self.assertIn('st.query_params.get("page", "home")', self.dashboard)
        self.assertNotIn('href="#vn-', self.theme)
        self.assertNotIn('section_anchor(', self.dashboard)

    def test_only_selected_page_is_rendered(self):
        self.assertIn('if page == "home":', self.dashboard)
        self.assertIn('if page == "quality":', self.dashboard)
        self.assertIn('if page == "support":', self.dashboard)
        self.assertIn('if page == "overview":', self.dashboard)
        self.assertIn('elif page == "market":', self.dashboard)
        self.assertIn('elif page in ("history", "indicators"):', self.dashboard)
        self.assertIn('elif page in ("stocks", "reports"):', self.dashboard)
        self.assertIn('render_home_intro()', self.dashboard)
        self.assertIn('render_page_intro(page)', self.dashboard)
        self.assertIn('render_support_page()', self.dashboard)

    def test_real_chart_interactivity(self):
        self.assertIn("go.Frame(", self.dashboard)
        self.assertIn('method="animate"', self.dashboard)
        self.assertIn('return add_chart_playback(fig', self.dashboard)
        self.assertIn("prefers-reduced-motion", self.theme)

    def test_support_details_no_inert_links_or_language_toggle(self):
        self.assertIn("nghivhgk24414h@st.uel.edu.vn", self.theme)
        self.assertIn("0886364653", self.theme)
        self.assertIn("669 Đỗ Mười", self.theme)
        self.assertIn("Ms. Nghi", self.theme)
        self.assertNotIn("ENGLISH", self.theme)
        self.assertNotIn('href="#"', self.theme)

    def test_unchanged_backend_and_export_paths(self):
        self.assertIn('src.reports.pdf_sections', self.dashboard)
        self.assertIn('DB_PATH = ROOT / "data" / "vn_breadth.db"', self.dashboard)
        self.assertIn('ws_stock_snapshots', self.dashboard)
        self.assertIn('ws_universe_membership', self.dashboard)
        self.assertIn('st.download_button', self.dashboard)
        self.assertIn('sqlite3.connect(f"file:{DB_PATH}?mode=ro"', self.dashboard)
        self.assertIn('multi_session_divergence(', self.dashboard)
        self.assertIn('cumulative_ad_series(', self.dashboard)


if __name__ == "__main__":
    unittest.main()
