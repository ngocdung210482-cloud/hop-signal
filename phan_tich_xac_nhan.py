"""
Phân tích 1 lần (tổng kết 5/12): so các cách xác nhận vào lệnh sau mỗi lần chạm cụm
trong nhat_ky_cham_cum.csv, dùng nến 5m + 1m OKX (BTC-USDT-SWAP).
  a) Nến đảo chiều 5m (engulfing / pin bar) tại vùng
  b) Bứt khỏi cụm ≥ k·ATR(14,5m), k = 1.0 / 1.15 / 1.5  (Scott Pulcini) — SL = cực trị sự kiện ∓ k·ATR
  c) BARC: bứt ≥1 ATR → quay lại cụm → nến 5m đóng thuận + EMA20 cùng chiều — SL như b (k=1.15)
  d) Hộp 1 phút đi ngang (15 nến 1m, biên ≤0,15%, không tạo đáy/đỉnh mới) → phá hộp — SL ngoài hộp
Mỗi cách: phải kích hoạt trong 2 giờ sau khi chạm; theo dõi 12 giờ; TP = 1R và 2R;
cùng nến chạm cả TP và SL → tính thua. Ghi phan_tich_xac_nhan.txt.
"""
import datetime as dt
import os
import time

import pandas as pd
import requests

DIR = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0"}
VN = dt.timedelta(hours=7)


def lay_nen(bar, tu, den):
    out, after = [], int(den.timestamp() * 1000)
    while True:
        r = requests.get("https://www.okx.com/api/v5/market/history-candles",
                         params={"instId": "BTC-USDT-SWAP", "bar": bar, "after": after, "limit": 100},
                         headers=UA, timeout=20)
        d = r.json().get("data", [])
        if not d:
            break
        for k in d:
            out.append({"t": pd.Timestamp(int(k[0]), unit="ms"), "o": float(k[1]), "h": float(k[2]),
                        "l": float(k[3]), "c": float(k[4])})
        after = int(d[-1][0])
        if pd.Timestamp(after, unit="ms") < tu:
            break
        time.sleep(0.12)
    df = pd.DataFrame(out).drop_duplicates("t").sort_values("t").reset_index(drop=True)
    return df[df.t >= tu].reset_index(drop=True)


def ket_qua(bars, i0, phia, vao, sl, gio=12):
    """Trả về (kết quả 1R, kết quả 2R): 1 thắng, 0 thua, None chưa ngã ngũ."""
    rr = abs(vao - sl)
    out = []
    for R in (1, 2):
        tp = vao + R * rr if phia == "long" else vao - R * rr
        res = None
        han = bars.t.iloc[i0] + pd.Timedelta(hours=gio)
        for j in range(i0 + 1, len(bars)):
            b = bars.iloc[j]
            if b.t > han:
                break
            cham_sl = b.l <= sl if phia == "long" else b.h >= sl
            cham_tp = b.h >= tp if phia == "long" else b.l <= tp
            if cham_sl:
                res = 0
                break
            if cham_tp:
                res = 1
                break
        out.append(res)
    return out


