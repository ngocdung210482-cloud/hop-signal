"""Kiểm tra dài hạn với vùng bò/gấu vẽ THEO LUẬT NGƯỜI DÙNG (khung 1H):
  • Vùng bò: đáy 1H (3/3). Cây nến giảm cuối cùng dẫn vào đáy (trong 3 nến tính tới đáy).
    Vùng hợp lệ khi có nến đóng cửa > giá cao của cây nến giảm đó (trong 8 nến sau đáy) = bò thắng.
    Hộp = [râu thấp nhất, thân cao nhất] của các nến từ cây nến giảm tới trước nến thắng (kẹp 0,1–0,8%).
  • Vùng gấu đối xứng.
  • "Mạnh": cú đẩy (12 nến 1H sau nến thắng) đóng vượt vùng đối diện gần nhất còn hiệu lực.
  • Vùng có hiệu lực từ lúc nến thắng đóng cửa; dùng lần chạm đầu (30 ngày).
Vào lệnh: chạm → bứt 1,15 ATR 5m trong 2h → (vào ngay | limit 50%), SL cực trị ∓ 1,15 ATR, TP 1R/2R.
"""
import os
import sys
import numpy as np
import pandas as pd
import phan_tich_bogau as pb
import phan_tich_hoilai as hl
import phan_tich_dai as pd_
import t1_song

DIR = os.path.dirname(os.path.abspath(__file__))
HS = 1.15
log = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); log.append(s)

def vung_dung(b1):
    O, Hh, Lw, C, T = b1.o.values, b1.h.values, b1.l.values, b1.c.values, b1.t.values
    hs, ls = pb.swings(b1)
    Z = []
    for idx, phia in ((ls, "long"), (hs, "short")):
        s = 1 if phia == "long" else -1
        for i in idx:
            # cây nến ngược chiều cuối cùng dẫn vào đáy/đỉnh
            k = None
            for j in range(i, max(i - 3, 0) - 1, -1):
                if (s == 1 and C[j] < O[j]) or (s == -1 and C[j] > O[j]):
                    k = j; break
            if k is None:
                continue
            moc = Hh[k] if s == 1 else Lw[k]
            thang = None
            for j in range(i + 1, min(i + 9, len(b1))):
                if (s == 1 and C[j] > moc) or (s == -1 and C[j] < moc):
                    thang = j; break
            if thang is None:
                continue
            base = slice(k, thang)
            if s == 1:
                lo = Lw[base].min(); hi = np.maximum(O[base], C[base]).max()
                hi = min(max(hi, lo * 1.001), lo * 1.008)
            else:
                hi = Hh[base].max(); lo = np.minimum(O[base], C[base]).min()
                lo = max(min(lo, hi * 0.999), hi * 0.992)
            Z.append({"phia": phia, "lo": lo, "hi": hi, "t_tao": pd.Timestamp(T[i]),
                      "t_hl": pd.Timestamp(T[thang]) + pd.Timedelta("1h"), "j_thang": thang})
    Z = pd.DataFrame(Z).sort_values("t_hl").reset_index(drop=True)
    # mạnh: cú đẩy phá vùng đối diện gần nhất đang có hiệu lực
    t_manh = []
    for _, z in Z.iterrows():
        s = 1 if z.phia == "long" else -1
        doi = Z[(Z.phia != z.phia) & (Z.t_hl <= z.t_hl) & (Z.t_hl > z.t_hl - pd.Timedelta(days=30))]
        doi = doi[doi.lo > z.hi] if s == 1 else doi[doi.hi < z.lo]
        tm = pd.NaT
        if len(doi):
            gan = doi.loc[doi.lo.idxmin()] if s == 1 else doi.loc[doi.hi.idxmax()]
            j0 = int(z.j_thang)
            for j in range(j0, min(j0 + 12, len(C))):
                if (s == 1 and C[j] > gan.hi) or (s == -1 and C[j] < gan.lo):
                    tm = pd.Timestamp(T[j]) + pd.Timedelta("1h"); break
        t_manh.append(tm)
    Z["t_manh"] = t_manh
    return Z

