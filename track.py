"""기록된 후보가 그 뒤 실제로 어떻게 됐는지 채점한다. 수수료·체결 오차(왕복 0.3%)를 뺀 값.

진입가  = 기록 당시 종가
청산가  = 신호 봉이 마감한 때부터 N일이 지난 뒤 처음 마감하는 일봉 종가
비교    = 같은 기간의 비트코인, 거래대금 기준을 통과한 전체 코인의 중앙값 (일봉 종가 기준)
"""
import csv, datetime as dt, os
import numpy as np
import pandas as pd

HORIZONS = (3, 7, 30)
ROUND_COST = 0.003
MIN_N = 20                                   # 이보다 적으면 규칙을 판단하지 않는다
DAY, H4 = pd.Timedelta(days=1), pd.Timedelta(hours=4)


def load_log(path):
    if not os.path.exists(path): return []
    with open(path, encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


SPAN = {"1d": DAY, "4h": H4, "1h": pd.Timedelta(hours=1), "1w": 7 * DAY}


def guess_bars(rows):
    """bar 칸이 없던 때의 기록. 같은 묶음에 4시간 신호가 있으면 asof 는 4시간봉이었다."""
    four = {(r["id"], r["asof"], r["logged_at"]) for r in rows if r["tf"] == "4시간"}
    return ["4h" if (r["id"], r["asof"], r["logged_at"]) in four or pd.Timestamp(r["asof"]).hour != 0 else "1d" for r in rows]


def entries(rows):
    """기록 한 줄마다 신호 봉의 마감 시각(UTC)을 붙인다."""
    return [{"id": r["id"], "tf": r["tf"], "idea": r["idea"], "price": float(r["close"]),
             "at": pd.Timestamp(r["asof"]) + SPAN[r.get("bar") or g]} for r, g in zip(rows, guess_bars(rows))]


def per_day(rows):
    """같은 종목은 하루에 한 번만 센다(가장 이른 신호). 매시간 되풀이된 신호가 성적을 부풀리지 않게."""
    out = {}
    for r in sorted(rows, key=lambda r: r["at"]):
        out.setdefault((r["id"], r["at"].date()), r)
    return list(out.values())


def _closes(daily):
    """마감 시각 → 종가."""
    return pd.Series(daily["close"].to_numpy(dtype=float), index=pd.DatetimeIndex(daily["date"]) + DAY)


def ret_between(s, at, end):
    """at 이전 마지막 종가 → end 종가. 자료가 없으면 None."""
    before = s[:at]
    if before.empty or end not in s.index: return None
    return float(s[end] / before.iloc[-1] - 1)


def score(items, daily, market, btc="KRW-BTC"):
    """items: entries() 결과. daily: 후보들의 일봉 {id: df}. market: 전체 코인 일봉 {id: df}."""
    closes = {k: _closes(v) for k, v in daily.items()}
    allc = {k: _closes(v) for k, v in market.items()}
    cache, out = {}, []
    for it in items:
        s = closes.get(it["id"])
        for h in HORIZONS:
            if s is None: continue
            after = s[it["at"] + h * DAY:]
            if after.empty: continue                  # 아직 기간이 안 찼다
            end = after.index[0]
            if end - (it["at"] + h * DAY) > 2 * DAY: continue      # 거래가 끊긴 구간
            key = (it["at"], end)
            if key not in cache:
                every = [x for x in (ret_between(v, *key) for v in allc.values()) if x is not None]
                b = ret_between(allc[btc], *key) if btc in allc else None
                cache[key] = (b, float(np.median(every)) if every else None)
            b, m = cache[key]
            out.append({**it, "h": h, "ret": float(s[end] / it["price"] - 1) - ROUND_COST, "btc": b, "mkt": m})
    return out


def summarize(rows):
    n = len(rows)
    if not n: return None
    mkt = [r["ret"] - r["mkt"] for r in rows if r["mkt"] is not None]
    btc = [r["ret"] - r["btc"] for r in rows if r["btc"] is not None]
    return {"n": n, "med": float(np.median([r["ret"] for r in rows])),
            "plus": float(np.mean([r["ret"] > 0 for r in rows])),
            "vs_btc": float(np.median(btc)) if btc else None,
            "vs_mkt": float(np.median(mkt)) if mkt else None,
            "beat_mkt": float(np.mean([x > 0 for x in mkt])) if mkt else None}


def verdict(s):
    if s["n"] < MIN_N or s["vs_mkt"] is None: return "판단 보류"
    if s["vs_mkt"] > 0 and s["beat_mkt"] > 0.5: return "시장보다 나음"
    return "시장만 못함"


def report(log_path, daily, market):
    """화면에 넣을 요약. overall 은 같은 종목·같은 봉을 한 번만 센다."""
    items = entries(load_log(log_path))
    scored = score(items, daily, market)
    overall = []
    for h in HORIZONS:
        overall.append((h, summarize(per_day([r for r in scored if r["h"] == h]))))
    rules = []
    for tf, idea in sorted({(r["tf"], r["idea"]) for r in scored}):
        for h in HORIZONS:
            s = summarize(per_day([r for r in scored if (r["tf"], r["idea"], r["h"]) == (tf, idea, h)]))
            if s: rules.append({"tf": tf, "idea": idea, "h": h, **s, "verdict": verdict(s)})
    first = min((i["at"] for i in items), default=None)
    return {"overall": overall, "rules": rules, "logged": len(per_day(items)),
            "first": first, "missing": sorted({i["id"] for i in items} - set(daily))}