def main():
    c = pd.read_csv(os.path.join(DIR, "nhat_ky_cham_cum.csv"))
    c["t"] = pd.to_datetime(c.cham_luc_vn + " 2026", format="%H:%M %d/%m %Y") - VN
    c = c.sort_values("t").reset_index(drop=True)
    tu, den = c.t.min() - pd.Timedelta(hours=3), c.t.max() + pd.Timedelta(hours=14)
    b5 = lay_nen("5m", tu, den)
    b1 = lay_nen("1m", tu, den)
    tr = pd.concat([b5.h - b5.l, (b5.h - b5.c.shift()).abs(), (b5.l - b5.c.shift()).abs()], axis=1).max(axis=1)
    b5["atr"] = tr.rolling(14).mean().shift(1)
    b5["ema"] = b5.c.ewm(span=20).mean()

    rows = []
    for _, x in c.iterrows():
        phia, L, t0 = x.phia, float(x.cum), x.t
        s = 1 if phia == "long" else -1
        idx = b5.index[b5.t >= t0]
        if len(idx) == 0:
            continue
        i0 = idx[0]
        het = t0 + pd.Timedelta(hours=2)
        r = {"t": x.cham_luc_vn, "phia": phia, "cum": L, "phien": x.phien, "thuan": x.thuan_nguoc,
             "kl_db": x.get("kl_dot_bien_so_4h_truoc"), "sao": x.get("so_sao")}
        # a) nến đảo chiều
        cuc = None
        for j in range(i0, len(b5)):
            b = b5.iloc[j]
            if b.t > het:
                break
            cuc = b.l if cuc is None else (min(cuc, b.l) if phia == "long" else max(cuc, b.h))
            if phia == "short" and j == i0:
                cuc = b.h
            p = b5.iloc[j - 1]
            than = abs(b.c - b.o)
            if phia == "long":
                eng = b.c > b.o and p.c < p.o and b.c >= p.o and b.o <= p.c
                pin = (min(b.o, b.c) - b.l) >= 2 * max(than, 1) and b.c >= (b.h + b.l) / 2
                gan = b.l <= L * 1.003
            else:
                eng = b.c < b.o and p.c > p.o and b.c <= p.o and b.o >= p.c
                pin = (b.h - max(b.o, b.c)) >= 2 * max(than, 1) and b.c <= (b.h + b.l) / 2
                gan = b.h >= L * 0.997
            if (eng or pin) and gan:
                sl = cuc * (1 - 0.001 * s)
                if (b.c - sl) * s > 0:
                    r["a_vao"], r["a_sl"] = b.c, sl
                    r["a_1R"], r["a_2R"] = ket_qua(b5, j, phia, b.c, sl)
                break
        # b) bứt k·ATR
        for k in (1.0, 1.15, 1.5):
            cuc = None
            for j in range(i0, len(b5)):
                b = b5.iloc[j]
                if b.t > het:
                    break
                cuc = (b.l if phia == "long" else b.h) if cuc is None else (min(cuc, b.l) if phia == "long" else max(cuc, b.h))
                a = b.atr
                if pd.isna(a):
                    continue
                if (b.c - (L + s * k * a)) * s >= 0 and j > i0:
                    sl = cuc - s * k * a
                    r[f"b{k}_vao"], r[f"b{k}_sl"] = b.c, sl
                    r[f"b{k}_1R"], r[f"b{k}_2R"] = ket_qua(b5, j, phia, b.c, sl)
                    break
        # c) BARC
        buoc, cuc = 0, None
        for j in range(i0, len(b5)):
            b = b5.iloc[j]
            if b.t > t0 + pd.Timedelta(hours=4):
                break
            cuc = (b.l if phia == "long" else b.h) if cuc is None else (min(cuc, b.l) if phia == "long" else max(cuc, b.h))
            a = b.atr
            if pd.isna(a):
                continue
            if buoc == 0 and (b.c - (L + s * a)) * s >= 0 and j > i0:
                buoc, cuc_su_kien, atr_sk = 1, cuc, a
            elif buoc == 1 and ((b.l <= L + 0.25 * a) if phia == "long" else (b.h >= L - 0.25 * a)):
                buoc = 2
            elif buoc == 2:
                if (b.l < cuc_su_kien) if phia == "long" else (b.h > cuc_su_kien):
                    break
                if (b.c - b.o) * s > 0 and (b.c - b.ema) * s > 0:
                    sl = cuc_su_kien - s * 1.15 * atr_sk
                    r["c_vao"], r["c_sl"] = b.c, sl
                    r["c_1R"], r["c_2R"] = ket_qua(b5, j, phia, b.c, sl)
                    break
        # d) hộp 1 phút
        idx1 = b1.index[b1.t >= t0]
        if len(idx1):
            k0 = idx1[0]
            cuc = None
            hop = None
            for j in range(k0, len(b1)):
                b = b1.iloc[j]
                if b.t > het:
                    break
                cuc = (b.l if phia == "long" else b.h) if cuc is None else (min(cuc, b.l) if phia == "long" else max(cuc, b.h))
                if hop is None and j - k0 >= 15:
                    w = b1.iloc[j - 15:j]
                    hi, lo = w.h.max(), w.l.min()
                    ko_moi = (lo > cuc) if phia == "long" else (hi < cuc)
                    if (hi - lo) / lo <= 0.0015 and (ko_moi or (lo == cuc if phia == "long" else hi == cuc)):
                        hop = (hi, lo)
                if hop and ((b.c > hop[0]) if phia == "long" else (b.c < hop[1])):
                    sl = hop[1] * 0.9995 if phia == "long" else hop[0] * 1.0005
                    j5 = b5.index[b5.t <= b.t][-1]
                    r["d_vao"], r["d_sl"] = b.c, sl
                    r["d_1R"], r["d_2R"] = ket_qua(b1, j, phia, b.c, sl, gio=12)
                    break
                if hop and ((b.l < hop[1]) if phia == "long" else (b.h > hop[0])):
                    hop = None
        rows.append(r)

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(DIR, "phan_tich_xac_nhan.csv"), index=False)

    def tom(df, p):
        if f"{p}_1R" not in df:
            return f"{p}: không có lệnh"
        out = []
        sub = df[df[f"{p}_vao"].notna()]
        for R in (1, 2):
            w = sub[f"{p}_{R}R"].dropna().astype(int).values
            s = m = 0
            for v in w:
                s = 0 if v else s + 1
                m = max(m, s)
            wr = w.mean() if len(w) else float("nan")
            out.append(f"{R}R: n={len(w)} thắng {wr*100:.0f}% EV {wr*R-(1-wr):+.2f}R chuỗi thua {m}")
        cach = ((sub[f"{p}_vao"] - sub.cum).abs() / sub.cum * 100).median()
        slp = ((sub[f"{p}_vao"] - sub[f"{p}_sl"]).abs() / sub[f"{p}_vao"] * 100).median()
        return (f"{p}: kích hoạt {len(sub)}/{len(df)} lần · vào cách cụm {cach:.2f}% · SL {slp:.2f}% | "
                + " | ".join(out))

    ten = {"a": "a) Nến đảo chiều 5m", "b1.0": "b) Bứt 1,0 ATR", "b1.15": "b) Bứt 1,15 ATR",
           "b1.5": "b) Bứt 1,5 ATR", "c": "c) BARC", "d": "d) Hộp 1 phút"}
    lines = [f"Số lần chạm cụm: {len(df)} (từ {df.t.iloc[0]} đến {df.t.iloc[-1]})", ""]
    for nhom, sub in [("TẤT CẢ", df), ("Bỏ ngày sập 3/12", df[~df.t.str.endswith("03/12")]),
                      ("Phiên Mỹ", df[df.phien == "Mỹ"]), ("Khối lượng bình thường (<2×)", df[df.kl_db < 2])]:
        lines.append(f"== {nhom} ({len(sub)} lần chạm) ==")
        for p in ["a", "b1.0", "b1.15", "b1.5", "c", "d"]:
            lines.append(ten[p] + " — " + tom(sub, p).split(": ", 1)[1])
        lines.append("")
    open(os.path.join(DIR, "phan_tich_xac_nhan.txt"), "w", encoding="utf-8").write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
