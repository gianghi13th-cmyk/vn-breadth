"""Website → Telegram Companion: consent-based follow-up, not a second dashboard.

Only the public bot username is read; never expose token, private Telegram
chat ID, authentication information or subscribe from a website server.
"""
from __future__ import annotations

import os
import streamlit as st
from src.app.purple_theme import normalise_theme
from src.alerts.telegram_web_bridge import bot_deep_link, read_public_identity


def _identity():
    return read_public_identity(env=os.environ)


def render_telegram_teaser(mode="light"):
    username,_=_identity()
    with st.container(border=True):
        left,right=st.columns([3,1],gap="medium")
        with left:
            st.markdown("#### 🔔 Để Telegram canh thị trường giúp bạn")
            st.write(
                "Xem biểu đồ và nghiên cứu sâu tại VN-Breadth Website. "
                "Nếu muốn không bỏ lỡ những đợt lệch pha, hãy chủ động bật "
                "cảnh báo qua Telegram. Bot sẽ nhắc khi có tín hiệu đủ điều kiện, "
                "giải thích bằng số liệu và dẫn về đúng trang phân tích."
            )
            st.caption(
                "Chỉ gửi tin cho người đã tự đăng ký. "
                "Không có dữ liệu hoặc tín hiệu đủ điều kiện thì không gửi cảnh báo."
            )
        with right:
            if username:
                st.link_button(
                    "Bắt đầu với Telegram",bot_deep_link(username,"start"),
                    use_container_width=True,
                )
            else:
                st.info("Chưa xác minh được tên bot công khai.")
        st.markdown(
            f"[**Xem cách sử dụng trợ lý theo dõi**]"
            f"(?page=telegram&theme={normalise_theme(mode)})"
        )


def _action(username,title,description,target,label="Mở trong Telegram"):
    with st.container(border=True):
        st.markdown("**"+title+"**")
        st.write(description)
        if username:
            st.link_button(label,bot_deep_link(username,target),
                           use_container_width=True)
        else:
            st.caption("Liên kết sẽ hoạt động khi bot xác minh được tên Telegram.")


