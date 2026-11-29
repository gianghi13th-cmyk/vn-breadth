"""Website/PDF parity regression, using source-grounded facts only.

No exchange calls, fake market feed, background job or binary fixtures.
Capture ReportLab paragraph inputs to inspect the ACTUAL text handed to PDF.
"""
from __future__ import annotations

from pathlib import Path
from unittest import TestCase
from reportlab.platypus import PageBreak
from unittest.mock import patch

from src.analytics.ws_editorial_insights import market_story
from src.analytics.ws_stock_insights import stock_story
from src.reports import premium_report
from src.reports.pdf_sections import SECTION_TITLES, build_section_pdf


def index(code="VNINDEX", minute="09:05", change=.49, up=164, down=136,
          date="2026-11-23",value=1250.5):
    ts=f"{date}T{minute}+07:00"
    return dict(
        index_code=code,trading_date=date,minute_bucket=ts,
        source_ts=ts,received_at=ts,index_value=value,
        index_percent_change=change,advances=up,declines=down,no_change=68,
    )


def stock(minute,price,change,code="FPT"):
    ts=f"2026-11-23T{minute}+07:00"
    return dict(symbol=code, observed_date="2026-11-23",
                minute_bucket=ts,received_at=ts,
                close_price=price,ref_price=100000,
                percent_price_change=change,
                total_trading_volume=100000,
                total_trading_value=10_500_000_000,
                foreign_net_value=-200_000_000)


