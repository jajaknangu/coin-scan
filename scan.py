"""전 종목 훑기: 일봉 방향 + 4시간봉 시점. 주문 기능 없음. 결과는 '살펴볼 후보'이며 매수 추천이 아니다.
사용: python scan.py [--market all|coin|stock] [--limit N] [--demo]"""
import argparse, csv, datetime as dt, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
import market_data as md
import marks, track
from backtest import run_positions
from ideas import IDEAS, signals, trend_up, fresh
from scan_report import write_scan

BASE = os.path.dirname(os.path.abspath(__file__))
MIN_VALUE = {"코인": 1e9, "주식": 3e9, "ETF": 1e9}      # 최근 20일 평균 하루 거래대금(원)
MIN_BARS = 150
WEEK_BARS, WEEK_WARM = 100, 60              # 주봉은 쌓인 봉이 적어 따로 잡는다
COST = {"코인": {"fee": 0.0005, "slippage": 0.001},
        "주식": {"fee": 0.00015, "tax_sell": 0.0018, "slippage": 0.001},
        "ETF": {"fee": 0.00015, "slippage": 0.0005}}
ANN = {("코인", "1d"): 365, ("코인", "4h"): 2190, ("코인", "1h"): 8760, ("코인", "1w"): 52, ("주식", "1d"): 252, ("주식", "4h"): 504,
       ("ETF", "1d"): 252, ("ETF", "4h"): 504}
GRADE = {"통과": 0, "표본부족": 1, "미달": 2}


def check(df, pos, market, tf):
    """과거에 그냥 보유보다 나았는가. 전체와 뒤 절반 모두 앞서고 낙폭도 작아야 통과."""
    warm = WEEK_WARM if tf == "1w" else 100
    s = df.iloc[warm:].reset_index(drop=True)             # 지표 준비 구간 제외
    p = np.asarray(pos)[warm:]
    ann, cost = ANN[(market, tf)], COST[market]
    m, _ = run_positions(s, p, cost, ann)
    hold, _ = run_positions(s, np.ones(len(s)), cost, ann)
    half = len(s) // 2
    s2 = s.iloc[half:].reset_index(drop=True)
    m2, _ = run_positions(s2, p[half:], cost, ann)
    h2, _ = run_positions(s2, np.ones(len(s2)), cost, ann)
    n = m["완료거래"]
    if n < 10: g = "표본부족"
    elif m["총수익률"] > max(hold["총수익률"], 0) and m["MDD"] >= hold["MDD"] and m2["총수익률"] > h2["총수익률"]: g = "통과"
    else: g = "미달"
    return {"grade": g, "trades": n, "ret": float(m["총수익률"]), "hold": float(hold["총수익률"]),
            "mdd": float(m["MDD"]), "win": None if np.isnan(m["승률"]) else float(m["승률"])}


def analyze(sym, df, tf):
    """한 종목·한 주기. 반환: 상태와 신호별 점검 결과."""
    pos = signals(df, WEEK_WARM if tf == "1w" else 100)
    out = {"on": [k for k, p in pos.items() if p[-1] == 1], "up": trend_up(df), "fresh": {},
           "stats": {}, "chg": float(df["close"].iloc[-1] / df["close"].iloc[-2] - 1) if len(df) > 1 else None,
           "close": float(df["close"].iloc[-1]), "asof": str(df["date"].iloc[-1])[:16]}
    for k, p in pos.items():
        c = check(df, p, sym["market"], tf)
        out["stats"][k] = c
        if fresh(p): out["fresh"][k] = c
    return out


def liquid(sym, daily):
    return len(daily) >= MIN_BARS and daily["value"].tail(20).mean() >= MIN_VALUE[sym["market"]]


def stale(df, days):
    return df.empty or (dt.datetime.now() - df["date"].iloc[-1]).days > days


