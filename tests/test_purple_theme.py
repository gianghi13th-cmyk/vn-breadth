"""Offline regression checks for VN-Breadth multi-page Streamlit UX.

No Streamlit server, credentials, SQLite writes or external network required.
"""
import ast
import re
import unittest
from unittest.mock import patch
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
        self.assertEqual(keys, [
            "home", "overview", "history", "stocks", "news", "telegram", "events", "reports",
        ])
        from src.app.purple_theme import NAV_CHILDREN, VALID_PAGES, PAGE_GROUP
        self.assertEqual(NAV_CHILDREN["overview"], (
            ("overview", "Tổng quan"), ("market", "Diễn biến"),
            ("indicators", "Chỉ báo"),
        ))
        self.assertEqual(NAV_CHILDREN["history"], (
            ("history", "Lịch sử nhiều phiên"),
            ("comparison", "So sánh VNINDEX–VN30"),
            ("participation", "MA và phân ngành"),
        ))
        self.assertEqual(NAV_CHILDREN["events"], (
            ("events", "Nhật ký tín hiệu"),
            ("investigation", "Điều tra lệch pha"),
            ("quality", "Chất lượng dữ liệu"),
        ))
        self.assertEqual(VALID_PAGES, {
            "home", "overview", "market", "indicators", "history", "stocks",
            "comparison", "events", "reports", "quality", "support",
            "news", "investigation", "participation", "telegram",
        })
        self.assertEqual(PAGE_GROUP["market"], "overview")
        self.assertEqual(PAGE_GROUP["comparison"], "history")
        self.assertEqual(PAGE_GROUP["quality"], "events")
        self.assertIn('href="{href}"', self.theme)
        self.assertIn('href="{page_url(key, mode)}"', self.theme)
        self.assertIn('st.query_params.get("page", "home")', self.dashboard)
        self.assertIn("requested in VALID_PAGES", self.dashboard)
        self.assertNotIn('href="#vn-', self.theme)
        self.assertNotIn('section_anchor(', self.dashboard)

    def test_only_selected_page_is_rendered(self):
        self.assertIn('if page == "home":', self.dashboard)
        self.assertIn('if page == "quality":', self.dashboard)
        self.assertIn('if page == "support":', self.dashboard)
        self.assertIn('if page == "telegram":', self.dashboard)
        self.assertIn('if page == "overview":', self.dashboard)
        self.assertIn('elif page == "market":', self.dashboard)
        self.assertIn('elif page in ("history", "indicators"):', self.dashboard)
        self.assertIn('elif page in ("stocks", "reports"):', self.dashboard)
        self.assertIn('elif page == "comparison":', self.dashboard)
        self.assertIn('elif page == "events":', self.dashboard)
        self.assertIn('render_home_intro(mode)', self.dashboard)
        self.assertIn('render_page_intro(page)', self.dashboard)
        self.assertIn('render_support_page()', self.dashboard)

    def test_real_chart_interactivity(self):
        self.assertIn("go.Frame(", self.dashboard)
        self.assertIn('method="animate"', self.dashboard)
        self.assertIn('return add_chart_playback(fig', self.dashboard)
        self.assertIn("prefers-reduced-motion", self.theme)

    def test_project_html_uses_st_html_not_markdown(self):
        # Regression: only card #1 rendered while subsequent cards showed
        # raw <a href> source. st.html bypasses Markdown parsing.
        from src.app.purple_theme import (
            render_feature_cards, render_home_intro, render_footer, render_header,
            render_page_intro, render_support_page, render_home_hero,
        )

        renderers = (
            (render_feature_cards, {}),
            (render_home_intro, {}),
            (render_footer, {}),
            (render_header, {}),
            (render_page_intro, {"page": "overview"}),
            (render_support_page, {}),
            (render_home_hero, {}),
        )
        for renderer, kwargs in renderers:
            with self.subTest(renderer=renderer.__name__):
                with patch("src.app.purple_theme.st.html") as html, patch("src.app.purple_theme.st.markdown") as markdown:
                    renderer(**kwargs)
                    html.assert_called_once()
                    markdown.assert_not_called()
                    markup = html.call_args.args[0]
                    self.assertTrue(markup.lstrip().startswith("<"))

        with patch("src.app.purple_theme.st.html") as html:
            render_feature_cards()
            markup = html.call_args.args[0]
            self.assertEqual(markup.count('class="vb-feature"'), 8)
            self.assertEqual(markup.count('target="_self"'), 8)
            for page in ("overview", "market", "indicators", "stocks", "comparison", "events", "investigation", "news"):
                self.assertIn(f'href="?page={page}&amp;theme=light"', markup)


        with patch("src.app.purple_theme.st.html") as html:
            render_feature_cards(mode="dark")
            markup = html.call_args.args[0]
            self.assertEqual(markup.count('class="vb-feature"'), 8)
            for page in ("overview", "market", "indicators", "stocks", "comparison", "events", "investigation", "news"):
                self.assertIn(f'href="?page={page}&amp;theme=dark"', markup)

    def test_svg_vector_art_survives_streamlit_sanitization(self):
        # SVG must not be embedded directly in st.html: the live deployed
        # website stripped it and rendered empty nav/card icon slots.
        from src.app.purple_theme import (
            PAGES, PAGE_ICONS, ICON_PATHS,
            icon_svg, vector_icon_css, hero_chart_css,
            render_header, render_feature_cards,
        )
        from src.app.purple_theme import VALID_PAGES
        self.assertTrue(VALID_PAGES <= set(PAGE_ICONS))
        icon_css = vector_icon_css()
        self.assertIn("data:image/svg+xml,", icon_css)
        self.assertIn("-webkit-mask-image", icon_css)
        self.assertIn("mask-image", icon_css)
        self.assertIn("vb-icon-size-34", icon_css)

        for key in PAGE_ICONS:
            with self.subTest(page=key):
                self.assertIn(key, ICON_PATHS)
                element = icon_svg(PAGE_ICONS[key])
                self.assertIn('<span class="vb-icon vb-icon-', element)
                self.assertNotIn("<svg", element)
                self.assertIn('aria-hidden="true"', element)
                self.assertIn(f".vb-icon-{key}", icon_css)

        with patch("src.app.purple_theme.st.html") as html:
            render_header(mode="dark")
            markup = html.call_args.args[0]
            self.assertEqual(markup.count('class="vb-icon '), len(PAGES) + 1)
            self.assertNotIn("<svg", markup)
            self.assertIn("Chế độ sáng", markup)

        with patch("src.app.purple_theme.st.html") as html:
            render_feature_cards(mode="light")
            markup = html.call_args.args[0]
            self.assertEqual(markup.count('class="vb-feature"'), 8)
            self.assertEqual(markup.count('class="vb-feature-icon"'), 8)
            self.assertEqual(markup.count('class="vb-icon '), 8)
            self.assertNotIn("<svg", markup)

        chart_css = hero_chart_css()
        self.assertIn("data:image/svg+xml,", chart_css)
        self.assertIn(".vb-hero-visual .vb-illustration", chart_css)
        self.assertIn("vb-chart-scan", chart_css)
        with patch("src.app.purple_theme.st.html") as html:
            from src.app.purple_theme import render_home_hero
            render_home_hero()
            markup = html.call_args.args[0]
            self.assertIn('class="vb-illustration"', markup)
            self.assertIn('class="vb-chart-legend"', markup)
            self.assertNotIn("<svg", markup)

    def test_seven_primary_nav_items_and_contextual_submenus(self):
        from src.app.purple_theme import render_header, PAGES
        cases = (
            ("market", "overview", ("overview", "market", "indicators")),
            ("indicators", "overview", ("overview", "market", "indicators")),
            ("comparison", "history", ("history", "comparison", "participation")),
            ("quality", "events", ("events", "investigation", "quality")),
        )
        for page, parent, children in cases:
            with self.subTest(page=page):
                with patch("src.app.purple_theme.st.html") as html:
                    render_header(page=page, mode="dark")
                    output = html.call_args.args[0]
                    main, _, sub = output.partition('<nav class="vb-subnav"')
                    self.assertEqual(main.count('class="vb-active"'), 1)
                    self.assertEqual(main.count('class="vb-icon '), len(PAGES) + 1)
                    self.assertIn(f'href="?page={parent}&amp;theme=dark"', main)
                    self.assertIn('class="vb-subnav-active" aria-current="page"', sub)
                    for child in children:
                        self.assertIn(f'href="?page={child}&amp;theme=dark"', sub)
                    self.assertIn(f'href="?page={page}&amp;theme=light"', main)
                    self.assertNotIn('href="?page=support&amp;theme=dark"', main)
        for page in ("home", "stocks", "reports", "support", "news"):
            with self.subTest(standalone=page):
                with patch("src.app.purple_theme.st.html") as html:
                    render_header(page=page)
                    self.assertNotIn('<nav class="vb-subnav"', html.call_args.args[0])

    def test_support_route_only_linked_in_footer(self):
        from src.app.purple_theme import render_header, render_footer
        with patch("src.app.purple_theme.st.html") as html:
            render_header(page="home", mode="light")
            self.assertNotIn('href="?page=support&amp;theme=light"', html.call_args.args[0])
        with patch("src.app.purple_theme.st.html") as html:
            render_footer(mode="dark")
            output = html.call_args.args[0]
            self.assertIn('href="?page=support&amp;theme=dark"', output)
            self.assertIn("Hỗ trợ", output)

    def test_theme_switch_preserves_route_and_mode(self):
        from src.app.purple_theme import (
            normalise_theme, page_url, render_header, setup_theme,
        )
        self.assertEqual(normalise_theme("dark"), "dark")
        self.assertEqual(normalise_theme("light"), "light")
        self.assertEqual(normalise_theme("unexpected"), "light")
        self.assertEqual(page_url("reports", "dark"), "?page=reports&amp;theme=dark")

        with patch("src.app.purple_theme.st.html") as html:
            render_header(page="market", mode="dark")
            rendered = html.call_args.args[0]
            self.assertIn('href="?page=market&amp;theme=light"', rendered)
            self.assertIn('href="?page=reports&amp;theme=dark"', rendered)
            self.assertIn('aria-current="page"', rendered)

        with patch("src.app.purple_theme.st.markdown") as markdown:
            setup_theme("light")
            self.assertEqual(markdown.call_count, 2)
        with patch("src.app.purple_theme.st.markdown") as markdown:
            setup_theme("dark")
            self.assertEqual(markdown.call_count, 3)

    def test_hero_diagram_is_decorative_and_ctas_are_real(self):
        from src.app.purple_theme import render_home_hero
        with patch("src.app.purple_theme.st.html") as html:
            render_home_hero(mode="dark")
            rendered = html.call_args.args[0]
            self.assertIn('class="vb-illustration"', rendered)
            self.assertIn("ĐỒ THỊ MINH HỌA", rendered)
            self.assertIn('href="?page=overview&amp;theme=dark"', rendered)
            self.assertIn('href="?page=reports&amp;theme=dark"', rendered)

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
