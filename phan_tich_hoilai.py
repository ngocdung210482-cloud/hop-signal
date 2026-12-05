"""Phân tích 1 lần: vùng bò/gấu nhỏ 1H, sau khi bứt 1,15 ATR thì đặt LIMIT chờ giá hồi về vùng.
So 3 cách vào: (1) vào ngay khi bứt, (2) limit ở mép vùng, (3) limit ở 50% cú bứt.
SL chung = cực trị từ lúc chạm ∓ 1,15 ATR. TP 1R/2R tính theo giá vào thực tế. Limit chờ tối đa 6h.
Cùng nến 5m vừa khớp vừa chạm SL → thua. Lọc thêm: T1 sóng nhỏ Ngày/4H/1H cùng hướng (lúc chạm).
Chạy BTC (dữ liệu đã dùng) và ETH, SOL (dữ liệu mới)."""
import os
import numpy as np
import pandas as pd
import phan_tich_bogau as pb
import t1_song

DIR = os.path.dirname(os.path.abspath(__file__))
HS = 1.15
log = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); log.append(s)

def kq(H, L, T, j0, phia, vao, sl, gio=12):
    rr = abs(vao - sl); s = 1 if phia == "long" else -1
    het = T[j0] + np.timedelta64(gio, "h")
    out = []
    for R in (1, 2):
        tp = vao + s * R * rr; r = None
        for j in range(j0 + 1, len(T)):
            if T[j] > het: break
            if (L[j] <= sl) if s == 1 else (H[j] >= sl): r = 0; break
            if (H[j] >= tp) if s == 1 else (L[j] <= tp): r = 1; break
        out.append(r)
    return out

def chay(sym, tu=None):
    den = pd.Timestamp.utcnow().tz_localize(None).floor("5min")
    tu = tu or den - pd.Timedelta(days=183)
    b5 = pb.nen_binance(tu - pd.Timedelta(days=150), den, sym)
    tr = pd.concat([b5.h - b5.l, (b5.h - b5.c.shift()).abs(), (b5.l - b5.c.shift()).abs()], axis=1).max(axis=1)
    b5["atr"] = tr.rolling(14).mean().shift(1)
    T, C, H, L, A = b5.t.values, b5.c.values, b5.h.values, b5.l.values, b5.atr.values
    st = {}
    for k, rule in (("1h", "1h"), ("4h", "4h"), ("D", "1D")):
        b = pb.gop(b5, rule); g = []
        t1_song.cau_truc([{"h": x.h, "l": x.l, "c": x.c} for x in b.itertuples()], g)
        st[k] = ((b.t + pd.Timedelta(rule)).values, np.array([x[0] for x in g]))
    def s_at(k, t):
        dong, s = st[k]; j = np.searchsorted(dong, t, side="right") - 1
        return s[j] if j >= 0 else 0
    b1 = pb.gop(b5, "1h")
    h1, l1 = pb.swings(b1)
    Z = pd.DataFrame(pb.vung(b1, l1, "long", "1h") + pb.vung(b1, h1, "short", "1h")).sort_values("t_hl")
    bat_dau = np.datetime64(tu)
    rows = []
    for _, z in Z.iterrows():
        if np.datetime64(z.t_hl) < bat_dau: continue
        s = 1 if z.phia == "long" else -1
        j = np.searchsorted(T, np.datetime64(z.t_hl))
        lim = np.searchsorted(T, np.datetime64(z.t_hl + pd.Timedelta(days=30)))
        cham = None
        for k in range(j, min(lim, len(T))):
            if (s == 1 and L[k] <= z.hi) or (s == -1 and H[k] >= z.lo): cham = k; break
        if cham is None: continue
        canh = z.hi if s == 1 else z.lo
        cuc = L[cham] if s == 1 else H[cham]
        vao = None
        for k in range(cham, len(T)):
            if T[k] > T[cham] + np.timedelta64(2, "h"): break
            cuc = min(cuc, L[k]) if s == 1 else max(cuc, H[k])
            if np.isnan(A[k]): continue
            if (C[k] - (canh + s * HS * A[k])) * s >= 0: vao = k; break
        if vao is None: continue
        sl = cuc - s * HS * A[vao]
        t0 = T[cham]
        r = {"t": pd.Timestamp(T[vao]), "phia": z.phia,
             "t1": all(s_at(k_, t0) == s for k_ in ("1h", "4h", "D"))}
        r["n1"], r["n2"] = kq(H, L, T, vao, z.phia, C[vao], sl)
        r["n_sl"] = abs(C[vao] - sl) / C[vao] * 100
        for ten, gia in (("m", canh), ("g", (canh + C[vao]) / 2)):
            khop = None
            for k in range(vao + 1, len(T)):
                if T[k] > T[vao] + np.timedelta64(6, "h"): break
                if (L[k] <= gia) if s == 1 else (H[k] >= gia): khop = k; break
            if khop is None or (gia - sl) * s <= 0:
                r[ten + "1"] = r[ten + "2"] = None; r[ten + "_khop"] = False; continue
            r[ten + "_khop"] = True
            r[ten + "_sl"] = abs(gia - sl) / gia * 100
            if (L[khop] <= sl) if s == 1 else (H[khop] >= sl):
                r[ten + "1"] = r[ten + "2"] = 0
            else:
                r[ten + "1"], r[ten + "2"] = kq(H, L, T, khop, z.phia, gia, sl)
        rows.append(r)
    return pd.DataFrame(rows).sort_values("t")

def tom(df, c, nhan):
    # 1 lệnh mỗi phía trong 12h
    ban, w1, w2 = {}, [], []
    for _, x in df.iterrows():
        if x.t < ban.get(x.phia, pd.Timestamp(0)) or pd.isna(x[c + "1"]): continue
        w1.append(int(x[c + "1"]))
        if not pd.isna(x[c + "2"]): w2.append(int(x[c + "2"]))
        ban[x.phia] = x.t + pd.Timedelta(hours=12)
    if not w1:
        p(f"  {nhan:30} n=0"); return
    st_ = mx = 0
    for v in w1:
        st_ = 0 if v else st_ + 1; mx = max(mx, st_)
    w1, w2 = np.array(w1), np.array(w2)
    khop = "" if c == "n" else f" · khớp {df[c + '_khop'].mean()*100:.0f}% số lần bứt"
    p(f"  {nhan:30} SL {df[c + '_sl'].median():.2f}%{khop} | 1R: n={len(w1)} thắng {w1.mean()*100:.0f}% "
      f"EV {2*w1.mean()-1:+.2f}R chuỗi thua {mx} | 2R thắng {w2.mean()*100:.0f}% EV {3*w2.mean()-1:+.2f}R")

def main():
    for sym in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
        d = chay(sym)
        d.to_csv(os.path.join(DIR, f"phan_tich_hoilai_{sym[:3]}.csv"), index=False)
        p(f"\n===== {sym} (6 tháng) =====")
        for loc, nhan_loc in ((None, "tất cả"), (True, "T1 Ngày/4H/1H cùng hướng")):
            X = d if loc is None else d[d.t1]
            p(f" [{nhan_loc}]")
            tom(X, "n", "vào ngay khi bứt 1,15 ATR")
            tom(X, "m", "limit ở mép vùng")
            tom(X, "g", "limit 50% cú bứt")
    with open(os.path.join(DIR, "phan_tich_hoilai.txt"), "w") as f:
        f.write("\n".join(log) + "\n")

if __name__ == "__main__":
    main()
