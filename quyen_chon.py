"""
Quyền chọn BTC (Deribit) — chỉ để THAM KHẢO, không ảnh hưởng tín hiệu vào lệnh.

Mỗi ngày (sau 8h sáng VN) gửi 1 tin ntfy:
  • Kỳ đáo hạn gần nhất + kỳ đáo hạn LỚN nhất trong ~40 ngày tới
  • Mỗi kỳ: 3 mức Call nhiều hợp đồng nhất (trên giá)  → kháng cự / "tường"
            3 mức Put  nhiều hợp đồng nhất (dưới giá) → hỗ trợ / "tường"
            Max Pain, tỷ lệ Put/Call, thời gian còn lại tới đáo hạn (15h thứ Sáu giờ VN)
Đồng thời ghi 1 dòng/ngày vào nhat_ky_quyen_chon.csv để sau này đối chiếu.

Dữ liệu: API công khai của Deribit (miễn phí, không cần tài khoản).
Open interest của Deribit tính bằng BTC (1 hợp đồng = 1 BTC).
"""
import csv
import datetime as dt
import os

URL = "https://www.deribit.com/api/v2/public/get_book_summary_by_currency"
THANG = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
         "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
VN = dt.timedelta(hours=7)
SO_NGAY_KY_LON = 40
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nhat_ky_quyen_chon.csv")


def _fmt(x):
    return f"{x:,.0f}".replace(",", ".")


def _ngay_dao_han(s):
    """'27DEC26' hoặc '5DEC26' → 08:00 UTC ngày đó (= 15h giờ VN)."""
    ngay, thang, nam = int(s[:-5]), THANG[s[-5:-2]], 2000 + int(s[-2:])
    return dt.datetime(nam, thang, ngay, 8, 0)


def lay_du_lieu(requests, ua):
    r = requests.get(URL, params={"currency": "BTC", "kind": "option"}, timeout=25, headers=ua)
    r.raise_for_status()
    ds = []
    for x in r.json()["result"]:
        try:
            _, han, gia_th, loai = x["instrument_name"].split("-")
            oi = float(x.get("open_interest") or 0)
            if oi <= 0:
                continue
            ds.append({"han": _ngay_dao_han(han), "k": float(gia_th), "loai": loai, "oi": oi})
        except (ValueError, KeyError):
            continue
    return ds


def max_pain(hd):
    """Mức giá đáo hạn khiến người MUA quyền chọn nhận về ít tiền nhất."""
    muc = sorted({h["k"] for h in hd})
    tot, tot_tien = None, None
    for S in muc:
        tien = sum(h["oi"] * (max(0.0, S - h["k"]) if h["loai"] == "C" else max(0.0, h["k"] - S))
                   for h in hd)
        if tot_tien is None or tien < tot_tien:
            tot, tot_tien = S, tien
    return tot


def phan_tich_ky(hd, gia):
    call, put = {}, {}
    for h in hd:
        d = call if h["loai"] == "C" else put
        d[h["k"]] = d.get(h["k"], 0.0) + h["oi"]
    tong_c, tong_p = sum(call.values()), sum(put.values())
    tuong_c = sorted(((k, v) for k, v in call.items() if k > gia), key=lambda x: -x[1])[:3]
    tuong_p = sorted(((k, v) for k, v in put.items() if k < gia), key=lambda x: -x[1])[:3]
    return {"call": tuong_c, "put": tuong_p,          # mức nhiều hợp đồng nhất đứng đầu
            "max_pain": max_pain(hd), "pcr": (tong_p / tong_c) if tong_c else None,
            "tong_btc": tong_c + tong_p}


