"""전 종목 시세. 업비트 공개 API(키 없음), FinanceDataReader(국내 일봉), 야후(국내 1시간봉 → 4시간 묶음).
마감되지 않은 봉은 버린다."""
import time, datetime as dt
import numpy as np
import pandas as pd

UPBIT = "https://api.upbit.com/v1"
KST = dt.timezone(dt.timedelta(hours=9))
COLS = ["date", "open", "high", "low", "close", "volume", "value"]


def _get(url, params):
    import requests
    for i in range(5):
        time.sleep(0.11)                                   # 호출 제한 준수
        r = requests.get(url, params=params, timeout=10)
        if r.status_code == 429:
            time.sleep(1 + i); continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError("호출 제한(429) 반복")


def coin_list():
    """원화마켓 전체. 거래 유의 종목은 뺀다."""
    out = []
    for m in _get(f"{UPBIT}/market/all", {"isDetails": "true"}):
        if m["market"].startswith("KRW-") and not (m.get("market_event") or {}).get("warning"):
            out.append({"id": m["market"], "name": m.get("korean_name", ""), "market": "코인"})
    return out


def closed_coin(df, tf, now_utc=None):
    now_utc = now_utc or dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    span = {"1d": pd.Timedelta(days=1), "4h": pd.Timedelta(hours=4), "1h": pd.Timedelta(hours=1), "1w": pd.Timedelta(days=7)}[tf]
    return df[df["date"] + span <= now_utc].reset_index(drop=True)


def coin_candles(symbol, tf, bars=1000):
    url = f"{UPBIT}/candles/" + {"1d": "days", "4h": "minutes/240", "1h": "minutes/60", "1w": "weeks"}[tf]
    rows, to = [], None
    while len(rows) < bars:
        p = {"market": symbol, "count": 200}
        if to: p["to"] = to
        got = _get(url, p)
        if not got: break
        rows += got
        nxt = got[-1]["candle_date_time_utc"] + "Z"
        if nxt == to or len(got) < 200: break
        to = nxt
    df = pd.DataFrame([[r["candle_date_time_utc"], r["opening_price"], r["high_price"], r["low_price"],
                        r["trade_price"], r["candle_acc_trade_volume"], r["candle_acc_trade_price"]] for r in rows], columns=COLS)
    df["date"] = pd.to_datetime(df["date"])
    df = df.drop_duplicates("date").sort_values("date")
    return closed_coin(df, tf)


def stock_list(include_leverage=False):
    import FinanceDataReader as fdr
    out = []
    try:
        s = fdr.StockListing("KRX")
    except Exception:
        s = fdr.StockListing("KRX-DESC")
    for _, r in s.iterrows():
        name, mkt = str(r.get("Name", "")), str(r.get("Market", ""))
        if "KONEX" in mkt or "스팩" in name: continue
        amt = r.get("Amount", np.nan)
        if pd.notna(amt) and amt < 5e8: continue           # 거래가 거의 없는 종목은 받지 않는다
        out.append({"id": str(r["Code"]), "name": name, "market": "주식", "yf": ".KQ" if "KOSDAQ" in mkt else ".KS"})
    e = fdr.StockListing("ETF/KR")
    for _, r in e.iterrows():
        name = str(r.get("Name", ""))
        if not include_leverage and any(k in name for k in ("레버리지", "인버스", "2X", "2x")): continue
        out.append({"id": str(r.get("Symbol", r.get("Code"))), "name": name, "market": "ETF", "yf": ".KS"})
    return out


def closed_kr_daily(df, now=None):
    now = now or dt.datetime.now(KST)
    if now.time() < dt.time(15, 40):
        df = df[df["date"] < pd.Timestamp(now.date())]
    return df[(df["volume"] > 0) & (df["open"] > 0)].reset_index(drop=True)


def stock_daily(symbol, start):
    import FinanceDataReader as fdr
    d = fdr.DataReader(symbol, start)
    d = d.rename(columns=str.lower).reset_index()
    d = d.rename(columns={d.columns[0]: "date"})
    d["value"] = d["close"] * d["volume"]
    d["date"] = pd.to_datetime(d["date"])
    return closed_kr_daily(d[COLS].dropna())


def to_kr_4h(h, now=None):
    """1시간봉 → 09:00~13:00, 13:00~15:30 두 봉. h.index 는 한국시간."""
    now = (now or dt.datetime.now(KST)).replace(tzinfo=None)
    h = h.copy()
    idx = pd.DatetimeIndex(h.index)
    if idx.tz is not None: idx = idx.tz_convert("Asia/Seoul").tz_localize(None)
    h.index = idx
    key = idx.normalize() + pd.to_timedelta(np.where(idx.hour < 13, 9, 13), unit="h")
    g = h.groupby(key).agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    end = g.index + pd.to_timedelta(np.where(g.index.hour == 9, 4 * 60, 2 * 60 + 40), unit="m")
    g = g[(end <= now) & (g["volume"] > 0)]
    g["value"] = g["close"] * g["volume"]
    return g.rename_axis("date").reset_index()[COLS]


def align_close(h4, daily, tol=0.03):
    """13시 봉 종가를 그날의 일봉(공식) 종가로 맞춘다.
    야후 1시간봉에는 장 마감 동시호가가 빠지거나 다를 수 있다. 차이가 tol 보다 크면
    (분할·수정주가 등) 손대지 않는다."""
    official = dict(zip(pd.to_datetime(daily["date"]).dt.normalize(), daily["close"]))
    h4 = h4.copy()
    for c in ("open", "high", "low", "close", "value"):
        h4[c] = h4[c].astype(float)
    for i in h4.index[pd.to_datetime(h4["date"]).dt.hour == 13]:
        c = official.get(h4.at[i, "date"].normalize())
        if c is None or not c > 0 or abs(h4.at[i, "close"] / c - 1) > tol:
            continue
        h4.at[i, "close"] = c
        h4.at[i, "high"] = max(h4.at[i, "high"], c)
        h4.at[i, "low"] = min(h4.at[i, "low"], c)
        h4.at[i, "value"] = c * h4.at[i, "volume"]
    return h4


def stock_4h(symbol, suffix):
    import yfinance as yf
    t = yf.Ticker(symbol + suffix)
    kw = dict(interval="60m", auto_adjust=False)          # 일봉(네이버)처럼 배당 조정을 하지 않는다
    try:
        h = t.history(period="730d", **kw)
    except Exception:
        h = None
    if h is None or h.empty:                              # 730일 경계에서 거절되는 종목은 짧게 다시
        h = t.history(start=(dt.date.today() - dt.timedelta(days=700)).isoformat(), **kw)
    if h is None or h.empty:
        raise ValueError("1시간봉 없음")
    return to_kr_4h(h.rename(columns=str.lower))
