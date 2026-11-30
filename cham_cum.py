"""
"Chạm cụm" — mỗi lần giá chạm một cụm thanh lý, đo:
  • MAE: giá đi QUÁ cụm tối đa bao nhiêu % (để chọn cắt lỗ)
  • MFE: giá quay đầu tối đa bao nhiêu % (để chọn chốt lời)
  • Với từng mức chốt lời 0,5 / 1 / 1,5 / 2 / 3 %: trước khi chạm mức đó, giá đã đi ngược bao nhiêu %
    → sau này chọn cặp SL/TP bất kỳ là tính được thắng/thua:
       thắng nếu  mae_truoc_tp_X < SL   (và cột đó có số, tức là đã chạm TP).
Giả định lệnh limit đặt ĐÚNG giá cụm. Theo dõi 12 giờ rồi ghi nhat_ky_cham_cum.csv.
Nến 15m: nếu trong cùng 1 nến vừa chạm TP vừa đi ngược, tính theo hướng bất lợi (thận trọng).
Chỉ ghi nhật ký, không gửi ntfy.
"""
import datetime as dt
import os

import dot_quet
import tl_okx

DIR = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(DIR, "nhat_ky_cham_cum.csv")
VN = dt.timedelta(hours=7)
THEO_DOI = dt.timedelta(hours=12)
MUC_TP = (0.5, 1.0, 1.5, 2.0, 3.0)


def _vn(t):
    return (t + VN).strftime("%H:%M %d/%m")


def ghi_dinh_day_1h(state, b1):
    """Lưu đỉnh/đáy 1H của ~3 ngày gần nhất (nến có râu cao/thấp nhất trong 3 nến mỗi bên)."""
    dinh, day = [], []
    for j in range(3, len(b1) - 3):
        if all(b1[j]["h"] >= b1[k]["h"] for k in range(j - 3, j + 4) if k != j):
            dinh.append(b1[j]["h"])
        if all(b1[j]["l"] <= b1[k]["l"] for k in range(j - 3, j + 4) if k != j):
            day.append(b1[j]["l"])
    state["dd1h"] = {"dinh": dinh[-12:], "day": day[-12:]}


def dac_diem(cfg, state, phia, L):
    """Đặc điểm của 1 cụm để đánh giá mốc mạnh/yếu (ghi nhật ký để kiểm chứng):
       cuoi_dai : sau cụm này (đi tiếp 0,5%) không còn cụm nào cùng phía → hết nhiên liệu
       dd_cu    : cụm nằm ngay ngoài đáy/đỉnh 1H cũ (trong 0,4%) → thanh lý + cắt lỗ chồng lên nhau
       trong_vung: trùng vùng bò/gấu bạn vẽ (±0,2%)
       tich_luy : tổng triệu USD cụm đã bị quét trong nhịp hiện tại tính tới cụm này"""
    k = "cum_long_duoi_gia" if phia == "long" else "cum_short_tren_gia"
    ds = cfg.get(k, [])
    xa = [m for m in ds if (m < L if phia == "long" else m > L) and abs(m / L - 1) * 100 <= 0.5]
    cuoi_dai = not xa
    dd = state.get("dd1h", {}).get("day" if phia == "long" else "dinh", [])
    # cụm nằm ngoài mốc cũ (dưới đáy cũ với long, trên đỉnh cũ với short), cách ≤ 0,4%
    dd_cu = any(0 <= ((x - L) if phia == "long" else (L - x)) / L * 100 <= 0.4 for x in dd)
    trong_vung = any(v["tu"] * 0.998 <= L <= v["den"] * 1.002 for v in cfg.get("vung", []))
    n = state.get("dq_nhip") or {}
    dung_huong = (n.get("huong") == "xuong") if phia == "long" else (n.get("huong") == "len")
    tich_luy = round(sum(c[1] for c in n.get("cum", [])), 1) if dung_huong else 0.0
    t1 = state.get("t1") or {}
    huong = "tăng" if phia == "long" else "giảm"
    if t1 and all(t1.get(k) == huong for k in ("ngay", "4h", "1h")):
        sao_t1 = 2
    elif t1 and t1.get("4h") == huong and t1.get("1h") == huong:
        sao_t1 = 1
    else:
        sao_t1 = 0
    t1_txt = "/".join(t1.get(k, "?") for k in ("ngay", "4h", "1h")) if t1 else ""
    sao = sum([cuoi_dai, dd_cu, trong_vung]) + sao_t1
    return {"cuoi_dai": cuoi_dai, "dd_cu": dd_cu, "trong_vung": trong_vung,
            "tich_luy": tich_luy, "sao_t1": sao_t1, "t1": t1_txt, "sao": sao}


