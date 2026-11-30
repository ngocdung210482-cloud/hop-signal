"""
Xu hướng theo luật sóng T1 của bạn, cho từng khung (Ngày / 4H / 1H):
  • Đáy được xác nhận khi có nến sau ĐÓNG CỬA vượt giá cao nhất của cây nến đáy.
  • Đỉnh được xác nhận khi có nến sau ĐÓNG CỬA dưới giá thấp nhất của cây nến đỉnh.
  • Đỉnh và đáy xen kẽ nhau (sau đáy mới tìm đỉnh, sau đỉnh mới tìm đáy).
  • Đang giảm: chỉ đổi sang TĂNG khi nến đóng vượt đỉnh CAO NHẤT của sóng giảm (đỉnh gốc);
    sóng hồi tạo đáy cao hơn rồi vượt đỉnh nhỏ vẫn chỉ là sóng tăng nhỏ trong sóng giảm.
  • Đang tăng: chỉ đổi sang GIẢM khi nến đóng dưới đáy THẤP NHẤT của sóng tăng (đáy gốc).
Trả về "tăng" / "giảm" / "chưa rõ".
"""


def xu_huong(bars, chi_tiet=False):
    if len(bars) < 10:
        return ("chưa rõ", f"chỉ {len(bars)} nến") if chi_tiet else "chưa rõ"
    dinh, day = [], []                 # đỉnh/đáy đã xác nhận (giá)
    tim = None                         # "day" hoặc "dinh": đang tìm loại nào tiếp theo
    i_lo = i_hi = 0                    # nến ứng viên đáy/đỉnh
    xh, moc = None, None               # xu hướng và mốc gốc để đổi xu hướng
    dau_tien = None                    # loại mốc xác nhận đầu tiên ("dinh"/"day")
    for j in range(1, len(bars)):
        b = bars[j]
        # cập nhật ứng viên
        if tim in (None, "day") and b["l"] <= bars[i_lo]["l"]:
            i_lo = j
        if tim in (None, "dinh") and b["h"] >= bars[i_hi]["h"]:
            i_hi = j
        # xác nhận đáy
        if tim in (None, "day") and j > i_lo and b["c"] > bars[i_lo]["h"]:
            day.append(bars[i_lo]["l"])
            tim, i_hi = "dinh", j
            dau_tien = dau_tien or "day"
        # xác nhận đỉnh
        elif tim in (None, "dinh") and j > i_hi and b["c"] < bars[i_hi]["l"]:
            dinh.append(bars[i_hi]["h"])
            tim, i_lo = "day", j
            dau_tien = dau_tien or "dinh"
        # xu hướng
        if xh is None:
            if dinh and b["c"] > dinh[-1]:
                xh = "tăng"
                moc = min(day) if day else b["l"]
            elif day and b["c"] < day[-1]:
                xh = "giảm"
                moc = max(dinh) if dinh else b["h"]
            elif dinh and day:
                # chưa phá mốc nào: lấy hướng của sóng đầu tiên (đỉnh trước rồi tới đáy = sóng giảm)
                xh = "giảm" if dau_tien == "dinh" else "tăng"
                moc = max(dinh) if xh == "giảm" else min(day)
        elif xh == "giảm":
            if dinh:
                moc = max(moc, dinh[-1]) if moc is not None else dinh[-1]
            if moc is not None and b["c"] > moc:
                xh = "tăng"
                moc = min(day[-3:]) if day else b["l"]
        else:  # tăng
            if day:
                moc = min(moc, day[-1]) if moc is not None else day[-1]
            if moc is not None and b["c"] < moc:
                xh = "giảm"
                moc = max(dinh[-3:]) if dinh else b["h"]
    if chi_tiet:
        return xh or "chưa rõ", f"{len(bars)} nến, đỉnh {[round(x) for x in dinh[-3:]]}, đáy {[round(x) for x in day[-3:]]}, mốc {round(moc) if moc else None}"
    return xh or "chưa rõ"