def process_coin(sym):
    d = md.coin_candles(sym["id"], "1d")
    if stale(d, 3) or not liquid(sym, d): return None
    r = {**sym, "value": float(d["value"].tail(20).mean()), "d": analyze(sym, d, "1d"), "h": None, "h1": None, "w": None,
         "bars": d[["date", "close"]]}
    w = md.coin_candles(sym["id"], "1w", 600)
    if not stale(w, 15) and len(w) >= WEEK_BARS: r["w"] = analyze(sym, w, "1w")
    h = md.coin_candles(sym["id"], "4h", 1200)
    if not stale(h, 2) and len(h) >= MIN_BARS: r["h"] = analyze(sym, h, "4h")
    h1 = md.coin_candles(sym["id"], "1h", 1200)
    if not stale(h1, 2) and len(h1) >= MIN_BARS: r["h1"] = analyze(sym, h1, "1h")
    return r


def process_stock(sym):
    start = (dt.date.today() - dt.timedelta(days=365 * 6)).isoformat()
    d = md.stock_daily(sym["id"], start)
    if stale(d, 12) or not liquid(sym, d): return None
    return {**sym, "value": float(d["value"].tail(20).mean()), "d": analyze(sym, d, "1d"), "h": None,
            "daily_close": d[["date", "close"]].tail(800)}


def run_all(symbols, fn, workers, label):
    res, errors, t0 = [], [], time.time()
    def safe(s):
        try:
            return s, fn(s), None
        except Exception as e:                            # 한 종목 실패가 전체를 멈추지 않게
            return s, None, type(e).__name__
    with ThreadPoolExecutor(workers) as ex:
        for i, (s, r, err) in enumerate(ex.map(safe, symbols), 1):
            if err: errors.append((s["id"], err))
            elif r: res.append(r)
            if i % 50 == 0 or i == len(symbols):
                print(f"  {label} {i}/{len(symbols)} (대상 {len(res)}, 실패 {len(errors)}, {time.time() - t0:.0f}초)", flush=True)
    return res, errors


def add_stock_4h(rows, cap=150):
    """일봉이 상승 흐름이거나 새 신호가 있는 주식·ETF만, 거래대금 큰 순으로 4시간봉을 붙인다."""
    pick = sorted([r for r in rows if r["market"] != "코인" and (r["d"]["up"] or r["d"]["fresh"])], key=lambda r: -r["value"])[:cap]
    fails = 0
    for i, r in enumerate(pick, 1):
        try:
            h = md.stock_4h(r["id"], r["yf"])
            if r.get("daily_close") is not None: h = md.align_close(h, r["daily_close"])
            if not stale(h, 12) and len(h) >= MIN_BARS: r["h"] = analyze(r, h, "4h")
        except Exception:
            fails += 1
        time.sleep(0.3)
        if i % 25 == 0 or i == len(pick):
            print(f"  주식 4시간봉 {i}/{len(pick)} (실패 {fails})", flush=True)
    return len(pick), fails


def candidates(rows):
    out = []
    for r in rows:
        d, h, h1 = r["d"], r["h"], r.get("h1")
        w = r.get("w")
        why = [("주봉", w, k, c) for k, c in w["fresh"].items()] if w else []
        why += [("일봉", d, k, c) for k, c in d["fresh"].items()]
        if d["up"]:                                       # 4시간·1시간 신호는 일봉이 상승일 때만
            for tf, x in (("4시간", h), ("1시간", h1)):
                if x: why += [(tf, x, k, c) for k, c in x["fresh"].items()]
        if not why: continue
        best = min(why, key=lambda w: (GRADE[w[3]["grade"]], -w[3]["trades"]))
        last = d if why[-1][0] == "주봉" else why[-1][1]    # 가장 짧은 봉의 값이 가장 최근
        cats = sorted({IDEAS[k][0] for k in d["on"]})
        out.append({"id": r["id"], "name": r["name"], "market": r["market"], "value": r["value"], "close": last["close"],
                    "asof": last["asof"], "up": d["up"], "cats": cats, "grade": best[3]["grade"], "price": d["close"], "chg": d.get("chg"),
                    "why": [{"tf": t, "idea": k, "asof": x["asof"], "close": x["close"], **c} for t, x, k, c in why]})
    return sorted(out, key=lambda c: (GRADE[c["grade"]], -len(c["cats"]), -len(c["why"]), -c["value"]))


