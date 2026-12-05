"""Phân tích 1 lần: lọc lệnh vùng bò/gấu (phan_tich_bogau.csv) theo sóng T1 Ngày + 4H."""
import os
import numpy as np
import pandas as pd
import phan_tich_bogau as pb
import t1_song

DIR = os.path.dirname(os.path.abspath(__file__))
log = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); log.append(s)

def main():
    d = pd.read_csv(os.path.join(DIR, "phan_tich_bogau.csv"), parse_dates=["t_cham", "t_vao"])
    tu = d.t_cham.min() - pd.Timedelta(days=150)
    b5 = pb.nen_binance(tu, pd.Timestamp.utcnow().tz_localize(None).floor("5min"))
    tt = {}
    for k, rule in (("1h", "1h"), ("4h", "4h"), ("D", "1D")):
        b = pb.gop(b5, rule)
        g = []
        t1_song.cau_truc([{"h": x.h, "l": x.l, "c": x.c} for x in b.itertuples()], g)
        tt[k] = ((b.t + pd.Timedelta(rule)).values, g)
    def trang(k, t, idx):
        dong, g = tt[k]
        j = np.searchsorted(dong, np.datetime64(t), side="right") - 1
        return g[j][idx] if j >= 0 else 0
    d = d[d.t_vao.notna()].sort_values("t_vao")
    lenh, ban = [], {"long": pd.Timestamp(0), "short": pd.Timestamp(0)}
    for _, x in d.iterrows():
        if x.t_vao < ban[x.phia]:
            continue
        lenh.append(x); ban[x.phia] = x.t_vao + pd.Timedelta(hours=12)
    L = pd.DataFrame(lenh)
    s = np.where(L.phia == "long", 1, -1)
    for k in ("1h", "4h", "D"):
        L["nho_" + k] = [trang(k, t, 0) for t in L.t_vao]
        L["lon_" + k] = [trang(k, t, 1) for t in L.t_vao]
        L["thuan_nho_" + k] = L["nho_" + k].values == s
        L["thuan_lon_" + k] = L["lon_" + k].values == s

    def tom(df, nhan):
        if len(df) == 0:
            p(f"{nhan:44} n=0"); return
        w = df.r1.dropna().astype(int).values
        st = mx = 0
        for v in w:
            st = 0 if v else st + 1; mx = max(mx, st)
        wr = w.mean()
        w2 = df.r2.dropna().astype(int).values
        p(f"{nhan:44} 1R: n={len(w)} thắng {wr*100:.0f}% EV {2*wr-1:+.2f}R chuỗi thua {mx} | 2R thắng {w2.mean()*100:.0f}% EV {3*w2.mean()-1:+.2f}R")

    for kh, ten in (("1h", "VÙNG NHỎ 1H"), ("4h", "VÙNG LỚN 4H")):
        X = L[L.khung == kh]
        p(f"\n=== {ten} ===")
        tom(X, "tất cả")
        for loai in ("nho", "lon"):
            tl = "sóng nhỏ" if loai == "nho" else "sóng lớn"
            tom(X[X[f"thuan_{loai}_4h"]], f"thuận {tl} 4H")
            tom(X[X[f"thuan_{loai}_D"]], f"thuận {tl} Ngày")
            tom(X[X[f"thuan_{loai}_4h"] & X[f"thuan_{loai}_D"]], f"thuận {tl} Ngày + 4H")
            tom(X[~X[f"thuan_{loai}_4h"] & ~X[f"thuan_{loai}_D"]], f"ngược {tl} cả Ngày + 4H")
            tom(X[X[f"thuan_{loai}_4h"] & X[f"thuan_{loai}_D"] & X[f"thuan_{loai}_1h"]], f"thuận {tl} Ngày + 4H + 1H")
        g = X[X.thuan_nho_4h & X.thuan_nho_D].copy()
        g["thang"] = g.t_vao.dt.strftime("%Y-%m")
        p("  từng tháng (thuận sóng nhỏ Ngày + 4H):")
        for m, gg in g.groupby("thang"):
            tom(gg, "   " + m)
    with open(os.path.join(DIR, "phan_tich_xuhuong.txt"), "w") as f:
        f.write("\n".join(log) + "\n")

if __name__ == "__main__":
    main()
