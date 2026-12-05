"""Kiểm tra dài hạn: luật bot_vung (vùng nhỏ 1H + T1 Ngày/4H/1H cùng hướng + bứt 1,15 ATR)
trên 2020–2026, nhiều đồng (BNB, XRP, DOGE, ADA chưa từng dùng để tìm luật). Chia theo năm."""
import os
import sys
import numpy as np
import pandas as pd
import phan_tich_hoilai as hl

DIR = os.path.dirname(os.path.abspath(__file__))
log = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); log.append(s)

def chon(df, c):
    ban, out = {}, []
    for _, x in df.sort_values("t").iterrows():
        if x.t < ban.get(x.phia, pd.Timestamp(0)) or pd.isna(x[c + "1"]): continue
        out.append(x); ban[x.phia] = x.t + pd.Timedelta(hours=12)
    return pd.DataFrame(out)

def dong(df, c):
    if len(df) == 0: return "n=0"
    w = df[c + "1"].astype(int).values
    st = mx = 0
    for v in w:
        st = 0 if v else st + 1; mx = max(mx, st)
    w2 = df[c + "2"].dropna().astype(int).values
    ev2 = 3 * w2.mean() - 1 if len(w2) else float("nan")
    return f"n={len(w):4d} thắng {w.mean()*100:3.0f}% EV1R {2*w.mean()-1:+.2f} chuỗi thua {mx:2d} | EV2R {ev2:+.2f}"

def main():
    syms = sys.argv[1:] or ["BTCUSDT", "SOLUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT"]
    tong = []
    for sym in syms:
        d = hl.chay(sym, pd.Timestamp("2020-01-01"))
        d.to_csv(os.path.join(DIR, f"phan_tich_dai_{sym[:-4]}.csv"), index=False)
        d["nam"] = d.t.dt.year
        p(f"\n===== {sym} =====")
        for loc, nl in ((True, "T1 cùng hướng"), (None, "không lọc")):
            X = d[d.t1] if loc else d
            for c, nc in (("g", "limit 50%"), ("n", "vào ngay")):
                Y = chon(X, c)
                p(f" [{nl} · {nc}] TỔNG {dong(Y, c)}")
                if loc and c == "g":
                    for nam, g in Y.groupby(Y.t.dt.year):
                        p(f"     {nam}: {dong(g, c)}")
                    Y = Y.assign(dong=sym[:-4]); tong.append(Y)
    T = pd.concat(tong)
    p("\n===== GỘP mọi đồng (T1 cùng hướng · limit 50%) =====")
    p(f" TỔNG {dong(T.sort_values('t'), 'g')}")
    for nam, g in T.groupby(T.t.dt.year):
        p(f"   {nam}: {dong(g.sort_values('t'), 'g')}")
    ten = "phan_tich_dai.txt" if len(syms) > 1 else f"phan_tich_dai_{syms[0][:-4]}.txt"
    with open(os.path.join(DIR, ten), "w") as f:
        f.write("\n".join(log) + "\n")

if __name__ == "__main__":
    main()