def render_telegram_page():
    username,verified_at=_identity()
    st.markdown("### 🔔 VN-Breadth Market Companion")
    st.write(
        "Trang web là nơi xem dữ liệu, biểu đồ, tìm mã cổ phiếu và kiểm chứng "
        "từng phép tính. **Telegram không thay thế các chức năng ấy**: "
        "bot chỉ theo dõi giúp bạn, chọn lọc việc đáng chú ý và giải thích "
        "vì sao có cảnh báo. Khi cần xem kỹ, bot dẫn bạn về website."
    )

    if username:
        st.success(f"Đã tìm thấy Telegram bot: @{username}")
        st.link_button("💬 Mở trợ lý VN-Breadth",
                       bot_deep_link(username,"start"),
                       use_container_width=True)
        st.caption(
            "Tên bot là thông tin công khai được xác minh khi assistant khởi động, "
            "không chứng minh bot còn online hay WebSocket đang nhận dữ liệu."
        )
    else:
        st.warning(
            "Website chưa đọc được tên bot công khai. Trên VPS hãy kiểm tra "
            "trợ lý đang chạy và khởi động lại service nếu cần; tuyệt đối "
            "không điền Bot Token vào trang web."
        )

    st.markdown("#### 1. Để bot chủ động theo dõi")
    a,b=st.columns(2)
    with a:
        _action(username,"🔔 Canh VNINDEX",
                "Đăng ký nhận cảnh báo khi chỉ số và số lượng cổ phiếu "
                "tăng/giảm diễn biến trái chiều đủ điều kiện; kèm bản tin sau phiên. "
                "Không gửi giá liên tục từng phút.",
                "watch_vnindex","Bật theo dõi VNINDEX")
    with b:
        _action(username,"🔔 Canh VN30",
                "Theo dõi độ rộng nhóm 30 cổ phiếu. VN30 và VNINDEX được "
                "đánh giá riêng, không tự lấy dữ liệu của chỉ số này thay cho chỉ số kia.",
                "watch_vn30","Bật theo dõi VN30")
    st.caption(
        "Khi mở liên kết đăng ký, Telegram có thể yêu cầu bạn bấm Start. "
        "Bạn chỉ được đăng ký thông báo sau hành động đó. "
        "Tắt bằng /mute VNINDEX, /mute VN30 hoặc /mute ALL."
    )

    st.markdown("#### 2. Khi thấy tín hiệu, hiểu nó có ý nghĩa gì")
    a,b=st.columns(2)
    with a:
        _action(username,"❓ Vì sao VNINDEX lệch pha?",
                "Đọc lời giải thích đợt gần nhất, số mã tăng–giảm, thời điểm "
                "và lý do không thể coi tín hiệu là dự báo.",
                "why_vnindex","Giải thích VNINDEX")
    with b:
        _action(username,"❓ Vì sao VN30 lệch pha?",
                "Xem chứng cứ của tín hiệu VN30; nếu chưa có dữ liệu "
                "đủ điều kiện, bot nói rõ thay vì suy đoán.",
                "why_vn30","Giải thích VN30")

    st.markdown("#### 3. Chỉ cần một bản tin ngắn")
    a,b=st.columns(2)
    with a:
        _action(username,"📝 Tóm tắt VNINDEX",
                "Bản tin dễ đọc về chỉ số, mức lan tỏa và các đợt lệch pha "
                "đã ghi nhận; không thay thế báo cáo web.",
                "brief_vnindex","Đọc bản tin VNINDEX")
    with b:
        _action(username,"📝 Tóm tắt VN30",
                "Tóm tắt cùng phương pháp cho VN30, không gộp hai nhóm mã "
                "thành một nhận định thiếu căn cứ.",
                "brief_vn30","Đọc bản tin VN30")

    st.markdown("#### Cách liên kết hai sản phẩm")
    st.write(
        "Khi có cảnh báo, bot hướng dẫn dùng **/why VNINDEX** hoặc "
        "**/why VN30** để hiểu nhanh. Từ đó dùng **/open VNINDEX** "
        "hay **/open VN30** để đến trang kiểm chứng trên website. "
        "Muốn tìm một mã cổ phiếu như FPT, gõ **/stock FPT**: "
        "bot dẫn đến khu tra cứu của website, chứ không nhồi cả biểu đồ vào chat."
    )
    with st.expander("Các lệnh kỹ thuật và cách hủy đăng ký"):
        st.write(
            "Gõ /watchlist để xem chỉ số đã đăng ký; /mute ALL để hủy hết. "
            "Người muốn đối chiếu số liệu có thể dùng lệnh cũ /market, "
            "/breadth VNINDEX, /alerts VN30, /chart VN30, /news, "
            "/quality hoặc /status. Biểu đồ Telegram được gửi khi "
            "bạn chủ động gọi /chart; tra cứu toàn diện thuộc về website."
        )

    st.info(
        "🔒 Mỗi tài khoản phải tự bấm đăng ký trong chat riêng. "
        "Dịch vụ thử nghiệm giới hạn tối đa 20 người đăng ký cảnh báo để "
        "không quá tải VPS; những tài khoản khác vẫn tra cứu chủ động được. "
        "Bot không phục vụ chat nhóm. Cảnh báo chỉ phát nếu timer thông báo "
        "đang hoạt động, có dữ liệu hợp lệ và tín hiệu đủ điều kiện."
    )
    st.caption(
        "Đường dẫn từ bot về website chỉ hoạt động công khai nếu quản trị viên "
        "cấu hình tên miền HTTPS hợp lệ. Khi web chỉ mở qua VS Code Port Forward, "
        "bot giải thích cách mở riêng thay vì gửi localhost như liên kết công khai. "
        "Chỉ dùng dữ liệu NEO đã lưu và tin tức dẫn nguồn; không phải "
        "báo giá trực tiếp hoặc khuyến nghị giao dịch."
    )
