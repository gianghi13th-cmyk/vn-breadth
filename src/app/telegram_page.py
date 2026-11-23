"""VN-Breadth ↔ Telegram: website landing and deep-link entry points.

Only public bot username is ever read. No environment secret, local private
chat IDs, Telegram auth tokens, or Bot API calls are exposed to Streamlit.
"""
from __future__ import annotations

import os

import streamlit as st

from src.app.purple_theme import normalise_theme
from src.alerts.telegram_web_bridge import (
    bot_deep_link, read_public_identity,
)


def _identity():
    return read_public_identity(env=os.environ)


def render_telegram_teaser(mode="light"):
    """Small homepage bridge; remains informative without bot registration."""
    username, _ = _identity()
    with st.container(border=True):
        left, right = st.columns([3, 1], gap="medium")
        with left:
            st.markdown("#### 💬 VN-Breadth trên Telegram")
            st.write(
                "Mở trợ lý để tra cứu VNINDEX/VN30, độ rộng, nhật ký lệch pha, "
                "tin RSS và thời điểm bản tin gần nhất — cùng nguồn dữ liệu đã lưu "
                "với website."
            )
            st.caption(
                "Bot trả lời trong chat riêng của từng người. "
                "Mọi người có thể nhấn Start để sử dụng; "
                "mỗi tài khoản có giới hạn số lệnh để tránh quá tải."
            )
        with right:
            if username:
                st.link_button("Mở trợ lý Telegram", bot_deep_link(username, "start"),
                               use_container_width=True)
            else:
                st.info("Chưa đăng ký liên kết bot trên web.")
        st.markdown(
            f"[**Xem cách dùng và toàn bộ lệnh Telegram**]"
            f"(?page=telegram&theme={normalise_theme(mode)})"
        )


def render_telegram_page():
    """Public website's interactive bridge to the existing private Telegram bot."""
    username, verified_at = _identity()
    st.markdown("### 💬 VN-Breadth Telegram Assistant")
    st.write(
        "Một cách khác để tra cứu những gì VN-Breadth đã thu thập: "
        "website dành cho biểu đồ, bộ lọc, kiểm chứng và PDF; "
        "Telegram dành cho tóm tắt nhanh, giải thích số liệu và cảnh báo."
    )
    if username:
        st.success(f"Đã tìm thấy liên kết Telegram: @{username}")
        st.caption(
            "Thông tin tên bot được ghi lại khi Telegram Assistant xác minh "
            "hồ sơ bot. Không đồng nghĩa service đang trực tuyến hoặc dữ liệu đang realtime."
        )
        st.link_button("🚀 Mở VN-Breadth Assistant trên Telegram",
                       bot_deep_link(username, "start"),
                       use_container_width=True)
    else:
        st.warning(
            "Website chưa tìm thấy tên bot công khai. "
            "Cập nhật code và khởi động lại Telegram Assistant trên VPS "
            "để bot xác minh username với Telegram, rồi tải lại trang này. "
            "Không nhập Bot Token vào website."
        )
        st.code(
            "sudo systemctl restart vn-breadth-telegram-assistant.service",
            language="bash",
        )

    st.markdown("#### Mở Telegram đúng nội dung bạn quan tâm")
    items = [
        ("📈 Tổng quan thị trường", "market",
         "Điểm VNINDEX/VN30, % thay đổi, A−D, Breadth, thời gian nguồn."),
        ("📊 Độ rộng VNINDEX", "breadth",
         "Tỷ lệ tăng/giảm, trạng thái đồng thuận/lệch pha, số mốc."),
        ("📊 Độ rộng VN30", "breadth_vn30",
         "Đánh giá độ rộng VN30 độc lập, không lấy số liệu thay thế."),
        ("📉 Biểu đồ VNINDEX", "chart",
         "Hình chỉ số so tham chiếu và tỷ lệ mã tăng theo thời gian."),
        ("📉 Biểu đồ VN30", "chart_vn30",
         "Hai đường diễn biến VN30; ngắt nét khi thiếu phút dữ liệu."),
        ("🔎 So sánh VNINDEX × VN30", "compare",
         "Chỉ đối chiếu ở các phút nguồn hai rổ cùng được quan sát."),
        ("🚨 Nhật ký lệch pha", "alerts",
         "Các đợt lệch pha có từ hai phút nguồn liên tiếp trong mẫu."),
        ("📰 Tin tức thị trường", "news",
         "Các tiêu đề RSS công khai, có thời điểm và nguồn bài gốc."),
        ("🧪 Chất lượng dữ liệu", "quality",
         "Số phút hợp lệ, bản ghi loại trùng/ngoài khung và khoảng cách nguồn."),
        ("🕒 Mốc quan sát gần nhất", "status",
         "Kiểm tra phiên và giờ bản tin, không suy đoán kết nối realtime."),
    ]
    for first, second in zip(items[::2], items[1::2]):
        left, right = st.columns(2, gap="medium")
        for col, (label, target, description) in zip((left, right), (first, second)):
            with col:
                with st.container(border=True):
                    st.markdown(f"**{label}**")
                    st.caption(description)
                    if username:
                        st.link_button(
                            "Mở trong Telegram", bot_deep_link(username, target),
                            use_container_width=True,
                        )
                    else:
                        st.caption("Có thể dùng khi liên kết bot được cấu hình.")

    st.markdown("#### Bot có thể làm gì?")
    a, b = st.columns(2)
    with a:
        st.markdown("**Tra cứu chủ động**")
        st.write(
            "Các lệnh /market, /breadth, /compare, /alerts, /quality, "
            "/chart, /status và /news đọc dữ liệu lưu trữ/RSS khi bạn yêu cầu. "
            "Lệnh /breadth và /alerts gửi thêm ảnh biểu đồ khi hệ thống vẽ được. "
            "Để xem trợ giúp trên Telegram, gửi /start hoặc /help."
        )
    with b:
        st.markdown("**Thông báo tự động**")
        st.write(
            "Một timer riêng kiểm tra lệch pha đủ điều kiện theo lịch và "
            "gửi tổng kết nếu có dữ liệu trong khung giờ đã cấu hình. "
            "Hiện thông báo tự động chỉ gửi cho tài khoản quản trị; "
            "khách truy cập khác tự tra cứu bằng lệnh /alerts."
        )

    st.info(
        "🔒 **Quyền truy cập:** Bot cho phép mọi người tra cứu chủ động qua "
        "chat Telegram riêng, không xử lý chat nhóm và có giới hạn tần suất. "
        "Cảnh báo định kỳ vẫn chỉ gửi cho tài khoản quản trị. "
        "Website không lưu hoặc công khai Bot Token hay Chat ID."
    )
    st.caption(
        "Dữ liệu dựa trên phút thực tế đã lưu trong SQLite; không nội suy thời gian "
        "thiếu, không xác nhận giá đóng cửa chính thức và không khuyến nghị giao dịch. "
        "Liên kết Telegram sử dụng tính năng Start Parameter chính thức; "
        "bạn cần nhấn Start trong Telegram khi được yêu cầu."
    )
