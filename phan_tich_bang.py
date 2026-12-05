"""
Phân tích 1 lần: "tảng băng" (hấp thụ) + bứt 1,15 ATR (Scott Pulcini) trên dữ liệu khớp lệnh Binance Futures (BTCUSDT), dự phòng OKX.

Hấp thụ phía LONG tại mức P (dải $30): trong 15 phút, lượng BÁN chủ động khớp trong dải
[P, P+30] lớn bất thường (≥ K × trung vị tổng lượng bán chủ động mỗi 15 phút của 24h trước),
dải này là đáy của 15 phút đó, và trong 15 phút tiếp theo giá KHÔNG thủng P quá $30.
SHORT đối xứng (lượng MUA chủ động dồn vào đỉnh mà giá không vượt lên).

Sau sự kiện (trong 2h): nến 5m đóng cửa ≥ P + 1,15·ATR(14,5m) → vào lệnh,
SL = cực trị sự kiện − 1,15·ATR, TP 1R và 2R, theo dõi 12h (cùng nến chạm cả 2 → thua).

Phần A: mọi sự kiện hấp thụ trong ~3 tuần (K = 0 / 1 / 2 / 3; K=0 = chỉ cần "đáy giữ được").
Phần B: các lần chạm cụm trong nhat_ky_cham_cum.csv có / không có hấp thụ gần cụm.
"""
import datetime as dt
import io
import os
import sys
import time
import zipfile

import numpy as np
import pandas as pd
import requests

from phan_tich_xac_nhan import lay_nen, ket_qua

DIR = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0"}
VN = dt.timedelta(hours=7)
INST = "BTC-USDT-SWAP"
CT = 0.01  # 1 hợp đồng = 0,01 BTC
DAI = 30.0
HS = 1.15
NGAY_TU = dt.date(2026, 11, 13)
NGAY_DEN = dt.date(2026, 12, 4)
log = []


