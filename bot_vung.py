"""
Bot "Vùng bò/gấu 1H + T1 + bứt 1,15 ATR" — BTC, SOL. Báo qua ntfy, KHÔNG tự vào lệnh.

Luật (đã kiểm tra 6 tháng: BTC thắng 63%, SOL 62% ở TP 1R):
  1. Vùng bò nhỏ = nến đáy 1H (3 nến trái/3 nến phải): [đáy, max(mở, đóng)];
     vùng gấu nhỏ = nến đỉnh 1H: [min(mở, đóng), đỉnh]. Độ rộng kẹp 0,1%–0,6%.
     Vùng có hiệu lực sau khi đủ 3 nến bên phải; chỉ dùng LẦN CHẠM ĐẦU (trong 30 ngày).
  2. Lúc chạm: sóng nhỏ T1 Ngày, 4H, 1H phải CÙNG hướng với vùng (bò → tăng, gấu → giảm).
  3. Trong 2 giờ sau khi chạm: nến 5m đóng cửa vượt mép vùng ≥ 1,15·ATR(14, 5m).
  4. Báo: đặt LIMIT ở giữa cú bứt (mép vùng ↔ giá đóng nến bứt);
     SL = cực trị từ lúc chạm ∓ 1,15·ATR; TP 1R và 2R; limit hết hạn sau 6 giờ.
  Mỗi đồng mỗi phía tối đa 1 tín hiệu / 12 giờ.
Mọi tín hiệu (kể cả T1 không cùng hướng) đều ghi vào nhat_ky_bot_vung.csv; chỉ báo ntfy khi T1 cùng hướng.
Bot tự theo dõi: khớp / không khớp, thắng / thua 1R và 2R (theo dõi 12h sau khi khớp).
"""
import csv
import datetime as dt
import json
import os
import sys

import requests

import t1_song

DIR = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(DIR, "bot_vung_state.json")
NHAT_KY = os.path.join(DIR, "nhat_ky_bot_vung.csv")
DONG = ["BTCUSDT", "SOLUSDT"]
HS = 1.15
UA = {"User-Agent": "Mozilla/5.0"}
VN = dt.timedelta(hours=7)
H = dt.timedelta(hours=1)
COT = ["dong", "phia", "t1_cung_huong", "vung_tu", "vung_den", "t_tao_vung_vn", "cham_luc_vn", "bung_luc_vn",
       "gia_bung", "limit", "sl", "tp1", "tp2", "sl_pct", "khop_luc_vn", "ket_qua_1R", "ket_qua_2R",
       "dong_lenh_luc_vn", "ghi_chu"]


def lay_nen(sym, khung, so):
    nguon = [("https://fapi.binance.com/fapi/v1/klines", 1500),
             ("https://data-api.binance.vision/api/v3/klines", 1000)]
    loi = None
    for url, toi_da in nguon:
        try:
            r = requests.get(url, params={"symbol": sym, "interval": khung, "limit": min(so, toi_da)},
                             headers=UA, timeout=20)
            r.raise_for_status()
            out = [{"t": dt.datetime.utcfromtimestamp(k[0] / 1000), "o": float(k[1]), "h": float(k[2]),
                    "l": float(k[3]), "c": float(k[4])} for k in r.json()]
            if len(out) > 20:
                return out
        except Exception as e:  # noqa
            loi = e
    raise RuntimeError(f"Không lấy được nến {sym} {khung}: {loi}")


def chi_nen_dong(bars, do_dai, now):
    return [b for b in bars if b["t"] + do_dai <= now]


def chuoi_t1(bars):
    g = []
    t1_song.cau_truc(bars, g)
    return g


def t1_luc(bars, g, do_dai, t):
    """sóng nhỏ T1 của nến đã đóng gần nhất trước/tại thời điểm t"""
    s = 0
    for b, x in zip(bars, g):
        if b["t"] + do_dai <= t:
            s = x[0]
        else:
            break
    return s


def atr_series(b5, n=14):
    tr = [None]
    for i in range(1, len(b5)):
        b, p = b5[i], b5[i - 1]
        tr.append(max(b["h"] - b["l"], abs(b["h"] - p["c"]), abs(b["l"] - p["c"])))
    out = [None] * len(b5)
    for i in range(n + 1, len(b5)):
        out[i] = sum(tr[i - n:i]) / n   # ATR của 14 nến TRƯỚC nến i
    return out


