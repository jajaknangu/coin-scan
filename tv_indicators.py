"""트레이딩뷰 인기 커뮤니티 지표를 공개된 개념(공식)으로 다시 구현한 것. 원본 Pine 코드는 복제하지 않았다.
- Squeeze Momentum (LazyBear 개념, 약 12만 부스트): 볼린저밴드가 켈트너채널 안 = 스퀴즈, 선형회귀 모멘텀 방향
- SuperTrend (KivancOzbilgic 등, 약 8.7만 부스트): ATR 기반 추세 추종선
- UT Bot (QuantNomad 개념): ATR 트레일링 스톱 돌파
- WaveTrend (LazyBear 개념): EMA 기반 모멘텀 오실레이터
- 시장구조 돌파(BOS, Smart Money Concepts·EmreKb 계열의 공개 개념): 확정된 스윙 고점 돌파 — 리페인팅 방지를 위해 k봉 뒤에 확정
모든 값은 그날 종가까지의 정보만 쓴다.
"""
import numpy as np
import pandas as pd


def _atr(df, n):
    pc = df["close"].shift()
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def squeeze(df, n=20, bb_mult=2.0, kc_mult=1.5):
    c = df["close"]
    m, s = c.rolling(n).mean(), c.rolling(n).std()
    rng = _atr(df, n)
    sqz_on = ((m - bb_mult * s) > (m - kc_mult * rng)) & ((m + bb_mult * s) < (m + kc_mult * rng))
    mid = ((df["high"].rolling(n).max() + df["low"].rolling(n).min()) / 2 + m) / 2
    x = np.arange(n)

    def linreg_last(y):
        b, a = np.polyfit(x, y, 1)
        return a + b * (n - 1)
    mom = (c - mid).rolling(n).apply(linreg_last, raw=True)
    return sqz_on.astype(float), mom / c


def supertrend(df, n=10, mult=3.0):
    hl2 = (df["high"] + df["low"]) / 2
    a = _atr(df, n)
    up, dn = (hl2 - mult * a).values, (hl2 + mult * a).values
    c = df["close"].values
    fu, fd = up.copy(), dn.copy()
    trend = np.ones(len(df))
    for i in range(1, len(df)):
        fu[i] = max(up[i], fu[i - 1]) if c[i - 1] > fu[i - 1] else up[i]
        fd[i] = min(dn[i], fd[i - 1]) if c[i - 1] < fd[i - 1] else dn[i]
        if trend[i - 1] == -1 and c[i] > fd[i - 1]: trend[i] = 1
        elif trend[i - 1] == 1 and c[i] < fu[i - 1]: trend[i] = -1
        else: trend[i] = trend[i - 1]
    trend[:n] = np.nan
    line = np.where(trend == 1, fu, fd)
    return pd.Series(trend, index=df.index), pd.Series(line, index=df.index)


def ut_bot(df, key=1.0, n=10):
    a = (key * _atr(df, n)).values
    c = df["close"].values
    stop = np.zeros(len(df)); pos = np.zeros(len(df))
    for i in range(1, len(df)):
        p = stop[i - 1]
        if c[i] > p and c[i - 1] > p: stop[i] = max(p, c[i] - a[i])
        elif c[i] < p and c[i - 1] < p: stop[i] = min(p, c[i] + a[i])
        elif c[i] > p: stop[i] = c[i] - a[i]
        else: stop[i] = c[i] + a[i]
        pos[i] = 1 if c[i] > stop[i] else -1
    pos[:n] = np.nan
    return pd.Series(pos, index=df.index)


def wavetrend(df, n1=10, n2=21):
    ap = (df["high"] + df["low"] + df["close"]) / 3
    esa = ap.ewm(span=n1, adjust=False).mean()
    d = (ap - esa).abs().ewm(span=n1, adjust=False).mean()
    ci = (ap - esa) / (0.015 * d.replace(0, np.nan))
    wt1 = ci.ewm(span=n2, adjust=False).mean()
    wt2 = wt1.rolling(4).mean()
    return wt1, wt2


def structure_break(df, k=5):
    """확정된 스윙 고점/저점: i번째 봉이 좌우 k봉보다 높/낮으면 스윙. i+k 시점에야 알 수 있으므로 k봉 늦게 반영."""
    h, l, c = df["high"].values, df["low"].values, df["close"].values
    last_hi, last_lo = np.nan, np.nan
    bos = np.zeros(len(df)); state = 0
    for t in range(len(df)):
        i = t - k  # t 시점에 확정되는 후보
        if i - k >= 0:
            if h[i] == h[i - k:i + k + 1].max(): last_hi = h[i]
            if l[i] == l[i - k:i + k + 1].min(): last_lo = l[i]
        if not np.isnan(last_hi) and c[t] > last_hi: state = 1
        elif not np.isnan(last_lo) and c[t] < last_lo: state = -1
        bos[t] = state
    return pd.Series(bos, index=df.index)


TV_FEATURES = ["sqz_on", "sqz_mom", "st_trend", "ut_pos", "wt1", "wt_diff", "bos"]


def add_tv(df):
    df = df.copy()
    df["sqz_on"], df["sqz_mom"] = squeeze(df)
    df["st_trend"], df["st_line"] = supertrend(df)
    df["ut_pos"] = ut_bot(df)
    df["wt1"], df["wt2"] = wavetrend(df)
    df["wt_diff"] = df["wt1"] - df["wt2"]
    df["bos"] = structure_break(df)
    return df


def tv_strategies(df):
    """트레이딩뷰 인기 지표의 대표 사용법을 롱 전용 규칙으로. t일 종가 신호 → t+1 시가 체결(백테스트)."""
    out = {}
    out["TV-슈퍼트렌드"] = (df["st_trend"] == 1).astype(float).values
    out["TV-UT봇"] = (df["ut_pos"] == 1).astype(float).values
    # 스퀴즈: 스퀴즈가 풀린 뒤 모멘텀 양수면 진입, 모멘텀 음전환 시 청산
    pos, cur = [], 0
    for on_prev, on, m in zip(df["sqz_on"].shift().fillna(0), df["sqz_on"].fillna(0), df["sqz_mom"].fillna(0)):
        if cur == 0 and on_prev == 1 and on == 0 and m > 0: cur = 1
        elif cur == 1 and m < 0: cur = 0
        pos.append(cur)
    out["TV-스퀴즈"] = np.array(pos, float)
    # 구조 돌파 + 웨이브트렌드 상향 시 보유
    out["TV-구조돌파"] = ((df["bos"] == 1) & (df["wt_diff"] > 0)).astype(float).values
    return out