def mo_ta(d):
    ds = []
    if d["cuoi_dai"]:
        ds.append("cụm cuối dải (sau đó trống)")
    if d["dd_cu"]:
        ds.append("ngay ngoài đỉnh/đáy 1H cũ")
    if d["trong_vung"]:
        ds.append("trùng vùng bò/gấu")
    if d.get("sao_t1") == 2:
        ds.append("thuận sóng T1 cả Ngày/4H/1H")
    elif d.get("sao_t1") == 1:
        ds.append("thuận sóng T1 4H/1H")
    return ("⭐" * d["sao"] + " " + ", ".join(ds)) if ds else "mốc thường (còn cụm phía sau)"


def _ghi(c, state=None):
    dot_quet._them_cot(CSV, "thanh_ly_that_okx_trieu_quanh_luc_cham")
    dot_quet._them_cot(CSV, "thanh_ly_uoc_tong_trieu")
    for cot in ("cuoi_dai", "ngoai_dinh_day_cu", "trong_vung", "tich_luy_trieu_truoc_cum", "so_sao",
                "sao_t1", "t1_ngay_4h_1h", "kl_dot_bien_so_4h_truoc"):
        dot_quet._them_cot(CSV, cot)
    tl = ""
    try:
        t = dt.datetime.fromisoformat(c["t"])
        kq = tl_okx.tong(state or {}, t - dt.timedelta(minutes=15), t + dt.timedelta(minutes=45))
        if kq is not None:
            tl = round((kq[0] if c["phia"] == "long" else kq[1]) / 1e6, 2)
    except Exception:  # noqa
        pass
    moi = not os.path.exists(CSV)
    with open(CSV, "a", encoding="utf-8") as f:
        if moi:
            f.write("cham_luc_vn,phien,phia,cum,trieu_usd,xu_huong_4h,thuan_nguoc,kl_so_voi_tb_24h,"
                    "mae_pct,mfe_pct,"
                    + ",".join(f"mae_truoc_tp_{x}" for x in MUC_TP) + ",thanh_ly_that_okx_trieu_quanh_luc_cham,thanh_ly_uoc_tong_trieu,"
                    "cuoi_dai,ngoai_dinh_day_cu,trong_vung,tich_luy_trieu_truoc_cum,so_sao,"
                    "sao_t1,t1_ngay_4h_1h,kl_dot_bien_so_4h_truoc\n")
        f.write(f"{_vn(dt.datetime.fromisoformat(c['t']))},{c['phien']},{c['phia']},{c['muc']},{c['trieu']},"
                f"{c['xu_huong']},{c['thuan']},{c['kl_tl']},{round(c['mae'], 2)},{round(c['mfe'], 2)},"
                + ",".join("" if c["tp"][str(x)] is None else str(round(c["tp"][str(x)], 2)) for x in MUC_TP)
                + f",{tl},{'' if tl == '' or not (state or {}).get('tl_hs') else round(tl * state['tl_hs'], 1)},"
                + (",".join(str(c["dd"].get(x, "")) for x in ("cuoi_dai", "dd_cu", "trong_vung", "tich_luy", "sao",
                                                               "sao_t1", "t1"))
                   if c.get("dd") else ",,,,,,") + f",{c.get('kl_db', '')}" + "\n")