def vung_1h(b1, n=3):
    out = []
    for i in range(n, len(b1) - n):
        x = b1[i]
        cua_so = b1[i - n:i + n + 1]
        hl = b1[i + n]["t"] + H
        if x["l"] == min(b["l"] for b in cua_so):
            lo, hi = x["l"], max(x["o"], x["c"])
            hi = min(max(hi, lo * 1.001), lo * 1.006)
            out.append({"phia": "long", "lo": lo, "hi": hi, "t_tao": x["t"], "t_hl": hl})
        if x["h"] == max(b["h"] for b in cua_so):
            lo, hi = min(x["o"], x["c"]), x["h"]
            lo = max(min(lo, hi * 0.999), hi * 0.994)
            out.append({"phia": "short", "lo": lo, "hi": hi, "t_tao": x["t"], "t_hl": hl})
    return out


def vn(t):
    return (t + VN).strftime("%H:%M %d/%m") if t else ""


def f(x, sym):
    return f"{x:,.0f}".replace(",", ".") if sym.startswith("BTC") else f"{x:,.2f}"


def ntfy(topic, title, msg, prio=4, tags=None):
    if not topic:
        print("[ntfy giả lập]", title, "|", msg.replace("\n", " / "))
        return
    try:
        requests.post("https://ntfy.sh/", timeout=20, json={"topic": topic, "title": title, "message": msg,
                                                           "priority": prio, "tags": tags or []}).raise_for_status()
    except Exception as e:  # noqa
        print("ntfy lỗi:", e)