class PDFWebParity(TestCase):
    def setUp(self):
        self.index_rows=[
            index(minute="09:00",change=.1,up=10,down=20),
            index(minute="09:01",change=.2,up=10,down=20),
            index(minute="09:05",change=.49,up=164,down=136),
        ]
        self.stock_rows=[stock("09:00",100000,0),
                         stock("09:05",102000,2.0)]
        self.kwargs={
            "index_code":"VNINDEX","trading_date":"2026-11-23",
            "index_rows":self.index_rows,
            "history_rows":[],
            "stock_rows":[self.stock_rows[-1]],
            "compare_rows":self.index_rows,
            "event_rows":self.index_rows,
            "membership":{"group":"Toàn bộ VNINDEX","expected":400},
        }

    def _report_and_text(self,section,**overrides):
        seen=[]
        original=premium_report._p
        def record(text,style,kind="body"):
            seen.append(str(text))
            return original(text,style,kind)
        with patch.object(premium_report,"_p",side_effect=record):
            blob=build_section_pdf(section=section,**{**self.kwargs,**overrides})
        self.assertTrue(blob.startswith(b"%PDF-"))
        self.assertGreater(len(blob),2000)
        return blob,"\n".join(seen)

    def test_quick_pdf_is_narrative_parity_with_web_analysis(self):
        blob,text=self._report_and_text("brief")
        market=market_story(self.index_rows,"VNINDEX")
        for evidence in ("snapshot","meaning","session","episodes","watch","key_finding"):
            self.assertIn(market[evidence],text)
        self.assertIn("Không tự lấp phút thiếu",text)
        self.assertIn("bản tin NEO đã lưu",text)
        self.assertIn("không phải",text.lower())
        self.assertIn("VN-Breadth",text)

    def test_full_report_prioritizes_same_whole_session_finding_as_site(self):
        _,report=self._report_and_text("full")
        story=market_story(self.index_rows,"VNINDEX")
        self.assertIn(story["key_finding"],report)
        self.assertIn("ĐIỂM ĐÁNG CHÚ Ý TRONG CẢ PHIÊN",report)
        self.assertIn("không nên coi trạng thái cuối",report)
        source=(Path(__file__).resolve().parents[1]
                / "src/reports/premium_report.py").read_text(encoding="utf-8")
        for old in ("EXECUTIVE SUMMARY","INTRADAY EVIDENCE",
                    "STOCK DISTRIBUTION","SIGNAL EVIDENCE",
                    "AUDIT TRAIL & METHODOLOGY"):
            self.assertNotIn(old,source)
        for translated in ("TÓM TẮT PHIÊN","DIỄN BIẾN NỘI PHIÊN",
                           "KIỂM CHỨNG CẢNH BÁO","PHƯƠNG PHÁP & ĐỐI SOÁT"):
            self.assertIn(translated,source)

    def test_foreign_unit_caveat_is_sourced_and_proportionate(self):
        _,report=self._report_and_text("distribution")
        self.assertIn("giá trị ròng",report)
        self.assertIn("giá trị mua trừ giá trị bán",report)
        self.assertIn("chưa ghi riêng đơn vị",report)
        self.assertIn("không phải tiền ròng toàn sàn",report)

    def test_pdf_audit_distinguishes_raw_saved_rows_from_valid_source_minutes(self):
        # Website has two index messages for 09:00 (same source-minute)
        # and one noon repeat; the PDF must report 3 stored, 1 usable.
        first=index(minute="09:00")
        duplicate=dict(first,received_at="2026-11-23T09:00:12+07:00")
        lunch=index(minute="12:10")
        _,txt=self._report_and_text(
            "brief",index_rows=[first,duplicate,lunch],
        )
        self.assertIn("1 phút nguồn hợp lệ từ 3 bản ghi đã lưu",txt)
        # Audit trail compares the same source before/after filtering.
        _,audit=self._report_and_text(
            "quality",index_rows=[first,duplicate,lunch],
        )
        self.assertIn("3 bản ghi chỉ số đã lưu",audit)
        self.assertIn("1 phút nguồn duy nhất",audit)
        self.assertIn("2 bản ghi ngoài khung hoặc trùng phút",audit)

    def test_dashboard_passes_raw_source_rows_to_pdf_before_minute_filter(self):
        source=(Path(__file__).resolve().parents[1]
                / "src/app/ws_dashboard.py").read_text(encoding="utf-8")
        self.assertIn('raw_report_index_rows = df.to_dict("records")',source)
        self.assertIn("raw_index_rows=raw_report_index_rows",source)
        self.assertIn("pdf_index_input = (",source)
        self.assertIn("raw_index_rows if raw_index_rows is not None",source)
        self.assertIn("index_rows=pdf_index_input",source)
        self.assertIn("report_evidence_signature(",source)

    def test_ticker_pdf_uses_exact_web_stock_analysis_and_correct_index(self):
        _,text=self._report_and_text(
            "ticker",selected_symbol="FPT",stock_detail_rows=self.stock_rows,
        )
        stock_context=stock_story("FPT",self.stock_rows,
                                  self.index_rows,"VNINDEX")
        self.assertTrue(stock_context["available"])
        for k in ("snapshot","comparison","liquidity","foreign_text",
                  "evolution","caveat"):
            self.assertIn(stock_context[k],text)
        self.assertIn("không phải",text.lower())
        self.assertNotIn("MA20 Participation",text)

    def test_full_pdf_can_include_optional_single_stock_appendix(self):
        blob,text=self._report_and_text(
            "full",selected_symbol="FPT",stock_detail_rows=self.stock_rows,
        )
        self.assertIn("Một cổ phiếu trong bối cảnh thị trường",text)
        self.assertIn("FPT có mức giá",text)
        self.assertIn("Phương pháp, giới hạn",text)
        self.assertGreater(len(blob),16000)

    def test_ticker_cover_identifies_selected_stock_not_index_as_stock(self):
        captured=[]
        original=premium_report._cover
        def wrap(canvas,doc,metadata):
            captured.append(dict(metadata))
            return original(canvas,doc,metadata)
        with patch.object(premium_report,"_cover",side_effect=wrap):
            pdf=build_section_pdf(
                section="ticker",**self.kwargs,
                selected_symbol="FPT",stock_detail_rows=self.stock_rows,
            )
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertEqual(len(captured),1)
        cover=captured[0]
        self.assertEqual(cover["kind"],"ticker")
        self.assertEqual(cover["code"],"FPT / VNINDEX")
        self.assertEqual(cover["cover_metrics"][0],("MÃ CỔ PHIẾU","FPT"))
        self.assertEqual(cover["cover_metrics"][1],
                         ("GIÁ NEO GẦN NHẤT","102.000"))
        self.assertEqual(cover["cover_metrics"][2],
                         ("% SO THAM CHIẾU","+2,00%"))

    def test_ticker_with_no_source_data_does_not_fabricate_price(self):
        _,text=self._report_and_text(
            "ticker",selected_symbol="FPT",stock_detail_rows=[]
        )
        self.assertIn("Chưa ghi nhận được bản tin hợp lệ",text)
        self.assertNotIn("102.000 đồng/CP",text)
        with self.assertRaises(ValueError):
            self._report_and_text(
                "ticker",selected_symbol="FPT/../SECRET",
                stock_detail_rows=self.stock_rows,
            )

    def test_wrong_date_and_wrong_index_rows_are_excluded(self):
        other=index("VN30","09:06",change=-3,up=3,down=27,value=99999)
        future=index("VNINDEX","09:06",date="2026-11-24",
                     change=-8,up=3,down=27,value=88888)
        _,txt=self._report_and_text(
            "brief",index_rows=[other,*self.index_rows,future]
        )
        # The cover/headline uses the Vietnamese 1.250,50 convention;
        # shared market_story prose uses a space as the thousands separator.
        self.assertIn("1.250,50",txt)
        self.assertIn("1 250,50 điểm",txt)
        self.assertNotIn("99.999,00 điểm",txt)
        self.assertNotIn("88.888,00 điểm",txt)

    def test_stock_heatmap_and_sample_limited_rankings(self):
        _,text=self._report_and_text("distribution")
        self.assertTrue(any("BẢN ĐỒ BIẾN ĐỘNG" in v for v in premium_report._pdf_stock_heatmap.__code__.co_consts if isinstance(v,str)))
        self.assertIn("tập đã lưu",text)
        self.assertIn("lũy kế",text)
        self.assertIn("không phải",text.lower())

    def test_busy_distribution_gets_a_deliberate_liquidity_page(self):
        premium_report._fonts()
        source=[]
        for i in range(28):
            source.append(dict(
                symbol=f"X{i+100}",percent_price_change=float(i-14)/2,
                total_trading_value=(i+1)*1_000_000_000,
                foreign_net_value=(i-14)*50_000_000,
            ))
        parts=[]
        premium_report._distribution(parts,premium_report._styles(),
                                     {"stocks":source})
        breaks=[i for i,x in enumerate(parts) if isinstance(x,PageBreak)]
        self.assertEqual(len(breaks),1)
        later=parts[breaks[0]+1:]
        paragraphs=[str(p.text) for p in later if hasattr(p,"text")]
        self.assertTrue(any("THANH KHOẢN VÀ KHỐI NGOẠI" in p for p in paragraphs))
        self.assertTrue(any("Thanh khoản và giao dịch nước ngoài" in p
                            for p in paragraphs))
        self.assertTrue(any("không đo số tiền mua ròng" in p
                            for p in paragraphs))

    def test_small_stock_sample_does_not_force_extra_page(self):
        premium_report._fonts()
        parts=[]
        premium_report._distribution(parts,premium_report._styles(),{
            "stocks":[dict(symbol="FPT",percent_price_change=2.0,
                           total_trading_value=1_000_000_000,
                           foreign_net_value=0)]
        })
        self.assertFalse(any(isinstance(p,PageBreak) for p in parts))

    def test_published_percentage_strings_use_vietnamese_decimal_marks(self):
        premium_report._fonts()
        source=[dict(
            symbol=f"A{i+10}",
            percent_price_change=-2 if i<5 else 3,
            total_trading_value=20000000*(i+1),
            foreign_net_value=(i-6)*10000000,
        ) for i in range(12)]
        recorded=[]
        original=premium_report._p
        def capture(text,sty,kind="body"):
            recorded.append(str(text))
            return original(text,sty,kind)
        with patch.object(premium_report,"_p",side_effect=capture):
            premium_report._distribution([],premium_report._styles(),
                                         {"stocks":source})
        self.assertTrue(any("41,7%" in line for line in recorded))
        self.assertFalse(any("41.7%" in line for line in recorded))

    def test_all_report_sections_match_current_ui_not_retired_ma(self):
        root=Path(__file__).resolve().parents[1]
        src=(root/"src/app/ws_dashboard.py").read_text(encoding="utf-8")
        self.assertIn('report_section = report_options[report_label]',src)
        self.assertIn('selected_symbol=selected_pdf_symbol',src)
        self.assertIn('stock_detail_rows=detail_stock_rows',src)
        self.assertIn('WHERE observed_date=? AND symbol=?',src)
        self.assertIn('"brief":', (root/"src/reports/premium_report.py").read_text())
        self.assertEqual(set(SECTION_TITLES),set(premium_report.SUBTITLES))
        self.assertNotIn("participation",SECTION_TITLES)

    def test_vietnamese_separators_match_web(self):
        self.assertEqual(premium_report._fmt(12345.678,2),"12.345,68")
        self.assertEqual(premium_report._signed(-2.5,2,"%"),"-2,50%")
        self.assertEqual(premium_report._signed(3.5,1,"%"),"+3,5%")
        self.assertEqual(premium_report._fmt(None),"N/A")
