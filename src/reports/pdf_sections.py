"""Public VN-Breadth PDF export router.

The browser's Full / Overview / Indicators / History / Stocks choices now
share one coherent branded report engine. Only previously persisted rows are
passed through; the report generator performs no network/database writes.
"""
from __future__ import annotations

from src.reports.premium_report import build_premium_pdf_report

SECTION_TITLES = {
    "full": "Báo cáo chuyên sâu (toàn bộ)",
    "brief": "Báo cáo nhanh theo phiên",
    "ticker": "Phân tích một mã cổ phiếu",
    "overview": "Tổng quan thị trường và cảnh báo",
    "indicators": "Chỉ báo tài chính và độ rộng",
    "history": "Phân tích nhiều phiên (tối đa 10)",
    "stocks": "Cổ phiếu, độ phủ và xếp hạng",
    "timeline": "Timeline cảnh báo lệch pha",
    "distribution": "Bản đồ biến động, thanh khoản và khối ngoại",
    "comparison": "So sánh VNINDEX và VN30",
    "events": "Nhật ký và hậu kiểm tín hiệu",
    "quality": "Chất lượng dữ liệu chuyên sâu",
}


def build_section_pdf(*, section: str, index_code: str, trading_date: str,
                      index_rows: list[dict], history_rows: list[dict],
                      stock_rows: list[dict], membership: dict | None = None,
                      compare_rows: list[dict] | None = None,
                      event_rows: list[dict] | None = None,
                      selected_symbol: str | None = None,
                      stock_detail_rows: list[dict] | None = None) -> bytes:
    """Build an evidence-qualified branded PDF, consistent across all options."""
    if section not in SECTION_TITLES:
        raise ValueError("Unknown report section")
    if index_code not in ("VNINDEX", "VN30"):
        raise ValueError("Unsupported index")
    if not index_rows:
        raise ValueError("Chưa có quan sát chỉ số để lập báo cáo")
    return build_premium_pdf_report(
        section=section, index_code=index_code, trading_date=trading_date,
        index_rows=index_rows, history_rows=history_rows,
        stock_rows=stock_rows, membership=membership,
        compare_rows=compare_rows, event_rows=event_rows,
        selected_symbol=selected_symbol, stock_detail_rows=stock_detail_rows,
    )
