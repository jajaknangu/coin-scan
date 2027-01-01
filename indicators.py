"""기술적 지표. 모든 값은 그날 종가까지의 정보만 쓴다(과거 방향 롤링만 사용)."""
import numpy as np
import pandas as pd


def rsi(c, n=14):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    out = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    out[(dn == 0) & (up > 0)] = 100.0     # 하락이 한 번도 없으면 100
    out[(dn == 0) & (up == 0)] = 50.0     # 변동 없음
    return out


def atr(df, n=14):
    pc = df["close"].shift()
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def add_indicators(df, ma_periods):
    df = df.copy()
    c = df["close"]
    for p in ma_periods:
        df[f"ma{p}"] = c.rolling(p).mean()
    df["rsi"] = rsi(c)
    e12, e26 = c.ewm(span=12, adjust=False).mean(), c.ewm(span=26, adjust=False).mean()
    df["macd"] = e12 - e26
    df["macd_sig"] = df["macd"].ewm(span=9, adjust=False).mean()
    df["macd_hist"] = df["macd"] - df["macd_sig"]
    m20, s20 = c.rolling(20).mean(), c.rolling(20).std()
    df["bb_up"], df["bb_dn"] = m20 + 2 * s20, m20 - 2 * s20
    df["bb_pos"] = (c - df["bb_dn"]) / (df["bb_up"] - df["bb_dn"])
    df["atr"] = atr(df)
    df["atr_pct"] = df["atr"] / c
    df["vol_ratio"] = df["volume"] / df["volume"].rolling(20).mean()
    df["ret1"] = c.pct_change()
    df["ret5"] = c.pct_change(5)
    df["ret20"] = c.pct_change(20)
    df["hi60"] = df["high"].rolling(60).max()
    df["lo60"] = df["low"].rolling(60).min()
    # 정배열 점수: 짧은 이평이 긴 이평 위에 있는 쌍의 비율(0~1)
    mas = [f"ma{p}" for p in sorted(ma_periods)]
    pairs = [(a, b) for i, a in enumerate(mas) for b in mas[i + 1:]]
    df["ma_align"] = sum((df[a] > df[b]).astype(float) for a, b in pairs) / len(pairs)
    return df


FEATURES = ["rsi", "macd_hist", "bb_pos", "atr_pct", "vol_ratio", "ret1", "ret5", "ret20", "ma_align",
            "dist_ma20", "dist_ma60", "dist_hi60", "dist_lo60"]


def add_features(df):
    df = df.copy()
    c = df["close"]
    df["dist_ma20"] = c / df["ma20"] - 1
    df["dist_ma60"] = c / df["ma60"] - 1
    df["dist_hi60"] = c / df["hi60"] - 1
    df["dist_lo60"] = c / df["lo60"] - 1
    df["macd_hist"] = df["macd_hist"] / c  # 가격 수준 영향 제거
    return df.replace([np.inf, -np.inf], np.nan)


def swing_levels(df, look=120, k=5):
    """최근 look일 안의 스윙 고점·저점(좌우 k일보다 높/낮은 봉)."""
    d = df.tail(look)
    h, l = d["high"].values, d["low"].values
    highs = [h[i] for i in range(k, len(d) - k) if h[i] == h[i - k:i + k + 1].max()]
    lows = [l[i] for i in range(k, len(d) - k) if l[i] == l[i - k:i + k + 1].min()]
    return highs, lows


def fibonacci(df, look=120):
    d = df.tail(look)
    hi, lo = d["high"].max(), d["low"].min()
    up = d["high"].idxmax() > d["low"].idxmin()  # 저점 뒤 고점이면 상승 파동의 되돌림
    lv = {}
    for r in (0.236, 0.382, 0.5, 0.618, 0.786):
        lv[r] = hi - (hi - lo) * r if up else lo + (hi - lo) * r
    return {"hi": hi, "lo": lo, "up": bool(up), "levels": lv}