def chay(sym, tu):
    den = pd.Timestamp.utcnow().tz_localize(None).floor("5min")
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
    Z = vung_dung(b1)
    # khoảng đỉnh–đáy xu hướng 4H (T1: đáy gần, đỉnh gần) tại lúc tạo vùng
    b4 = pb.gop(b5, "4h"); g4 = []
    t1_song.cau_truc([{"h": x.h, "l": x.l, "c": x.c} for x in b4.itertuples()], g4)
    d4 = (b4.t + pd.Timedelta("4h")).values
    H1, L1, T1h = b1.h.values, b1.l.values, b1.t.values
    t23 = []
    for _, z in Z.iterrows():
        j4 = np.searchsorted(d4, np.datetime64(z.t_tao), side="right") - 1
        tt = pd.NaT
        if j4 >= 0 and g4[j4][2] and g4[j4][3]:
            R = abs(g4[j4][3] - g4[j4][2])
            j1 = np.searchsorted(T1h, np.datetime64(z.t_tao))
            goc = z.lo if z.phia == "long" else z.hi
            for j in range(j1, min(j1 + 72, len(T1h))):
                if (z.phia == "long" and H1[j] - goc >= 2 / 3 * R) or (z.phia == "short" and goc - L1[j] >= 2 / 3 * R):
                    tt = pd.Timestamp(T1h[j]) + pd.Timedelta("1h"); break
        t23.append(tt)
    Z["t_23"] = t23
    rows = []
    for _, z0 in Z.iterrows():
      for loai, t_hl in (("thuong", z0.t_hl), ("manh", z0.t_manh), ("23", z0.t_23),
                         ("manh23", max(z0.t_manh, z0.t_23) if pd.notna(z0.t_manh) and pd.notna(z0.t_23) else pd.NaT)):
        z = z0
        if pd.isna(t_hl) or t_hl < tu: continue
        t_hl = max(t_hl, z0.t_hl)
        s = 1 if z.phia == "long" else -1
        j = np.searchsorted(T, np.datetime64(t_hl))
        lim = np.searchsorted(T, np.datetime64(t_hl + pd.Timedelta(days=30)))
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
        r = {"t": pd.Timestamp(T[vao]), "phia": z.phia, "loai": loai,
             "t1": all(s_at(k_, T[cham]) == s for k_ in ("1h", "4h", "D"))}
        r["n1"], r["n2"] = hl.kq(H, L, T, vao, z.phia, C[vao], sl)
        r["n_sl"] = abs(C[vao] - sl) / C[vao] * 100
        gia = (canh + C[vao]) / 2
        khop = None
        for k in range(vao + 1, len(T)):
            if T[k] > T[vao] + np.timedelta64(6, "h"): break
            if (L[k] <= gia) if s == 1 else (H[k] >= gia): khop = k; break
        if khop is None:
            r["g1"] = r["g2"] = None
        elif (L[khop] <= sl) if s == 1 else (H[khop] >= sl):
            r["g1"] = r["g2"] = 0
        else:
            r["g1"], r["g2"] = hl.kq(H, L, T, khop, z.phia, gia, sl)
        rows.append(r)
    return pd.DataFrame(rows).sort_values("t")

def main():
    syms = sys.argv[1:] or ["BTCUSDT"]
    for sym in syms:
        d = chay(sym, pd.Timestamp("2020-01-01"))
        d.to_csv(os.path.join(DIR, f"phan_tich_vungdung_{sym[:-4]}.csv"), index=False)
        p(f"\n===== {sym} — vùng theo luật bò/gấu thắng =====")
        for nl, X in ((nl_ + (" + T1" if t1_ else ""), d[(d.loai == lo_) & (d.t1 if t1_ else True)])
                      for lo_, nl_ in (("thuong", "bò/gấu thắng"), ("manh", "MẠNH"), ("23", "chạy 2/3"),
                                       ("manh23", "MẠNH + 2/3")) for t1_ in (False, True)):
            for c, nc in (("n", "vào ngay"), ("g", "limit 50%")):
                Y = pd_.chon(X, c)
                p(f" [{nl:18} · {nc:9}] {pd_.dong(Y, c)}")
        Y = pd_.chon(d[d.loai == "manh"], "n")
        p("  từng năm (MẠNH · vào ngay):")
        for nam, g in Y.groupby(Y.t.dt.year):
            p(f"     {nam}: {pd_.dong(g, 'n')}")
    with open(os.path.join(DIR, f"phan_tich_vungdung_{syms[0][:-4]}.txt"), "w") as f:
        f.write("\n".join(log) + "\n")

if __name__ == "__main__":
    main()