def scoreboard(rows):
    """아이디어별 성적: 완료 거래 10회 이상인 종목 가운데 보유보다 나았던 비율."""
    out = []
    for market in ("코인", "주식", "ETF"):
        for tf, key in (("주봉", "w"), ("일봉", "d"), ("4시간", "h"), ("1시간", "h1")):
            for idea in IDEAS:
                s = [r[key]["stats"][idea] for r in rows if r["market"] == market and r.get(key)]
                s = [x for x in s if x["trades"] >= 10]
                if len(s) < 5: continue
                out.append({"market": market, "tf": tf, "idea": idea, "n": len(s),
                            "beat": float(np.mean([x["ret"] > x["hold"] for x in s])),
                            "plus": float(np.mean([x["ret"] > 0 for x in s])),
                            "med": float(np.median([x["ret"] for x in s])),
                            "hold_med": float(np.median([x["hold"] for x in s]))})
    return sorted(out, key=lambda x: (x["market"], x["tf"], -x["plus"], -x["beat"]))


LOG_COLS = ["logged_at", "id", "name", "asof", "close", "tf", "idea", "grade", "bar"]


def upgrade_log(path):
    """예전 기록에는 asof 가 어느 봉인지(bar) 없다. 한 번만 채워 넣는다."""
    with open(path, encoding="utf-8-sig", newline="") as fp:
        rd = csv.DictReader(fp)
        if "bar" in rd.fieldnames: return
        rows = list(rd)
    for r, b in zip(rows, track.guess_bars(rows)): r["bar"] = b
    with open(path, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.DictWriter(fp, LOG_COLS); w.writeheader(); w.writerows(rows)


def save_log(cands, path):
    """신호를 봉별로 남긴다. 나중에 실제로 어떻게 됐는지 대조하기 위한 기록."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    old = set()
    if not new:
        upgrade_log(path)
        with open(path, encoding="utf-8-sig", newline="") as fp:
            old = {(r["id"], r["asof"], r["tf"], r["idea"]) for r in csv.DictReader(fp)}
    with open(path, "a", encoding="utf-8-sig" if new else "utf-8", newline="") as fp:
        w = csv.writer(fp)
        if new: w.writerow(LOG_COLS)
        now = dt.datetime.now(md.KST).isoformat(timespec="seconds")
        for c in cands:
            for y in c["why"]:
                # 주봉은 마감 직후에만 기록한다. 며칠 지난 종가를 진입가로 잡으면 성적이 틀어진다
                late = y["tf"] == "주봉" and (dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - pd.Timestamp(y["asof"])).days >= 9
                if not late and (c["id"], y["asof"], y["tf"], y["idea"]) not in old:
                    w.writerow([now, c["id"], c["name"], y["asof"], y["close"], y["tf"], y["idea"], y["grade"],
                                {"주봉": "1w", "일봉": "1d", "4시간": "4h", "1시간": "1h"}[y["tf"]]])


def btc_state(rows):
    """비트코인 일봉 흐름. 후보를 읽을 때의 배경이며 점검 결과에는 쓰지 않는다."""
    r = next((r for r in rows if r["id"] == "KRW-BTC"), None)
    if r is None or len(r["bars"]) < 31: return None
    c = r["bars"]["close"]
    return {"up": r["d"]["up"], "close": float(c.iloc[-1]), "d7": float(c.iloc[-1] / c.iloc[-8] - 1),
            "d30": float(c.iloc[-1] / c.iloc[-31] - 1)}


def performance(rows, log_path):
    """기록된 후보의 이후 성과. 지금 대상에서 빠진 종목은 따로 받아 온다."""
    market = {r["id"]: r["bars"] for r in rows if r["market"] == "코인"}
    daily = dict(market)
    for i in sorted({x["id"] for x in track.load_log(log_path)} - set(daily)):
        try:
            d = md.coin_candles(i, "1d", 400)
            if not d.empty: daily[i] = d
        except Exception:
            pass                                          # 상장폐지 등. '조회 불가'로 표시된다
    return track.report(log_path, daily, market)


def synthetic(seed, n=900, freq="D"):
    g = np.random.default_rng(seed)
    c = 1000 * np.exp(np.cumsum(g.normal(0.0004, 0.025, n)))
    o = np.r_[c[0], c[:-1]]
    hi, lo = np.maximum(o, c) * (1 + g.random(n) * 0.012), np.minimum(o, c) * (1 - g.random(n) * 0.012)
    v = g.lognormal(15, 0.6, n)
    date = pd.date_range(end=pd.Timestamp.now().floor(freq), periods=n, freq=freq)
    return pd.DataFrame({"date": date, "open": o, "high": hi, "low": lo, "close": c, "volume": v, "value": c * v})


def demo_rows(n=40):
    rows = []
    for i in range(n):
        m = ("코인", "주식", "ETF")[i % 3]
        s = {"id": f"DEMO{i:02d}", "name": f"합성{i:02d}", "market": m}
        rows.append({**s, "value": 5e9, "d": analyze(s, synthetic(i), "1d"), "h": analyze(s, synthetic(i + 500, freq="4h"), "4h"),
                     "h1": analyze(s, synthetic(i + 900, freq="h"), "1h"),
                     "w": analyze(s, synthetic(i + 1300, n=300, freq="7D"), "1w")})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--market", choices=["all", "coin", "stock"], default="all")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--leverage", action="store_true", help="레버리지·인버스 ETF 포함")
    a = ap.parse_args(argv)
    notes, rows, t0 = [], [], time.time()
    if a.demo:
        rows = demo_rows(); notes.append("합성 데이터 시험 — 결과 해석 금지")
    else:
        jobs = []
        if a.market != "stock": jobs.append(("코인", md.coin_list, process_coin, 1))
        if a.market != "coin": jobs.append(("주식·ETF", lambda: md.stock_list(a.leverage), process_stock, 6))
        for label, lister, fn, workers in jobs:
            try:
                syms = lister()
            except Exception as e:
                notes.append(f"⚠ {label} 종목 목록 수집 실패({type(e).__name__}) — 이번 결과에 없음"); continue
            if a.limit: syms = syms[:a.limit]
            print(f"{label} {len(syms)}종목 수집 시작", flush=True)
            got, errors = run_all(syms, fn, workers, label)
            rows += got
            notes.append(f"{label}: 목록 {len(syms)} · 거래대금·기간 기준 통과 {len(got)} · 수집 실패 {len(errors)}")
            if syms and len(errors) > 0.2 * len(syms):
                notes.append(f"⚠ {label} 수집 실패가 20%를 넘음 — 후보가 빠졌을 수 있음 (예: {errors[:3]})")
        if a.market != "coin" and rows:
            n, f = add_stock_4h(rows)
            notes.append(f"주식·ETF 4시간봉: {n}종목 시도, 실패 {f} (야후 1시간봉을 묶은 값)")
    if not rows:
        print("수집된 종목이 없습니다.", *notes, sep="\n"); return 1
    cands, board = candidates(rows), scoreboard(rows)
    stamp = dt.datetime.now(md.KST).strftime("%Y%m%d_%H%M%S") + ("_DEMO" if a.demo else "")
    os.makedirs(os.path.join(BASE, "scan_reports"), exist_ok=True)
    path = os.path.join(BASE, "scan_reports", f"scan_{stamp}.html")
    extra = {}
    if not a.demo:
        log = os.path.join(BASE, "paper", "candidates.csv")
        save_log(cands, log)
        coins = [c["id"] for c in cands if c["market"] == "코인"]
        if coins:
            extra["new"] = marks.new_ids(coins, os.path.join(BASE, "paper", "last.json"))
        extra["btc"] = btc_state(rows)
        try:
            extra["perf"] = performance(rows, log)
        except Exception as e:                            # 채점 실패가 후보 화면을 막지 않게
            notes.append(f"⚠ 성과 추적 실패({type(e).__name__})")
    write_scan(path, cands, board, notes, len(rows), **extra)
    with open(path[:-5] + ".json", "w", encoding="utf-8") as fp:
        json.dump({"notes": notes, "n": len(rows), "candidates": cands, "scoreboard": board}, fp, ensure_ascii=False)
    with open(os.path.join(BASE, "last_scan.txt"), "w", encoding="utf-8") as fp: fp.write(path)
    print(*notes, sep="\n")
    print(f"후보 {len(cands)}개 · {time.time() - t0:.0f}초\n보고서: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
