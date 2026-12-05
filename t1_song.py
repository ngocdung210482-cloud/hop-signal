"""
Sóng T1 — chép NGUYÊN VĂN từ engine.js của repo song-signal (swingsBB, structOf),
để khớp đúng indicator "Sóng T1 (Ngày/4H/1H)" trên TradingView.

  • swings: đáy xác nhận khi có nến đóng > giá cao của nến đáy; đỉnh xác nhận khi nến đóng < giá thấp
    của nến đỉnh; đỉnh/đáy xen kẽ.
  • sóng nhỏ (sd): đổi lên khi đóng vượt đỉnh gần nhất và đáy sau đỉnh đó cao hơn đáy trước;
    đổi xuống ngược lại.
  • sóng lớn (bd): mốc "strong" (đỉnh/đáy gốc); đổi chiều khi đóng vượt mốc này.
Bảng T1 "tìm lệnh" = sóng nhỏ Ngày, 4H, 1H cùng hướng.
"""


def swings(B):
    n, out = len(B), []
    if n < 2:
        return out
    d, cH, cL = 0, 0, 0

    def push(typ, j, i):
        out.append({"type": typ, "p": B[j]["h"] if typ == 1 else B[j]["l"], "j": j, "c": i})

    def tim_cao(a, i):
        k = a
        for x in range(a, i + 1):
            if B[x]["h"] > B[k]["h"]:
                k = x
        return k

    def tim_thap(a, i):
        k = a
        for x in range(a, i + 1):
            if B[x]["l"] < B[k]["l"]:
                k = x
        return k

    for i in range(1, n):
        b = B[i]
        if d >= 0 and b["h"] > B[cH]["h"]:
            cH = i
        if d <= 0 and b["l"] < B[cL]["l"]:
            cL = i
        if d == 0:
            if cL < i and b["c"] > B[cL]["h"]:
                push(-1, cL, i); d = 1; cH = tim_cao(cL + 1, i)
            elif cH < i and b["c"] < B[cH]["l"]:
                push(1, cH, i); d = -1; cL = tim_thap(cH + 1, i)
        elif d == 1:
            if cH < i and b["c"] < B[cH]["l"]:
                push(1, cH, i); d = -1; cL = tim_thap(cH + 1, i)
        else:
            if cL < i and b["c"] > B[cL]["h"]:
                push(-1, cL, i); d = 1; cH = tim_cao(cL + 1, i)
    return out


def cau_truc(B, ghi=None):
    """ghi: nếu là list → ghi (sóng nhỏ, sóng lớn, đáy gần, đỉnh gần) tại mỗi nến (dùng cho phân tích)."""
    sw, n = swings(B), len(B)

    def minL(a, b):
        p, j = float("inf"), a
        for x in range(max(0, a), b + 1):
            if B[x]["l"] < p:
                p, j = B[x]["l"], x
        return {"p": p, "j": j}

    def maxH(a, b):
        p, j = float("-inf"), a
        for x in range(max(0, a), b + 1):
            if B[x]["h"] > p:
                p, j = B[x]["h"], x
        return {"p": p, "j": j}

    sd = bd = 0
    sh = sl = strong = usedH = usedL = None
    shK = slK = -1
    si = 0
    for i in range(n):
        while si < len(sw) and sw[si]["c"] <= i:
            w = sw[si]
            if w["type"] == 1:
                sh, shK = w, si
            else:
                sl, slK = w, si
            si += 1
        c = B[i]["c"]
        # sóng nhỏ
        if sd != 1 and sh and c > sh["p"]:
            lo = minL(sh["j"] + 1, i)["p"]
            pl = sw[shK - 1] if shK > 0 else None
            if not pl or lo > pl["p"]:
                sd = 1
        elif sd != -1 and sl and c < sl["p"]:
            hi = maxH(sl["j"] + 1, i)["p"]
            ph = sw[slK - 1] if slK > 0 else None
            if not ph or hi < ph["p"]:
                sd = -1
        # sóng lớn
        if bd == 0:
            if sd == 1:
                bd, strong, usedH = 1, minL(sh["j"], i), sh
            elif sd == -1:
                bd, strong, usedL = -1, maxH(sl["j"], i), sl
        elif bd == -1:
            if c > strong["p"]:
                bd, strong, usedH, usedL = 1, minL(strong["j"], i), sh, None
                sd = 1
            elif sl and c < sl["p"] and usedL is not sl:
                strong, usedL = maxH(sl["j"], i), sl
        else:
            if c < strong["p"]:
                bd, strong, usedL, usedH = -1, maxH(strong["j"], i), sl, None
                sd = -1
            elif sh and c > sh["p"] and usedH is not sh:
                strong, usedH = minL(sh["j"], i), sh
        if ghi is not None:
            ghi.append((sd, bd, sl["p"] if sl else None, sh["p"] if sh else None))
    ten = {1: "tăng", -1: "giảm", 0: "chưa rõ"}
    return {"nho": ten[sd], "lon": ten[bd], "strong": strong["p"] if strong else None,
            "sh": sh["p"] if sh else None, "sl": sl["p"] if sl else None}


def xu_huong(bars, chi_tiet=False):
    """Hướng sóng NHỎ (dùng cho bảng tìm lệnh T1)."""
    if len(bars) < 10:
        return ("chưa rõ", f"chỉ {len(bars)} nến") if chi_tiet else "chưa rõ"
    s = cau_truc(bars)
    if chi_tiet:
        moc = s["sh"] if s["nho"] == "giảm" else s["sl"]
        return s["nho"], (f"{len(bars)} nến · sóng nhỏ {s['nho']} (đổi khi vượt {round(moc) if moc else '?'}) · "
                          f"sóng lớn {s['lon']} (mốc gốc {round(s['strong']) if s['strong'] else '?'})")
    return s["nho"]
