"""Phân tích 1 lần: Ngày + 4H cùng hướng (T1 sóng nhỏ), 1H đang hồi ngược → tìm điểm vào khi hồi xong.
  E15   : T1 15m đổi lại hướng chính → vào lúc đóng nến 15m
  EVUNG : trong lúc hồi, chạm vùng bò/gấu nhỏ (phan_tich_bogau.csv) + bứt 1,15 ATR 5m
  E15V  : trong lúc hồi đã chạm vùng, rồi T1 15m đổi lại hướng chính
SL: (a) ngoài cực trị đoạn hồi 0,05%  (b) cực trị đoạn hồi ∓ 1,15 ATR(5m). TP 1R/2R, theo dõi 48h.
Mỗi phía 1 lệnh trong 12h. Cũng thử bản chỉ cần 4H (bỏ Ngày)."""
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

def main():
    d = pd.read_csv(os.path.join(DIR, "phan_tich_bogau.csv"), parse_dates=["t_cham", "t_vao"])
    bat_dau = d.t_cham.min()
    b5 = pb.nen_binance(bat_dau - pd.Timedelta(days=150), pd.Timestamp.utcnow().tz_localize(None).floor("5min"))
    tr = pd.concat([b5.h - b5.l, (b5.h - b5.c.shift()).abs(), (b5.l - b5.c.shift()).abs()], axis=1).max(axis=1)
    b5["atr"] = tr.rolling(14).mean().shift(1)
    T, L5, H5, A = b5.t.values, b5.l.values, b5.h.values, b5.atr.values
    st = {}
    for k, rule in (("15m", "15min"), ("1h", "1h"), ("4h", "4h"), ("D", "1D")):
        b = pb.gop(b5, rule)
        g = []
        t1_song.cau_truc([{"h": x.h, "l": x.l, "c": x.c} for x in b.itertuples()], g)
        st[k] = (b, (b.t + pd.Timedelta(rule)).values, np.array([x[0] for x in g]))
    def s_at(k, t):
        _, dong, s = st[k]
        j = np.searchsorted(dong, np.datetime64(t), side="right") - 1
        return s[j] if j >= 0 else 0
    def bat_dau_hoi(t, huong):
        """thời điểm 1H bắt đầu hồi (đổi sang -huong) gần nhất trước t"""
        b, dong, s = st["1h"]
        j = np.searchsorted(dong, np.datetime64(t), side="right") - 1
        k = j
        while k > 0 and s[k - 1] == -huong:
            k -= 1
        return pd.Timestamp(b.t.iloc[k]) if j >= 0 else None

    def lenh(t_vao, vao, phia, t_hoi, ten):
        s = 1 if phia == "long" else -1
        j0 = np.searchsorted(T, np.datetime64(t_hoi))
        j1 = np.searchsorted(T, np.datetime64(t_vao))
        if j1 >= len(b5) or j1 <= j0:
            return None
        cuc = L5[j0:j1].min() if s == 1 else H5[j0:j1].max()
        a = A[j1 - 1]
        r = {"t_vao": t_vao, "phia": phia, "loai": ten}
        for tsl, sl in (("a", cuc * (1 - 0.0005 * s)), ("b", cuc - s * HS * a)):
            if (vao - sl) * s <= 0:
                r[tsl + "1"] = r[tsl + "2"] = None
                continue
            r1, r2 = pb.ket_qua(b5, j1 - 1, phia, vao, sl, gio=48)
            r[tsl + "1"], r[tsl + "2"], r[tsl + "_sl"] = r1, r2, abs(vao - sl) / vao * 100
        return r

    KQ = []
    for can_ngay in (True, False):
        nhan = "Ngày+4H" if can_ngay else "chỉ 4H"
        b15, dong15, s15 = st["15m"]
        ban = {}
        for i in range(1, len(b15)):
            t = pd.Timestamp(dong15[i])
            if t < bat_dau:
                continue
            huong = s15[i]
            if huong == 0 or s15[i - 1] != -huong:
                continue
            h4 = s_at("4h", t)
            if h4 != huong or (can_ngay and s_at("D", t) != huong):
                continue
            if s_at("1h", t) != -huong:
                continue  # 1H vẫn đang hồi ngược, 15m vừa quay lại
            phia = "long" if huong == 1 else "short"
            t_hoi = bat_dau_hoi(t, huong)
            if t_hoi is None:
                continue
            co_vung = ((d.phia == phia) & (d.t_cham >= t_hoi) & (d.t_cham <= t)).any()
            for ten, ok in (("E15", True), ("E15V", co_vung)):
                if not ok or t < ban.get((ten, phia), pd.Timestamp(0)):
                    continue
                r = lenh(t, b15.c.iloc[i], phia, t_hoi, ten)
                if r:
                    r["nhom"] = nhan; KQ.append(r); ban[(ten, phia)] = t + pd.Timedelta(hours=12)
        # EVUNG
        ban = {}
        for _, x in d[d.t_vao.notna()].sort_values("t_vao").iterrows():
            huong = 1 if x.phia == "long" else -1
            if s_at("4h", x.t_cham) != huong or (can_ngay and s_at("D", x.t_cham) != huong):
                continue
            if s_at("1h", x.t_cham) != -huong:
                continue
            if x.t_vao < ban.get(x.phia, pd.Timestamp(0)):
                continue
            r = {"t_vao": x.t_vao, "phia": x.phia, "loai": "EVUNG", "nhom": nhan,
                 "a1": x.r1, "a2": x.r2, "a_sl": x.sl_pct, "b1": x.r1, "b2": x.r2, "b_sl": x.sl_pct}
            KQ.append(r); ban[x.phia] = x.t_vao + pd.Timedelta(hours=12)
    K = pd.DataFrame(KQ)
    K.to_csv(os.path.join(DIR, "phan_tich_hoi.csv"), index=False)

    def tom(df, nhan, sl="a"):
        if len(df) == 0:
            p(f"{nhan:40} n=0"); return
        out = []
        for R in (1, 2):
            w = df[f"{sl}{R}"].dropna().astype(int).values
            s_ = mx = 0
            for v in w:
                s_ = 0 if v else s_ + 1; mx = max(mx, s_)
            wr = w.mean() if len(w) else float("nan")
            out.append(f"{R}R: n={len(w)} thắng {wr*100:.0f}% EV {wr*R-(1-wr):+.2f}R chuỗi thua {mx}")
        p(f"{nhan:40} SL {df[sl+'_sl'].median():.2f}% | " + " | ".join(out))

    ten = {"E15": "15m quay lại xu hướng", "EVUNG": "chạm vùng + bứt 1,15 ATR", "E15V": "chạm vùng + 15m quay lại"}
    for nhom in ("Ngày+4H", "chỉ 4H"):
        p(f"\n===== Xu hướng {nhom} cùng hướng, 1H đang hồi =====")
        for loai in ("E15", "EVUNG", "E15V"):
            X = K[(K.nhom == nhom) & (K.loai == loai)]
            tom(X, f"{ten[loai]} (SL đáy/đỉnh hồi)", "a")
            if loai != "EVUNG":
                tom(X, f"{ten[loai]} (SL hồi ∓1,15 ATR)", "b")
    p("\n===== Từng tháng (Ngày+4H) =====")
    K["thang"] = pd.to_datetime(K.t_vao).dt.strftime("%Y-%m")
    for loai in ("E15", "EVUNG", "E15V"):
        p(f"-- {ten[loai]}")
        for m, g in K[(K.nhom == "Ngày+4H") & (K.loai == loai)].groupby("thang"):
            tom(g, "   " + m)
    with open(os.path.join(DIR, "phan_tich_hoi.txt"), "w") as f:
        f.write("\n".join(log) + "\n")

if __name__ == "__main__":
    main()
