"""트레이딩뷰에서 널리 쓰이는 거래 아이디어를 5갈래 11개 규칙으로 정리(공개 개념을 직접 구현).
모든 규칙은 롱 전용 상태(1=보유, 0=관망)이고 그 봉의 종가까지 정보만 쓴다. 매개변수는 고정(종목별 최적화 안 함)."""
import numpy as np
import pandas as pd
from tv_indicators import add_tv, tv_strategies, _atr

CATS = ["추세", "돌파", "눌림목", "거래량", "변동성"]
IDEAS = {  # 이름: (갈래, 설명)
    "이평 정배열": ("추세", "EMA20>EMA60 이고 종가가 EMA20 위"),
    "슈퍼트렌드": ("추세", "ATR 추세선 위(10, 3)"),
    "MACD": ("추세", "MACD가 신호선 위이면서 0선 위"),
    "돈치안 돌파": ("돌파", "직전 20봉 고가 돌파 진입, 10봉 저가 이탈 청산"),
    "스퀴즈 돌파": ("돌파", "변동성 압축이 풀리며 상승 모멘텀"),
    "구조 돌파": ("돌파", "확정된 이전 고점 돌파 + 웨이브트렌드 상향"),
    "RSI 되돌림": ("눌림목", "EMA100 위에서 RSI 40 회복 진입, 70 도달 청산"),
    "20선 눌림": ("눌림목", "상승 흐름에서 EMA20 터치 후 회복, EMA60 이탈 청산"),
    "OBV 거래량": ("거래량", "거래량 1.5배 양봉 + OBV 상승, OBV 꺾이면 청산"),
    "UT봇": ("변동성", "ATR 추적 손절선 위"),
    "켈트너 돌파": ("변동성", "EMA20+1.5ATR 돌파 진입, EMA20 이탈 청산"),
}


def _hold(enter, leave):
    out = np.zeros(len(enter)); cur = 0
    for i, (e, x) in enumerate(zip(np.asarray(enter), np.asarray(leave))):
        if cur and x: cur = 0
        elif not cur and e and not x: cur = 1
        out[i] = cur
    return out


def trend_up(df):
    c = df["close"]
    e20, e60 = c.ewm(span=20, adjust=False).mean(), c.ewm(span=60, adjust=False).mean()
    return bool(len(c) >= 60 and e20.iloc[-1] > e60.iloc[-1] and c.iloc[-1] > e60.iloc[-1])


def signals(df, warm=100):
    df = df.reset_index(drop=True)
    c, h, l, v = df["close"], df["high"], df["low"], df["volume"]
    ema = lambda s, n: s.ewm(span=n, adjust=False).mean()
    e20, e60, e100 = ema(c, 20), ema(c, 60), ema(c, 100)
    atr = _atr(df, 14)
    tv = tv_strategies(add_tv(df))
    macd = ema(c, 12) - ema(c, 26)
    d = c.diff()
    up, dn = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean(), (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = (100 * up / (up + dn).replace(0, np.nan)).fillna(50)
    obv = (np.sign(d).fillna(0) * v).cumsum()
    obv_e = ema(obv, 20)
    out = {
        "이평 정배열": ((e20 > e60) & (c > e20)).astype(float).values,
        "슈퍼트렌드": tv["TV-슈퍼트렌드"],
        "MACD": ((macd > ema(macd, 9)) & (macd > 0)).astype(float).values,
        "돈치안 돌파": _hold(c > h.rolling(20).max().shift(), c < l.rolling(10).min().shift()),
        "스퀴즈 돌파": tv["TV-스퀴즈"],
        "구조 돌파": tv["TV-구조돌파"],
        "RSI 되돌림": _hold((c > e100) & (rsi > 40) & (rsi.shift() <= 40), (rsi > 70) | (c < e100 * 0.97)),
        "20선 눌림": _hold((e20 > e60) & (l <= e20) & (c > e20), c < e60),
        "OBV 거래량": _hold((v > 1.5 * v.rolling(20).mean().shift()) & (c > df["open"]) & (obv > obv_e), obv < obv_e),
        "UT봇": tv["TV-UT봇"],
        "켈트너 돌파": _hold(c > e20 + 1.5 * atr, c < e20),
    }
    for k in out:                       # 준비 구간(warm 봉)은 신호 없음
        out[k] = np.where(np.arange(len(df)) < warm, 0.0, out[k])
    return out


def fresh(pos, n=2):
    """마지막 n봉 안에 새로 켜졌고 지금도 켜져 있는가."""
    return bool(len(pos) > n and pos[-1] == 1 and (pos[-n - 1:-1] == 0).any())
