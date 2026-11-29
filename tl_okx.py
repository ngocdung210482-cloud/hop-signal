"""
Thanh lý THẬT từng lệnh trên OKX (BTC-USDT-SWAP và BTC-USD-SWAP), lưu theo phút để cộng
chính xác số tiền bị thanh lý trong từng đợt quét / lần chạm cụm.
Chỉ là phần của OKX (~6–7% thị trường) → dùng để so tương đối; quy đổi toàn thị trường
bằng số 1h/4h mọi sàn trong nhat_ky_thanh_ly_thuc.csv.
state["tl_okx"] = {"ph": {phút_ms: [long_usd, short_usd]}, "da": {khóa_lệnh: ts}}
"""
import datetime as dt

URL = "https://www.okx.com/api/v5/public/liquidation-orders"
HOP_DONG = {"BTC-USDT": ("usdt", 0.01), "BTC-USD": ("usd", 100.0)}   # giá trị 1 hợp đồng
GIU = 48 * 3600 * 1000


def _ms(t):
    return int((t - dt.datetime(1970, 1, 1)).total_seconds() * 1000)


def cap_nhat(state, requests, headers, t_now):
    """Lấy các lệnh thanh lý mới nhất (tối đa 3 trang mỗi loại hợp đồng). Trả về số lệnh mới."""
    s = state.setdefault("tl_okx", {"ph": {}, "da": {}})
    ph, da = s["ph"], s["da"]
    moi = 0
    for uly, (kieu, ct) in HOP_DONG.items():
        after = None
        for _ in range(3):
            p = {"instType": "SWAP", "uly": uly, "state": "filled", "limit": 100}
            if after:
                p["after"] = after
            r = requests.get(URL, params=p, timeout=20, headers=headers)
            r.raise_for_status()
            ds = []
            for blk in r.json().get("data", []):
                ds += blk.get("details", [])
            if not ds:
                break
            cu = 0
            for x in ds:
                k = f"{uly}:{x.get('ts')}:{x.get('sz')}:{x.get('bkPx')}:{x.get('side')}"
                if k in da:
                    cu += 1
                    continue
                ts = int(x["ts"])
                da[k] = ts
                sz, px = float(x.get("sz") or 0), float(x.get("bkPx") or 0)
                usd = sz * ct * px if kieu == "usdt" else sz * ct
                pos = x.get("posSide")
                long_ = pos == "long" if pos in ("long", "short") else x.get("side") == "sell"
                phut = str(ts // 60000 * 60000)
                v = ph.setdefault(phut, [0.0, 0.0])
                v[0 if long_ else 1] += usd
                moi += 1
            if cu:                      # đã gặp lệnh cũ → không cần lật trang
                break
            after = min(int(x["ts"]) for x in ds)
    moc = _ms(t_now) - GIU
    for k in [k for k, v in ph.items() if int(k) < moc]:
        del ph[k]
    for k in [k for k, v in da.items() if v < moc]:
        del da[k]
    return moi


def tong(state, t_tu, t_den):
    """(long_usd, short_usd) bị thanh lý trên OKX trong khoảng [t_tu, t_den]. None nếu chưa có dữ liệu."""
    ph = state.get("tl_okx", {}).get("ph")
    if not ph:
        return None
    a, b = _ms(t_tu), _ms(t_den)
    if min(int(k) for k in ph) > a:     # dữ liệu bắt đầu sau khoảng cần tính → thiếu
        return None
    lo = sh = 0.0
    for k, (l_, s_) in ph.items():
        if a <= int(k) <= b:
            lo += l_
            sh += s_
    return lo, sh


def hieu_chinh(state, csv_path, t_now):
    """Hệ số quy đổi OKX → toàn thị trường: so tổng thanh lý BTC 1h mọi sàn (CoinGlass, dòng mới nhất
    của nhat_ky_thanh_ly_thuc.csv) với tổng OKX trong đúng 1 giờ đó. Giữ trung vị 15 lần gần nhất."""
    import os
    if not os.path.exists(csv_path):
        return None
    with open(csv_path, encoding="utf-8") as f:
        dong = [x for x in f.read().splitlines() if x.strip()]
    if len(dong) < 2:
        return state.get("tl_hs")
    c = dong[-1].split(",")
    if c[0] == state.get("tl_hs_moc"):
        return state.get("tl_hs")
    state["tl_hs_moc"] = c[0]
    try:
        t_vn = dt.datetime.strptime(f"{c[0]} {t_now.year}", "%H:%M %d/%m %Y")
        t = t_vn - dt.timedelta(hours=7)
        cg = (float(c[2]) + float(c[3])) * 1e6
    except Exception:  # noqa
        return state.get("tl_hs")
    if t_now - t > dt.timedelta(hours=2):
        return state.get("tl_hs")
    kq = tong(state, t - dt.timedelta(hours=1), t)
    if not kq or sum(kq) < 200000 or cg < 1e6:        # quá ít thanh lý → hệ số không đáng tin
        return state.get("tl_hs")
    ds = state.setdefault("tl_hs_ds", [])
    ds.append(round(cg / sum(kq), 2))
    del ds[:-15]
    state["tl_hs"] = sorted(ds)[len(ds) // 2]
    return state["tl_hs"]