def ghi_nhat_ky(lenh):
    moi = not os.path.exists(NHAT_KY)
    rows = []
    if not moi:
        with open(NHAT_KY, encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    rows = [r for r in rows if r.get("_id") != lenh["_id"]] if rows and "_id" in rows[0] else rows
    rows.append({**{k: lenh.get(k, "") for k in COT}, "_id": lenh["_id"]})
    with open(NHAT_KY, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COT + ["_id"])
        w.writeheader()
        w.writerows(rows)


def quet_dong(sym, state, now, topic, test):
    b5 = chi_nen_dong(lay_nen(sym, "5m", 1500), dt.timedelta(minutes=5), now)
    b1 = chi_nen_dong(lay_nen(sym, "1h", 1500), H, now)
    b4 = chi_nen_dong(lay_nen(sym, "4h", 1000), 4 * H, now)
    bd = chi_nen_dong(lay_nen(sym, "1d", 500), 24 * H, now)
    g1, g4, gd = chuoi_t1(b1), chuoi_t1(b4), chuoi_t1(bd)
    atr = atr_series(b5)
    t5_dau = b5[0]["t"]
    st = state.setdefault(sym, {"da_bao": {}, "lenh": [], "cho_tiep": {}})
    s_ = {"long": 1, "short": -1}

    # ── 1) tìm tín hiệu mới ──
    for z in vung_1h(b1[-24 * 30:]):
        if z["t_hl"] < now - dt.timedelta(days=30):
            continue
        key = f"{z['phia']}|{z['t_tao'].isoformat()}"
        if key in st["da_bao"]:
            continue
        s = s_[z["phia"]]
        # lần chạm đầu: dò bằng nến 1H trước vùng dữ liệu 5m, sau đó dò bằng 5m
        cham = None
        da_cham_truoc = False
        for b in b1:
            if b["t"] < z["t_hl"] or b["t"] + H > t5_dau:
                continue
            if (s == 1 and b["l"] <= z["hi"]) or (s == -1 and b["h"] >= z["lo"]):
                da_cham_truoc = True
                break
        if da_cham_truoc:
            st["da_bao"][key] = "cham_truoc"
            continue
        for i, b in enumerate(b5):
            if b["t"] < z["t_hl"]:
                continue
            if (s == 1 and b["l"] <= z["hi"]) or (s == -1 and b["h"] >= z["lo"]):
                cham = i
                break
        if cham is None:
            continue
        t_cham = b5[cham]["t"]
        canh = z["hi"] if s == 1 else z["lo"]
        cuc = b5[cham]["l"] if s == 1 else b5[cham]["h"]
        bung = None
        for i in range(cham, len(b5)):
            if b5[i]["t"] > t_cham + 2 * H:
                break
            cuc = min(cuc, b5[i]["l"]) if s == 1 else max(cuc, b5[i]["h"])
            if atr[i] is None:
                continue
            if (b5[i]["c"] - (canh + s * HS * atr[i])) * s >= 0:
                bung = i
                break
        if bung is None:
            if now > t_cham + 2 * H + dt.timedelta(minutes=10):
                st["da_bao"][key] = "khong_bung"
            continue
        st["da_bao"][key] = "bung"
        t_bung = b5[bung]["t"]
        if now - (t_bung + dt.timedelta(minutes=5)) > H:
            continue  # tín hiệu quá cũ (bot vừa khởi động lại) → bỏ, không báo muộn
        t1 = [t1_luc(bd, gd, 24 * H, t_cham), t1_luc(b4, g4, 4 * H, t_cham), t1_luc(b1, g1, H, t_cham)]
        cung = all(x == s for x in t1)
        gia_bung = b5[bung]["c"]
        sl = cuc - s * HS * atr[bung]
        limit = (canh + gia_bung) / 2
        if (limit - sl) * s <= 0:
            continue
        r = abs(limit - sl)
        lenh = {"_id": f"{sym}|{key}", "dong": sym[:-4], "phia": z["phia"], "t1_cung_huong": int(cung),
                "vung_tu": round(z["lo"], 2), "vung_den": round(z["hi"], 2), "t_tao_vung_vn": vn(z["t_tao"]),
                "cham_luc_vn": vn(t_cham), "bung_luc_vn": vn(t_bung + dt.timedelta(minutes=5)), "gia_bung": gia_bung,
                "limit": round(limit, 2), "sl": round(sl, 2), "tp1": round(limit + s * r, 2),
                "tp2": round(limit + s * 2 * r, 2), "sl_pct": round(r / limit * 100, 2),
                "_t_bung": (t_bung + dt.timedelta(minutes=5)).isoformat(), "_trang_thai": "cho_khop"}
        k_cho = z["phia"] + ("" if cung else "_khac")
        cho = st["cho_tiep"].get(k_cho)
        if cho and dt.datetime.fromisoformat(cho) > t_bung:
            lenh["ghi_chu"] = "bỏ: đã có tín hiệu cùng phía trong 12h"
            lenh["_trang_thai"] = "bo"
            ghi_nhat_ky(lenh)
            continue
        st["cho_tiep"][k_cho] = (t_bung + 12 * H).isoformat()
        st["lenh"].append(lenh)
        ghi_nhat_ky(lenh)
        if cung:
            ten = "LONG" if s == 1 else "SHORT"
            t1_txt = "Ngày/4H/1H cùng " + ("tăng ⬆️" if s == 1 else "giảm ⬇️")
            ntfy(topic, f"{'🟢' if s == 1 else '🔴'} {ten} {sym[:-4]} — đặt LIMIT {f(limit, sym)}",
                 f"Vùng {'bò' if s == 1 else 'gấu'} 1H {f(z['lo'], sym)}–{f(z['hi'], sym)} (tạo {vn(z['t_tao'])}), "
                 f"chạm {vn(t_cham)}, bứt 1,15 ATR lúc {vn(t_bung + dt.timedelta(minutes=5))} (đóng {f(gia_bung, sym)}).\n"
                 f"T1: {t1_txt}.\n"
                 f"👉 LIMIT {f(limit, sym)} · SL {f(sl, sym)} ({r / limit * 100:.2f}%)\n"
                 f"   TP 1R {f(limit + s * r, sym)} · TP 2R {f(limit + s * 2 * r, sym)}\n"
                 f"Hủy limit nếu tới {vn(t_bung + dt.timedelta(minutes=5) + 6 * H)} chưa khớp.",
                 prio=4 if not test else 2, tags=["chart_with_upwards_trend" if s == 1 else "chart_with_downwards_trend"])

    # ── 2) theo dõi lệnh đang chờ / đang chạy ──
    con = []
    for L in st["lenh"]:
        s = s_[L["phia"]]
        t_bung = dt.datetime.fromisoformat(L["_t_bung"])
        sau = [b for b in b5 if b["t"] >= t_bung]
        if L["_trang_thai"] == "cho_khop":
            for b in sau:
                if b["t"] > t_bung + 6 * H:
                    break
                if (s == 1 and b["l"] <= L["limit"]) or (s == -1 and b["h"] >= L["limit"]):
                    L["_trang_thai"] = "da_khop"
                    L["_t_khop"] = b["t"].isoformat()
                    L["khop_luc_vn"] = vn(b["t"])
                    if (s == 1 and b["l"] <= L["sl"]) or (s == -1 and b["h"] >= L["sl"]):
                        L["ket_qua_1R"] = L["ket_qua_2R"] = "thua"
                    break
            if L["_trang_thai"] == "cho_khop" and now > t_bung + 6 * H:
                L["_trang_thai"] = "het_han"
                L["ghi_chu"] = "không khớp trong 6h"
                ghi_nhat_ky(L)
                if L["t1_cung_huong"]:
                    ntfy(topic, f"⌛ Hủy limit {L['dong']} {f(L['limit'], sym)}", "6 giờ chưa khớp — hủy lệnh chờ.",
                         prio=2, tags=["hourglass"])
                continue
            if L["_trang_thai"] == "da_khop":
                ghi_nhat_ky(L)
        if L["_trang_thai"] == "da_khop":
            t_khop = dt.datetime.fromisoformat(L["_t_khop"])
            for R, cot in ((1, "ket_qua_1R"), (2, "ket_qua_2R")):
                if L.get(cot):
                    continue
                tp = L["tp1"] if R == 1 else L["tp2"]
                for b in b5:
                    if b["t"] <= t_khop:
                        continue
                    if b["t"] > t_khop + 12 * H:
                        break
                    if (s == 1 and b["l"] <= L["sl"]) or (s == -1 and b["h"] >= L["sl"]):
                        L[cot] = "thua"
                        break
                    if (s == 1 and b["h"] >= tp) or (s == -1 and b["l"] <= tp):
                        L[cot] = "thắng"
                        break
                if not L.get(cot) and now > t_khop + 12 * H:
                    L[cot] = "hết giờ"
            if L.get("ket_qua_1R") and not L.get("_bao_1R"):
                L["_bao_1R"] = 1
                ghi_nhat_ky(L)
                if L["t1_cung_huong"]:
                    ntfy(topic, f"{'✅' if L['ket_qua_1R'] == 'thắng' else '❌'} {L['dong']} {L['phia'].upper()} "
                                f"limit {f(L['limit'], sym)}: 1R {L['ket_qua_1R']}",
                         "Kết quả 2R sẽ ghi vào nhật ký.", prio=2, tags=["memo"])
            if L.get("ket_qua_1R") and L.get("ket_qua_2R"):
                L["dong_lenh_luc_vn"] = vn(now)
                ghi_nhat_ky(L)
                continue
        con.append(L)
    st["lenh"] = con
    # dọn khóa cũ
    han = now - dt.timedelta(days=35)
    st["da_bao"] = {k: v for k, v in st["da_bao"].items()
                    if dt.datetime.fromisoformat(k.split("|")[1]) > han}


def main():
    test = "--test" in sys.argv
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    try:
        with open(STATE, encoding="utf-8") as fh:
            state = json.load(fh)
    except Exception:  # noqa
        state = {}
    now = dt.datetime.utcnow()
    lan_dau = not state
    for sym in DONG:
        try:
            quet_dong(sym, state, now, topic, test)
        except Exception as e:  # noqa
            print(f"{sym}: lỗi — {e}")
    if lan_dau:
        ntfy(topic, "🤖 Bot vùng bò/gấu + T1 đã chạy (BTC, SOL)",
             "Chỉ báo khi: T1 Ngày/4H/1H cùng hướng + giá chạm vùng bò/gấu nhỏ 1H + bứt 1,15 ATR (5m).\n"
             "Tin báo gồm giá LIMIT, SL, TP 1R/2R. Bot không tự vào lệnh.\n"
             "Bot quét thanh lý cũ đã tắt thông báo (vẫn ghi nhật ký).", prio=3, tags=["robot"])
    with open(STATE, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=1, default=str)
    # tóm tắt để xem trong log
    for sym in DONG:
        st = state.get(sym, {})
        print(sym, "lệnh đang theo dõi:", len(st.get("lenh", [])), "· vùng đã xét:", len(st.get("da_bao", {})))


if __name__ == "__main__":
    main()
