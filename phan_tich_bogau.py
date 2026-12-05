"""
Phân tích 1 lần: vùng bò/gấu tự vẽ theo cách của người dùng + bứt 1,15 ATR (5m).

Vùng bò (đáy) tại nến swing low: [đáy, giá đóng/mở cao hơn của nến đó] — nơi giằng co rồi phe bò thắng.
Vùng gấu (đỉnh) đối xứng. Độ rộng vùng kẹp trong 0,1%–0,6%.
  - nhỏ: swing trên nến 1H (3 nến trái, 3 nến phải)
  - lớn: swing trên nến 4H (3 trái, 3 phải) = đỉnh/đáy xu hướng
Vùng có hiệu lực sau khi swing được xác nhận; chỉ lấy LẦN CHẠM ĐẦU; hủy khi nến 1H đóng xuyên qua vùng.
Chạm vùng → trong 2h, nến 5m đóng ≥ mép vùng + 1,15·ATR(14,5m) → vào lệnh;
SL = cực trị từ lúc chạm ∓ 1,15·ATR; TP 1R / 2R; theo dõi 12h; mỗi phía 1 lệnh một lúc.
Chia theo: nhỏ/lớn, thuận/ngược xu hướng 4H (đỉnh-đáy), tuổi vùng, phiên.
"""
import datetime as dt
import os
import time

import numpy as np
import pandas as pd
import requests

DIR = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0"}
HS = 1.15
THANG = 6
log = []