def tong_hop(ds, gia, t_now):
    theo_han = {}
    for h in ds:
        if h["han"] > t_now:
            theo_han.setdefault(h["han"], []).append(h)
    if not theo_han:
        return None
    han_gan = min(theo_han)
    trong_tam = [h for h in theo_han if h - t_now <= dt.timedelta(days=SO_NGAY_KY_LON)]
    han_lon = max(trong_tam, key=lambda h: sum(x["oi"] for x in theo_han[h]))
    ky = [("gần nhất", han_gan, phan_tich_ky(theo_han[han_gan], gia))]
    if han_lon != han_gan:
        ky.append(("LỚN nhất", han_lon, phan_tich_ky(theo_han[han_lon], gia)))
    return ky


def _con_lai(han, t_now):
    s = int((han - t_now).total_seconds() // 3600)
    return f"còn {s // 24} ngày {s % 24} giờ" if s >= 24 else f"còn {s} giờ"


def soan_tin(ky, gia, t_now):
    dong = [f"Giá BTC: {_fmt(gia)}"]
    dao_han_hom_nay = False
    for ten, han, a in ky:
        vn = han + VN
        if vn.date() == (t_now + VN).date():
            dao_han_hom_nay = True
        dong += ["",
                 f"📅 Kỳ {ten}: 15h {vn:%d/%m} ({_con_lai(han, t_now)}) — "
                 f"{_fmt(a['tong_btc'])} BTC ≈ {_fmt(a['tong_btc'] * gia / 1e6)} triệu USD",
                 "Tường Call (kháng cự): " + (", ".join(f"{_fmt(k)} ({_fmt(v)})" for k, v in a["call"]) or "—"),
                 "Tường Put (hỗ trợ): " + (", ".join(f"{_fmt(k)} ({_fmt(v)})" for k, v in a["put"]) or "—"),
                 f"Max Pain: {_fmt(a['max_pain'])} ({(a['max_pain'] / gia - 1) * 100:+.1f}% so với giá)"
                 + (f" | Put/Call: {a['pcr']:.2f}" if a["pcr"] is not None else "")]
    dong += ["", "Số trong ngoặc = số BTC hợp đồng mở. Chỉ để tham khảo, kết hợp vùng bò/gấu."]
    tieu_de = ("⏰ Hôm nay 15h đáo hạn quyền chọn BTC" if dao_han_hom_nay
               else "📊 Quyền chọn BTC: tường Call/Put & Max Pain")
    return tieu_de, "\n".join(dong)


def ghi_log(ky, gia, t_now):
    moi = not os.path.exists(LOG)
    with open(LOG, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if moi:
            w.writerow(["ngay_vn", "gia", "ky", "dao_han", "tong_btc", "max_pain", "put_call",
                        "tuong_call", "tuong_put"])
        for ten, han, a in ky:
            w.writerow([(t_now + VN).strftime("%Y-%m-%d %H:%M"), round(gia), ten, (han + VN).strftime("%Y-%m-%d"),
                        round(a["tong_btc"]), round(a["max_pain"]),
                        "" if a["pcr"] is None else round(a["pcr"], 2),
                        " ".join(f"{k:.0f}:{v:.0f}" for k, v in a["call"]),
                        " ".join(f"{k:.0f}:{v:.0f}" for k, v in a["put"])])


def cap_nhat(state, requests, ua, gia, t_now, gui, ep=False):
    """Gửi tin + ghi nhật ký 1 lần/ngày (sau 8h VN). ep=True: gửi ngay (lần chạy thử)."""
    hom_nay = (t_now + VN).date().isoformat()
    if not ep and ((t_now + VN).hour < 8 or state.get("qc_ngay") == hom_nay):
        return "đã gửi hôm nay / chưa tới 8h"
    ky = tong_hop(lay_du_lieu(requests, ua), gia, t_now)
    if not ky:
        return "không có dữ liệu"
    tieu_de, noi_dung = soan_tin(ky, gia, t_now)
    gui(tieu_de, noi_dung, 3, ["bar_chart"])
    if state.get("qc_ngay") != hom_nay:
        ghi_log(ky, gia, t_now)
    state["qc_ngay"] = hom_nay
    return f"đã gửi ({len(ky)} kỳ)"