def p(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    log.append(s)


def tai_ngay(d):
    ds, dd = d.strftime("%Y%m%d"), d.strftime("%Y-%m-%d")
    urls = [
        f"https://data.binance.vision/data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-{dd}.zip",
        f"https://static.okx.com/cdn/okex/traderecords/trades/daily/{ds}/{INST}-trades-{dd}.zip",
        f"https://www.okx.com/cdn/okex/traderecords/trades/daily/{ds}/{INST}-trades-{dd}.zip",
    ]
    for u in urls:
        try:
            r = requests.get(u, headers=UA, timeout=180)
            if r.status_code == 200 and r.content[:2] == b"PK":
                return r.content, u
        except Exception as e:
            p("lỗi", u, e)
    return None, None


def gop_ngay(raw):
    """→ (theo phút × dải × phía: khối lượng BTC), (theo phút: giá min/max)"""
    z = zipfile.ZipFile(io.BytesIO(raw))
    ten = z.namelist()[0]
    with z.open(ten) as f:
        df = pd.read_csv(f, encoding_errors="ignore")
    if "binance" in ten.lower() or "aggTrades" in ten:
        with z.open(ten) as f:
            df = pd.read_csv(f, header=None, dtype=str)
        if not str(df.iloc[0, 1]).replace(".", "").isdigit():
            df = df.iloc[1:]
        df = df.iloc[:, :7]
        df.columns = ["agg_trade_id", "price", "quantity", "first_trade_id", "last_trade_id",
                      "transact_time", "is_buyer_maker"]
        for c in ("price", "quantity"):
            df[c] = df[c].astype(float)
        df["transact_time"] = df.transact_time.astype("int64")
    if "is_buyer_maker" in df.columns:  # Binance: người mua là maker → lệnh BÁN chủ động
        bm = df.is_buyer_maker.astype(str).str.lower().isin(["true", "1"])
        df = pd.DataFrame({"side": np.where(bm, "sell", "buy"), "price": df.price,
                           "size": df.quantity / CT, "created_time": df.transact_time})
    cols = {c.lower().strip(): c for c in df.columns}
    def col(*keys):
        for k in keys:
            for c in cols:
                if k in c:
                    return cols[c]
        raise KeyError(keys)
    side = df[col("side")].astype(str).str.lower().str.strip()
    px = df[col("price")].astype(float)
    sz = df[col("size", "sz", "qty")].astype(float) * CT
    ts = df[col("created_time", "time", "ts")].astype("int64")
    if ts.max() < 1e12:
        ts = ts * 1000
    elif ts.max() > 1e14:  # micro giây
        ts = ts // 1000
    m = (ts // 60000).astype("int64")
    pb = (np.floor(px / DAI) * DAI).astype("int64")
    g = pd.DataFrame({"m": m, "pb": pb, "sell": np.where(side == "sell", sz, 0.0),
                      "buy": np.where(side == "buy", sz, 0.0)}).groupby(["m", "pb"]).sum()
    mm = pd.DataFrame({"m": m, "px": px}).groupby("m").px.agg(["min", "max"])
    return g, mm


def main():
    G, MM, nguon = [], [], None
    d = NGAY_TU
    while d <= NGAY_DEN:
        raw, u = tai_ngay(d)
        if raw is None:
            p("không tải được ngày", d)
        else:
            nguon = u
            g, mm = gop_ngay(raw)
            G.append(g)
            MM.append(mm)
            p("đã đọc", d, f"{len(mm)} phút")
        d += dt.timedelta(days=1)
        time.sleep(0.5)
    if not G:
        p("KHÔNG có dữ liệu khớp lệnh — dừng")
        ghi()
        sys.exit(0)
    p("nguồn:", nguon)
    g = pd.concat(G).groupby(level=[0, 1]).sum()
    mm = pd.concat(MM).groupby(level=0).agg({"min": "min", "max": "max"}).sort_index()
    phut = mm.index.values

    # tổng mua/bán chủ động mỗi phút → trung vị theo cửa sổ 15p trong 24h trước
    tong = g.groupby(level=0).sum()
    tong = tong.reindex(range(phut.min(), phut.max() + 1), fill_value=0.0)
    s15 = tong.rolling(15).sum()
    nen_sell = s15.sell.rolling(1440).median().shift(15)
    nen_buy = s15.buy.rolling(1440).median().shift(15)
    mm = mm.reindex(range(phut.min(), phut.max() + 1)).ffill()

    gs = g.sell.unstack(fill_value=0.0)
    gb = g.buy.unstack(fill_value=0.0)
    gs = gs.reindex(mm.index, fill_value=0.0)
    gb = gb.reindex(mm.index, fill_value=0.0)

    # quét sự kiện mỗi 5 phút
    sk = []
    idx = mm.index.values
    for k0 in range(1440 + 15, len(idx) - 15, 5):
        w = slice(k0 - 15, k0)
        lo, hi = mm["min"].iloc[w].min(), mm["max"].iloc[w].max()
        sau_lo, sau_hi = mm["min"].iloc[k0:k0 + 15].min(), mm["max"].iloc[k0:k0 + 15].max()
        for phia in ("long", "short"):
            if phia == "long":
                P = np.floor(lo / DAI) * DAI
                cot = [c for c in gs.columns if P <= c <= P + DAI]
                v = gs.iloc[w][cot].values.sum() if cot else 0.0
                nen = nen_sell.iloc[k0]
                giu = sau_lo >= lo - DAI
                cuc = min(lo, sau_lo)
            else:
                P = np.floor(hi / DAI) * DAI + DAI
                cot = [c for c in gb.columns if P - 2 * DAI <= c <= P]
                v = gb.iloc[w][cot].values.sum() if cot else 0.0
                nen = nen_buy.iloc[k0]
                giu = sau_hi <= hi + DAI
                cuc = max(hi, sau_hi)
            if not giu or pd.isna(nen) or nen <= 0:
                continue
            sk.append({"m": int(idx[k0 + 14]), "phia": phia, "P": lo if phia == "long" else hi,
                       "cuc": cuc, "ty": v / nen, "btc": v})
    sk = pd.DataFrame(sk)
    p("số cửa sổ có đáy/đỉnh giữ được:", len(sk))

    t0 = pd.Timestamp(int(idx[0]) * 60000, unit="ms")
    t1 = pd.Timestamp(int(idx[-1]) * 60000, unit="ms") + pd.Timedelta(hours=14)
    b5 = lay_nen("5m", t0, t1)
    tr = pd.concat([b5.h - b5.l, (b5.h - b5.c.shift()).abs(), (b5.l - b5.c.shift()).abs()], axis=1).max(axis=1)
    b5["atr"] = tr.rolling(14).mean().shift(1)

    def vao_lenh(t_sk, phia, P, cuc0):
        s = 1 if phia == "long" else -1
        ii = b5.index[b5.t >= t_sk]
        if len(ii) == 0:
            return None
        cuc = cuc0
        for j in range(ii[0], len(b5)):
            b = b5.iloc[j]
            if b.t > t_sk + pd.Timedelta(hours=2):
                return None
            cuc = min(cuc, b.l) if phia == "long" else max(cuc, b.h)
            a = b.atr
            if pd.isna(a):
                continue
            if (b.c - (P + s * HS * a)) * s >= 0:
                sl = cuc - s * HS * a
                r1, r2 = ket_qua(b5, j, phia, b.c, sl)
                return {"t_vao": b.t, "vao": b.c, "sl": sl, "r1": r1, "r2": r2}
        return None

    def tom(rows, nhan):
        r = pd.DataFrame(rows)
        if r.empty:
            p(f"{nhan:34} n=0")
            return
        out = []
        for R in (1, 2):
            w = r[f"r{R}"].dropna().astype(int).values
            s = mx = 0
            for x in w:
                s = 0 if x else s + 1
                mx = max(mx, s)
            wr = w.mean() if len(w) else float("nan")
            out.append(f"{R}R: n={len(w)} thắng {wr*100:.0f}% EV {wr*R-(1-wr):+.2f}R chuỗi thua {mx}")
        p(f"{nhan:34} " + " | ".join(out))

    p("\n=== PHẦN A: mọi sự kiện hấp thụ (≈3 tuần), vào khi bứt 1,15 ATR ===")
    p("(K = lượng khớp dồn vào dải đáy/đỉnh trong 15p so với trung vị tổng 15p của 24h trước)")
    tat_ca = []
    for K in (0, 0.5, 1, 2, 3):
        d = sk[sk.ty >= K].sort_values("m")
        rows, cuoi = [], {}
        for _, x in d.iterrows():
            t_sk = pd.Timestamp(x.m * 60000, unit="ms")
            if x.phia in cuoi and t_sk < cuoi[x.phia]:
                continue  # 1 lệnh mỗi phía, không chồng lệnh
            v = vao_lenh(t_sk + pd.Timedelta(minutes=1), x.phia, x.P, x.cuc)
            if v:
                v.update({"phia": x.phia, "ty": x.ty, "t_sk": t_sk, "K": K})
                rows.append(v)
                cuoi[x.phia] = v["t_vao"] + pd.Timedelta(hours=12)
        tom(rows, f"K≥{K} (tất cả)")
        tom([r for r in rows if r["phia"] == "long"], f"   K≥{K} long")
        tom([r for r in rows if r["phia"] == "short"], f"   K≥{K} short")
        tat_ca += rows
    pd.DataFrame(tat_ca).to_csv(os.path.join(DIR, "phan_tich_bang.csv"), index=False)

    p("\n=== PHẦN B: lần chạm cụm heatmap có / không có hấp thụ gần cụm (±0,3%, −30p…+2h) ===")
    c = pd.read_csv(os.path.join(DIR, "nhat_ky_cham_cum.csv"))
    c["t"] = pd.to_datetime(c.cham_luc_vn + " 2026", format="%H:%M %d/%m %Y") - VN
    a = pd.read_csv(os.path.join(DIR, "phan_tich_xac_nhan.csv"))
    a = a[a["b1.15_vao"].notna()]
    for K in (1, 2, 3):
        co, khong = [], []
        for _, x in a.iterrows():
            t = pd.to_datetime(x.t + " 2026", format="%H:%M %d/%m %Y") - VN
            mlo, mhi = int((t - pd.Timedelta(minutes=30)).value // 60_000_000_000), int((t + pd.Timedelta(hours=2)).value // 60_000_000_000)
            d = sk[(sk.phia == x.phia) & (sk.m >= mlo) & (sk.m <= mhi) & (sk.ty >= K)
                   & ((sk.P - x.cum).abs() / x.cum <= 0.003)]
            (co if len(d) else khong).append({"r1": x["b1.15_1R"], "r2": x["b1.15_2R"]})
        tom(co, f"K≥{K} CÓ hấp thụ")
        tom(khong, f"K≥{K} KHÔNG hấp thụ")
    ghi()


def ghi():
    with open(os.path.join(DIR, "phan_tich_bang.txt"), "w") as f:
        f.write("\n".join(log) + "\n")


if __name__ == "__main__":
    main()