def _cap_nhat_mot(c, b):
    """Cập nhật MAE/MFE với 1 nến. Lệnh long tại cụm long (giá rơi xuống), short tại cụm short."""
    L = c["muc"]
    long_ = c["phia"] == "long"
    nguoc = (L - b["l"]) / L * 100 if long_ else (b["h"] - L) / L * 100
    thuan = (b["h"] - L) / L * 100 if long_ else (L - b["l"]) / L * 100
    c["mae"] = max(c["mae"], nguoc)               # thận trọng: tính phần đi ngược của nến trước
    for x in MUC_TP:
        if c["tp"][str(x)] is None and thuan >= x:
            c["tp"][str(x)] = c["mae"]
    c["mfe"] = max(c["mfe"], thuan)


def cap_nhat(state, cfg, bars, b4):
    """bars: nến 15m đã đóng (cũ → mới). Gọi mỗi lần bot chạy."""
    moc = state.get("cc_nen")
    state["cc_nen"] = bars[-1]["t"].isoformat()
    if moc is None:
        return
    moc = dt.datetime.fromisoformat(moc)
    vs = [b.get("v", 0) for b in bars[-96:] if b.get("v")]
    tb = sum(vs) / len(vs) if vs else None
    dang = state.setdefault("cc_dang", [])
    da = state.setdefault("cc_da", {})
    for i, b in enumerate(bars):
        if b["t"] <= moc or i == 0:
            continue
        truoc = bars[i - 1]["c"]
        # theo dõi các lần chạm đang mở
        for c in dang:
            if b["t"] > dt.datetime.fromisoformat(c["t"]):
                _cap_nhat_mot(c, b)
        # lần chạm mới
        for phia, k in (("long", "cum_long_duoi_gia"), ("short", "cum_short_tren_gia")):
            tien = cfg.get(k.replace("gia", "trieu"), [])
            for j, L in enumerate(cfg.get(k, [])):
                dung_phia = truoc > L if phia == "long" else truoc < L
                cham = b["l"] <= L if phia == "long" else b["h"] >= L
                khoa = f"{phia}:{L}"
                if not (dung_phia and cham):
                    continue
                if khoa in da and b["t"] - dt.datetime.fromisoformat(da[khoa]) < THEO_DOI:
                    continue
                da[khoa] = b["t"].isoformat()
                xh = dot_quet.xu_huong_4h([x for x in b4 if x["t"] + dt.timedelta(hours=4) <= b["t"]] or b4)
                thuan = "chưa rõ" if xh == "chưa rõ" else \
                    ("thuận" if (phia == "long") == (xh == "tăng") else "ngược")
                c = {"phia": phia, "muc": L, "trieu": tien[j] if j < len(tien) else "",
                     "t": b["t"].isoformat(), "phien": dot_quet.phien(b["t"]), "xu_huong": xh,
                     "thuan": thuan, "kl_tl": round(b.get("v", 0) / tb, 1) if tb and b.get("v") else "",
                     "mae": 0.0, "mfe": 0.0, "tp": {str(x): None for x in MUC_TP},
                     "dd": dac_diem(cfg, state, phia, L)}
                db = dot_quet.kl_dot_bien(bars, b["t"], b["t"])
                c["kl_db"] = "" if db is None else round(db, 1)
                # nến chạm: phần đi ngược tính đủ, phần quay đầu chỉ tính tới giá đóng (thận trọng)
                nguoc = (L - b["l"]) / L * 100 if phia == "long" else (b["h"] - L) / L * 100
                c["mae"] = max(0.0, nguoc)
                thuan_dong = (b["c"] - L) / L * 100 if phia == "long" else (L - b["c"]) / L * 100
                c["mfe"] = max(0.0, thuan_dong)
                for x in MUC_TP:
                    if thuan_dong >= x:
                        c["tp"][str(x)] = c["mae"]
                dang.append(c)
    # kết thúc các lần chạm đã đủ 12 giờ
    con = []
    for c in dang:
        if bars[-1]["t"] - dt.datetime.fromisoformat(c["t"]) >= THEO_DOI:
            _ghi(c, state)
        else:
            con.append(c)
    state["cc_dang"] = con
    for k in [k for k, v in da.items() if bars[-1]["t"] - dt.datetime.fromisoformat(v) > dt.timedelta(hours=48)]:
        del da[k]
