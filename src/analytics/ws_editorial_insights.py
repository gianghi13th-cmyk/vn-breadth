"""Dễ đọc, kiểm chứng được: bình luận độ rộng từ mốc nguồn đã lưu.

Shared by Streamlit and Telegram. No invented recommendations, causality,
weight/capital-flow attribution or time-series interpolation.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime

from src.analytics.ws_breadth_analysis import breadth_ratio, finite
from src.analytics.ws_deep_analysis import (
    DIVERGENT, STATE_NAMES, _session, market_state, timeline_segments,
)
from src.analytics.ws_product_features import market_minutes


def _count(value):
    number = finite(value)
    return int(number) if number is not None and number >= 0 and number.is_integer() else None


def _fmt(value, digits=1):
    v = finite(value)
    return f"{v:,.{digits}f}".replace(",", " ").replace(".", ",") if v is not None else "không có dữ liệu"


def _source_time(row):
    try:
        return datetime.fromisoformat(str(row["minute_bucket"]))
    except (KeyError, TypeError, ValueError):
        return None


def market_story(rows, index_code):
    """Return plain Vietnamese evidence narratives, with reliable unknown cases."""
    # A shared timestamp can exist for VNINDEX and VN30; filter first.
    points = market_minutes(
        row for row in rows if row.get("index_code", index_code) == index_code
    )
    if not points:
        return {
            "label": "Chưa đủ dữ liệu",
            "snapshot": "Chưa có bản tin hợp lệ để đánh giá độ rộng thị trường.",
            "meaning": "Không thể đưa ra nhận xét về thị trường khi thiếu dữ liệu.",
            "session": "Chưa có dữ liệu trong phiên.",
            "episodes": "Chưa có dữ liệu để kiểm tra lệch pha.",
            "watch": "Cần thu thập bản tin từ nguồn trước khi phân tích.",
            "key_finding": "Chưa có dữ liệu để so sánh trạng thái cuối mẫu với các mốc trước đó.",
            "breadth_valid_count": 0, "breadth_above_half": 0,
            "classified_count": 0, "unknown_count": 0,
            "breadth_missing_count": 0,
            "coverage_note": "Chưa có phút nguồn hợp lệ để kiểm chứng.",
            "caveat": "Không sử dụng dữ liệu giả hoặc tự lấp các phút bị thiếu.",
            "state_counts": {},
            "total": 0,
            "divergent_count": 0,
            "episode_count": 0,
            "gap_count": 0,
        }
    last, first = points[-1], points[0]
    at, beginning = _source_time(last), _source_time(first)
    state = market_state(last)
    change = finite(last.get("index_percent_change"))
    value = finite(last.get("index_value"))
    a, d, flat = (_count(last.get(k)) for k in ("advances", "declines", "no_change"))
    ratio = breadth_ratio(a,d) if a is not None and d is not None else None
    spread = a-d if a is not None and d is not None else None
    stamp = at.strftime("%H:%M") if at else "không rõ giờ"
    value_text = f"{_fmt(value,2)} điểm" if value is not None else "chưa có điểm chỉ số"
    change_text = (
        f"{'tăng' if change > 0 else 'giảm' if change < 0 else 'đứng giá'} "
        f"{_fmt(abs(change),2)}% so với tham chiếu"
        if change is not None else "chưa có mức thay đổi so tham chiếu"
    )
    if a is None or d is None:
        counts = "Chưa có đủ số liệu mã tăng và mã giảm để đánh giá mức lan tỏa."
    else:
        counts = f"Có {a} mã tăng, {d} mã giảm"
        if flat is not None:
            counts += f", {flat} mã đứng giá"
        counts += "."
        counts += f" Chênh lệch tăng trừ giảm (A−D) là {spread:+d} mã."
        if ratio is None:
            counts += (" Chưa tính được Breadth Ratio vì tổng số mã tăng "
                       "và mã giảm bằng 0.")
        else:
            counts += (f" Tỷ lệ mã tăng trong nhóm có biến động là "
                       f"{_fmt(ratio,1)}%. Tỷ lệ này không tính mã đứng giá.")
    snapshot = (f"Tại bản tin {stamp}, {index_code} ở mức {value_text}, "
                f"{change_text}. {counts}")

    meanings = {
        "up_confirmed": (
            "Tại mốc nguồn cuối, chỉ số tăng so với tham chiếu và số mã tăng nhiều hơn số mã giảm. "
            "Đây là trạng thái tăng đồng thuận về số lượng cổ phiếu: "
            "đà tăng không chỉ xuất hiện trên điểm số của chỉ số. "
            "Tuy nhiên, số mã tăng nhiều chưa đủ kết luận dòng tiền vào mạnh "
            "hay xu hướng tăng sẽ tiếp tục."
        ),
        "down_confirmed": (
            "Tại mốc nguồn cuối, chỉ số giảm so với tham chiếu và số mã giảm chiếm ưu thế. "
            "Áp lực giảm xuất hiện ở nhiều mã trong phạm vi số liệu được ghi nhận. "
            "Chưa thể suy ra mức bán ròng hoặc lực bán mạnh nếu không đối chiếu thanh khoản."
        ),
        "up_divergent": (
            "Tại mốc nguồn cuối, chỉ số tăng nhưng số mã giảm nhiều hơn số mã tăng. "
            "Nhà đầu tư thường gọi đây là hiện tượng chỉ số xanh nhưng độ rộng yếu: "
            "đà tăng chưa lan tỏa tới đa số mã. Có thể có khác biệt về đóng góp "
            "của các cổ phiếu, nhưng dữ liệu hiện có KHÔNG cho biết mã nào kéo chỉ số. "
            "Lệch pha không đồng nghĩa thị trường sắp đảo chiều."
        ),
        "down_divergent": (
            "Tại mốc nguồn cuối, chỉ số giảm nhưng số mã tăng nhiều hơn số mã giảm. "
            "Diễn biến của chỉ số chưa phản ánh cùng chiều với phần lớn mã tại mốc này. "
            "Chưa thể xác định cổ phiếu nào kéo chỉ số xuống khi thiếu dữ liệu trọng số; "
            "lệch pha cũng không phải tín hiệu mua vào."
        ),
        "neutral": (
            "Tại mốc nguồn cuối, chỉ số ở tham chiếu hoặc số mã tăng và giảm cân bằng. "
            "Thị trường chưa có sự đồng thuận rõ ràng xét theo dấu tăng/giảm. "
            "Điểm chỉ số vẫn có thể thay đổi dù số lượng mã tăng và giảm bằng nhau."
        ),
        "unknown": (
            "Một số trường dữ liệu thiết yếu đang thiếu hoặc không hợp lệ. "
            "Hệ thống chưa thể phân loại đồng thuận hay lệch pha; "
            "không tự suy diễn phần số liệu còn thiếu."
        ),
    }
    # Do not mistake the final source observation for an assessment of
    # the whole session. Count ACTUAL eligible source minutes, not elapsed
    # wall-clock minutes or price-weighted contribution.
    ratios = [
        breadth_ratio(_count(row.get("advances")),
                      _count(row.get("declines")))
        for row in points
    ]
    ratios = [r for r in ratios if r is not None]
    above_half = sum(r > 50 for r in ratios)
    below_half = sum(r < 50 for r in ratios)
    if not ratios:
        key_finding = (
            "Chưa đủ các cặp mã tăng/giảm hợp lệ để nhận xét độ rộng "
            "qua những bản tin đã ghi nhận."
        )
    elif len(ratios) == 1:
        key_finding = (
            f"Mới có 1 mốc độ rộng hợp lệ ({_fmt(ratios[0],1)}%). "
            "Không thể xem mốc này là diễn biến của cả phiên."
        )
    else:
        key_finding = (
            f"Trong {len(ratios)} mốc có tỷ lệ tăng/giảm hợp lệ, "
            f"{above_half} mốc có tỷ lệ mã tăng trên 50%, "
            f"{below_half} mốc dưới 50%; "
            f"{len(ratios)-above_half-below_half} mốc bằng 50%. "
        )
        if ratio is not None and ratio > 50 and above_half * 2 < len(ratios):
            key_finding += (
                "Độ rộng tại mốc cuối nghiêng về phía tăng, nhưng "
                "đa số mốc đã quan sát trước đó không có số mã tăng "
                "chiếm ưu thế. Vì vậy không nên coi trạng thái cuối "
                "là đại diện cho toàn phiên."
            )
        elif ratio is not None and ratio < 50 and below_half * 2 < len(ratios):
            key_finding += (
                "Độ rộng tại mốc cuối nghiêng về phía giảm, "
                "nhưng phần lớn mốc đã quan sát không thuộc nhóm "
                "mã giảm chiếm ưu thế. Cần xem diễn biến cả phiên."
            )
        else:
            key_finding += (
                "Đây là tỷ lệ số BẢN TIN có dữ liệu, không phải "
                "tỷ lệ thời gian thị trường hay xác suất tăng/giảm tiếp."
            )
    counts_by_state = Counter(market_state(row) for row in points)
    classified = len(points)-counts_by_state["unknown"]
    unknown = counts_by_state["unknown"]
    breadth_missing = len(points)-len(ratios)
    coverage_note = (
        f"Trong {len(points)} mốc nguồn đã lưu, {classified} mốc đủ "
        f"điều kiện phân loại chiều chỉ số so với A−D, "
        f"{unknown} mốc chưa phân loại được. "
        f"Có {len(ratios)} mốc tính được Breadth Ratio và "
        f"{breadth_missing} mốc không tính được tỷ lệ này. "
        "Mốc chưa phân loại không được tính là không có lệch pha."
    )
    divergent = sum(counts_by_state[s] for s in DIVERGENT)
    confirmed = counts_by_state["up_confirmed"] + counts_by_state["down_confirmed"]
    segments = [seg for seg in timeline_segments(points)
                if seg["state"] in DIVERGENT and seg["points"]>=2]

    trend = ""
    if len(points)>1 and beginning and at:
        first_value = finite(first.get("index_value"))
        first_ratio = breadth_ratio(_count(first.get("advances")),
                                    _count(first.get("declines")))
        if first_value is not None and value is not None:
            delta = value-first_value
            delta_text = ("+" if delta > 0 else "") + _fmt(delta,2)
            trend = (f"Giữa hai bản tin {beginning:%H:%M} và {at:%H:%M}, "
                     f"điểm {index_code} thay đổi {delta_text} điểm "
                     "(so mốc đầu và cuối của mẫu; không phải phần trăm so tham chiếu). ")
        if first_ratio is not None and ratio is not None:
            difference = ratio - first_ratio
            diff_text = ("+" if difference > 0 else "") + _fmt(difference,1)
            # The same sentence is reused by web, Telegram and PDF. Never say
            # "lên" when the observed breadth has actually fallen.
            if difference > 0:
                transition = (f"tăng từ {_fmt(first_ratio,1)}% "
                              f"lên {_fmt(ratio,1)}%")
            elif difference < 0:
                transition = (f"giảm từ {_fmt(first_ratio,1)}% "
                              f"xuống {_fmt(ratio,1)}%")
            else:
                transition = f"giữ nguyên ở mức {_fmt(ratio,1)}%"
            trend += (f"Tỷ lệ mã tăng {transition}, "
                      f"thay đổi {diff_text} điểm phần trăm. ")
    session = (
        f"Trong {len(points)} phút có bản tin nguồn hợp lệ, "
        f"{classified} mốc đủ điều kiện phân loại: {confirmed} mốc tăng/giảm đồng thuận, "
        f"{divergent} mốc lệch pha và {counts_by_state['neutral']} mốc trung tính. "
        +trend
    )
    if segments:
        largest = max(segments,key=lambda seg:(seg["points"],seg["span_minutes"]))
        e_text = (
            f"Có {len(segments)} đợt lệch pha gồm ít nhất 2 mốc nguồn liền nhau "
            "(cùng trạng thái, cùng buổi, cách nhau tối đa 5 phút). "
            f"Đợt có nhiều bản tin nhất từ {largest['start_dt']:%H:%M} đến "
            f"{largest['end_dt']:%H:%M}: {largest['points']} mốc, "
            f"khoảng cách giữa mốc đầu và cuối là {largest['span_minutes']:g} phút. "
            "Khoảng cách này không chứng minh tín hiệu duy trì liên tục từng giây."
        )
    else:
        e_text = (
            "Chưa thấy đợt lệch pha có ít nhất 2 bản tin liên tiếp trong mẫu. "
            "Điều này không có nghĩa toàn phiên chắc chắn không có lệch pha."
        )
    if divergent:
        e_text += (
            f" Tổng cộng {divergent}/{classified if classified else len(points)} "
            "mốc phân loại được ghi nhận lệch pha; đây là TỶ LỆ BẢN TIN, "
            "không phải tỷ lệ thời gian giao dịch."
        )
    gaps = 0
    for prev,nxt in zip(points,points[1:]):
        p,q = _source_time(prev),_source_time(nxt)
        if p and q and _session(p)==_session(q) and (q-p).total_seconds()>300:
            gaps += 1
    watch = (
        "Khi đối chiếu các mốc nguồn đã lưu hoặc mốc mới tiếp theo (nếu có), "
        "nên kiểm tra đồng thời: "
        "(1) chỉ số còn tăng/giảm so với tham chiếu không; "
        "(2) số mã tăng có nhiều hơn số mã giảm không; "
        "(3) tỷ lệ mã tăng và thanh khoản có cải thiện không. "
        "Không dùng một dấu hiệu riêng lẻ để quyết định mua hoặc bán."
    )
    caveat = (
        "Nhận xét chỉ dựa trên VN-Breadth/giá trị đã lưu từ nguồn NEO, không phải "
        "báo giá trực tiếp hoặc nhận định của công ty chứng khoán. "
        f"Mẫu có {len(points)} phút nguồn; "
        f"{gaps} khoảng cách trên 5 phút trong cùng buổi giao dịch. "
        "Không nội suy phút thiếu, không khẳng định giá đóng cửa chính thức, "
        "không có trọng số từng mã để quy nguyên nhân biến động chỉ số."
    )
    return {
        "label": STATE_NAMES[state], "state": state, "snapshot": snapshot,
        "meaning": meanings[state], "session": session, "episodes": e_text,
        "watch": watch, "caveat": caveat,
        "key_finding": key_finding,
        "breadth_valid_count": len(ratios), "breadth_above_half": above_half,
        "classified_count": classified, "unknown_count": unknown,
        "breadth_missing_count": breadth_missing,
        "coverage_note": coverage_note,
        "state_counts": dict(counts_by_state), "total": len(points),
        "divergent_count": divergent, "episode_count": len(segments),
        "gap_count": gaps,
    }
