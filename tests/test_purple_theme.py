"""Offline smoke checks for the institutional purple dashboard theme.

Check link-to-section consistency without starting Streamlit or touching SQLite.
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

    def test_python_files_parse(self):
        for path in ("src/app/purple_theme.py", "src/app/ws_dashboard.py"):
            with self.subTest(path=path):
                ast.parse((ROOT / path).read_text(encoding="utf-8"))

    def test_navigation_links_point_to_real_sections(self):
        nav_destinations = set(re.findall(r'href="#(vn-[a-z-]+)"', self.theme))
        dashboard_destinations = set(
            re.findall(r'section_anchor\("(vn-[a-z-]+)"', self.dashboard)
        )
        dashboard_destinations.add("vn-ho-tro")  # Footer HTML
        self.assertTrue(nav_destinations)
        self.assertTrue(nav_destinations.issubset(dashboard_destinations))

    def test_correct_support_details_no_english_toggle(self):
        self.assertIn("nghivhgk24414h@st.uel.edu.vn", self.theme)
        self.assertIn("0886364653", self.theme)
        self.assertIn("669 Đỗ Mười", self.theme)
        self.assertIn("Ms. Nghi", self.theme)
        self.assertNotIn("ENGLISH", self.theme)
        self.assertNotIn('href="#"', self.theme)

    def test_backend_still_uses_real_data_and_pdf(self):
        self.assertIn('src.reports.pdf_sections', self.dashboard)
        self.assertIn('DB_PATH = ROOT / "data" / "vn_breadth.db"', self.dashboard)
        self.assertIn('ws_stock_snapshots', self.dashboard)
        self.assertIn('st.download_button', self.dashboard)


if __name__ == "__main__":
    unittest.main()