def p(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    log.append(s)


def nen_binance(tu, den):
    out, t = [], int(tu.timestamp() * 1000)
    end = int(den.timestamp() * 1000)
    while t < end:
        r = requests.get("https://fapi.binance.com/fapi/v1/klines",
                         params={"symbol": "BTCUSDT", "interval": "5m", "startTime": t, "limit": 1500},
                         headers=UA, timeout=30)
        d = r.json()
        if not isinstance(d, list) or not d:
            break
        out += d
        t = d[-1][0] + 300000
        time.sleep(0.15)
    df = pd.DataFrame([{"t": pd.Timestamp(k[0], unit="ms"), "o": float(k[1]), "h": float(k[2]),
                        "l": float(k[3]), "c": float(k[4]), "v": float(k[5])} for k in out])
    return df.drop_duplicates("t").sort_values("t").reset_index(drop=True)


def gop(b5, rule):
    x = b5.set_index("t").resample(rule, label="left", closed="left").agg(
        {"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()
    return x.reset_index()


def swings(b, n=3):
    hs, ls = [], []
    for i in range(n, len(b) - n):
        h, l = b.h.iloc[i - n:i + n + 1], b.l.iloc[i - n:i + n + 1]
        if b.h.iloc[i] == h.max():
            hs.append(i)
        if b.l.iloc[i] == l.min():
            ls.append(i)
    return hs, ls


def vung(b, idx, phia, khung, n=3):
    dur = pd.Timedelta(khung)
    out = []
    for i in idx:
        x = b.iloc[i]
        if phia == "long":
            lo, hi = x.l, max(x.o, x.c)
        else:
            lo, hi = min(x.o, x.c), x.h
        w = (hi - lo) / lo
        if w < 0.001:
            if phia == "long":
                hi = lo * 1.001
            else:
                lo = hi * 0.999
        if w > 0.006:
            if phia == "long":
                hi = lo * 1.006
            else:
                lo = hi * 0.994
        out.append({"phia": phia, "lo": lo, "hi": hi, "t_tao": x.t, "t_hl": b.t.iloc[i + n] + dur,
                    "khung": khung})
    return out


def ket_qua(b5, j0, phia, vao, sl, gio=12):
    rr = abs(vao - sl)
    res = []
    het = b5.t.iloc[j0] + pd.Timedelta(hours=gio)
    H, L, T = b5.h.values, b5.l.values, b5.t.values
    for R in (1, 2):
        tp = vao + R * rr if phia == "long" else vao - R * rr
        r = None
        for j in range(j0 + 1, len(b5)):
            if T[j] > np.datetime64(het):
                break
            if (L[j] <= sl) if phia == "long" else (H[j] >= sl):
                r = 0
                break
            if (H[j] >= tp) if phia == "long" else (L[j] <= tp):
                r = 1
                break
        res.append(r)
    return res


def xu_huong(b4, hs, ls, t):
    """Xu hướng 4H theo 2 đỉnh và 2 đáy đã xác nhận gần nhất trước t."""
    hc = [i for i in hs if b4.t.iloc[min(i + 3, len(b4) - 1)] + pd.Timedelta("4h") <= t][-2:]
    lc = [i for i in ls if b4.t.iloc[min(i + 3, len(b4) - 1)] + pd.Timedelta("4h") <= t][-2:]
    if len(hc) < 2 or len(lc) < 2:
        return "?"
    up = b4.h.iloc[hc[1]] > b4.h.iloc[hc[0]] and b4.l.iloc[lc[1]] > b4.l.iloc[lc[0]]
    dn = b4.h.iloc[hc[1]] < b4.h.iloc[hc[0]] and b4.l.iloc[lc[1]] < b4.l.iloc[lc[0]]
    return "tăng" if up else ("giảm" if dn else "đi ngang")


def phien(t):
    h = (t + pd.Timedelta(hours=7)).hour
    return "Á" if 7 <= h < 14 else ("Âu" if 14 <= h < 20 else "Mỹ")


def main():
    den = pd.Timestamp.utcnow().tz_localize(None).floor("5min")
    tu = den - pd.Timedelta(days=30 * THANG + 5)
    b5 = nen_binance(tu, den)
    p(f"nến 5m Binance: {len(b5)} ({b5.t.iloc[0]} → {b5.t.iloc[-1]})")
    tr = pd.concat([b5.h - b5.l, (b5.h - b5.c.shift()).abs(), (b5.l - b5.c.shift()).abs()], axis=1).max(axis=1)
    b5["atr"] = tr.rolling(14).mean().shift(1)
    b1, b4 = gop(b5, "1h"), gop(b5, "4h")
    h1, l1 = swings(b1)
    h4, l4 = swings(b4)
    Z = vung(b1, l1, "long", "1h") + vung(b1, h1, "short", "1h") + \
        vung(b4, l4, "long", "4h") + vung(b4, h4, "short", "4h")
    Z = pd.DataFrame(Z).sort_values("t_hl").reset_index(drop=True)
    p("số vùng:", len(Z), Z.khung.value_counts().to_dict())

    T = b5.t.values
    C, Hh, Ll, A = b5.c.values, b5.h.values, b5.l.values, b5.atr.values
    # đóng cửa 1H để hủy vùng
    c1 = b1.set_index("t").c
    rows = []
    for _, z in Z.iterrows():
        s = 1 if z.phia == "long" else -1
        j = np.searchsorted(T, np.datetime64(z.t_hl))
        cham = None
        # tìm lần chạm đầu (trong 30 ngày), hủy nếu nến 1H đóng xuyên trước đó
        lim = np.searchsorted(T, np.datetime64(z.t_hl + pd.Timedelta(days=30)))
        for k in range(j, min(lim, len(b5))):
            if z.phia == "long" and Ll[k] <= z.hi:
                cham = k
                break
            if z.phia == "short" and Hh[k] >= z.lo:
                cham = k
                break
        if cham is None:
            continue
        t0 = pd.Timestamp(T[cham])
        canh = z.hi if z.phia == "long" else z.lo
        cuc = Ll[cham] if z.phia == "long" else Hh[cham]
        vao = None
        for k in range(cham, len(b5)):
            if pd.Timestamp(T[k]) > t0 + pd.Timedelta(hours=2):
                break
            cuc = min(cuc, Ll[k]) if z.phia == "long" else max(cuc, Hh[k])
            if np.isnan(A[k]):
                continue
            if (C[k] - (canh + s * HS * A[k])) * s >= 0:
                vao = k
                break
        r = {"t_cham": t0, "phia": z.phia, "khung": z.khung, "tuoi_gio": (t0 - z.t_tao).total_seconds() / 3600,
             "xu": xu_huong(b4, h4, l4, t0), "phien": phien(t0),
             "xuyen": (Ll[cham:cham + 24].min() < z.lo * 0.998) if z.phia == "long" else (Hh[cham:cham + 24].max() > z.hi * 1.002)}
        if vao is not None:
            sl = cuc - s * HS * A[vao]
            r1, r2 = ket_qua(b5, vao, z.phia, C[vao], sl)
            r.update({"t_vao": pd.Timestamp(T[vao]), "vao": C[vao], "sl": sl, "r1": r1, "r2": r2,
                      "sl_pct": abs(C[vao] - sl) / C[vao] * 100})
        rows.append(r)
    d = pd.DataFrame(rows).sort_values("t_cham").reset_index(drop=True)
    d["thuan"] = np.where(d.xu == "?", "?", np.where(((d.phia == "long") & (d.xu == "tăng")) |
                                                  ((d.phia == "short") & (d.xu == "giảm")), "thuận",
                                                  np.where(d.xu == "đi ngang", "đi ngang", "ngược")))
    d.to_csv(os.path.join(DIR, "phan_tich_bogau.csv"), index=False)

    # 1 lệnh mỗi phía một lúc
    lenh, ban = [], {"long": pd.Timestamp(0), "short": pd.Timestamp(0)}
    for _, x in d[d.get("t_vao").notna()].sort_values("t_vao").iterrows():
        if x.t_vao < ban[x.phia]:
            continue
        lenh.append(x)
        ban[x.phia] = x.t_vao + pd.Timedelta(hours=12)
    L_ = pd.DataFrame(lenh)

    def tom(df, nhan):
        if df is None or len(df) == 0:
            p(f"{nhan:30} n=0")
            return
        out = []
        for R in (1, 2):
            w = df[f"r{R}"].dropna().astype(int).values
            s = mx = 0
            for v in w:
                s = 0 if v else s + 1
                mx = max(mx, s)
            wr = w.mean() if len(w) else float("nan")
            out.append(f"{R}R: n={len(w)} thắng {wr*100:.0f}% EV {wr*R-(1-wr):+.2f}R chuỗi thua {mx}")
        p(f"{nhan:30} " + " | ".join(out))

    p(f"\nSL trung vị {L_.sl_pct.median():.2f}% · số lần chạm vùng {len(d)} · có bứt 1,15 ATR {d.t_vao.notna().sum()}")
    p("\n=== Tỉ lệ giá XUYÊN vùng (thủng >0,2% trong 2h sau khi chạm) ===")
    for k in ("1h", "4h"):
        for th in ("thuận", "ngược", "đi ngang"):
            s_ = d[(d.khung == k) & (d.thuan == th)]
            if len(s_):
                p(f"  vùng {'nhỏ' if k=='1h' else 'LỚN'} {th:8}: xuyên {s_.xuyen.mean()*100:.0f}% (n={len(s_)})")
    for a, b_, nh in ((0, 24, "<1 ngày"), (24, 72, "1–3 ngày"), (72, 9999, ">3 ngày")):
        s_ = d[(d.tuoi_gio >= a) & (d.tuoi_gio < b_)]
        p(f"  tuổi vùng {nh:9}: xuyên {s_.xuyen.mean()*100:.0f}% (n={len(s_)})")

    p("\n=== Kết quả lệnh (bứt 1,15 ATR, 1 lệnh mỗi phía một lúc) ===")
    tom(L_, "TẤT CẢ")
    for k in ("1h", "4h"):
        tom(L_[L_.khung == k], f"vùng {'nhỏ (1H)' if k=='1h' else 'LỚN (4H)'}")
    for th in ("thuận", "ngược", "đi ngang"):
        tom(L_[L_.thuan == th], f"{th} xu hướng 4H")
    for k in ("1h", "4h"):
        for th in ("thuận", "ngược"):
            tom(L_[(L_.khung == k) & (L_.thuan == th)], f"  {'nhỏ' if k=='1h' else 'LỚN'} + {th}")
    for a, b_, nh in ((0, 24, "<1 ngày"), (24, 72, "1–3 ngày"), (72, 9999, ">3 ngày")):
        tom(L_[(L_.tuoi_gio >= a) & (L_.tuoi_gio < b_)], f"tuổi vùng {nh}")
    for ph in ("Á", "Âu", "Mỹ"):
        tom(L_[L_.phien == ph], f"phiên {ph}")
    for ph in ("long", "short"):
        tom(L_[L_.phia == ph], ph)
    p("\n=== Từng tháng (kiểm tra ổn định) ===")
    L_["thang"] = L_.t_vao.dt.strftime("%Y-%m")
    for m, g in L_.groupby("thang"):
        tom(g, m)
    with open(os.path.join(DIR, "phan_tich_bogau.txt"), "w") as f:
        f.write("\n".join(log) + "\n")


if __name__ == "__main__":
    main()
