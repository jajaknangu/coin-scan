"""백테스트와 워크포워드 AI 비교.
체결 규칙: t일 종가로 신호 → t+1일 시가에 체결. 보유 수익은 시가→다음날 시가.
AI 학습: t일에 예측할 때 라벨이 이미 확정된 과거 행(j ≤ t-1-h)만 쓴다(미래 정보 차단).
"""
import warnings
import numpy as np
import pandas as pd
from indicators import FEATURES


def run_positions(df, pos, cost, ann):
    """pos: t일 종가 기준 목표 포지션(0/1). 반환: 지표 dict, 자산곡선."""
    o = df["open"].values
    held = pd.Series(pos).shift(1).fillna(0).values      # t일 시가부터 보유하는 포지션(전일 신호)
    oo = np.append(o[1:] / o[:-1] - 1, 0.0)              # t일 시가 → t+1일 시가 수익
    chg = np.abs(np.diff(np.append(0, held)))
    buy_cost = cost["fee"] + cost["slippage"]
    sell_cost = cost["fee"] + cost["slippage"] + cost.get("tax_sell", 0)
    entering = (np.diff(np.append(0, held)) > 0)
    tc = np.where(entering, buy_cost, np.where(chg > 0, sell_cost, 0.0))
    r = held * oo - tc
    eq = np.cumprod(1 + r)
    return metrics(r, eq, held, ann), pd.Series(eq, index=df["date"])


def metrics(r, eq, held, ann):
    n = len(r)
    tot = eq[-1] - 1
    years = n / ann
    cagr = eq[-1] ** (1 / years) - 1 if years > 0 and eq[-1] > 0 else np.nan
    peak = np.maximum.accumulate(np.maximum(eq, 1.0))   # 시작자산 1 포함
    mdd = (eq / peak - 1).min()
    sd = r.std()
    sharpe = r.mean() / sd * np.sqrt(ann) if sd > 0 else np.nan
    neg = r[r < 0]
    dn = neg.std() if len(neg) > 1 else np.nan
    sortino = r.mean() / dn * np.sqrt(ann) if dn > 0 else np.nan
    entries = int((np.diff(np.append(0, held)) > 0).sum())
    # 거래별 손익
    trades, cur = [], None
    for i in range(n):
        if held[i] == 1:
            cur = (1.0 if cur is None else cur) * (1 + r[i])
        elif cur is not None:                      # 청산일: 매도 비용까지 반영
            trades.append(cur * (1 + r[i]) - 1); cur = None
    open_trade = cur is not None                   # 미청산은 완료 거래에 넣지 않는다
    wins = [t for t in trades if t > 0]; loss = [t for t in trades if t <= 0]
    pf = (sum(wins) / -sum(loss)) if loss and sum(loss) < 0 else np.nan
    return {"총수익률": tot, "연환산": cagr, "MDD": mdd, "샤프": sharpe, "소르티노": sortino,
            "거래수": entries, "완료거래": len(trades), "미청산": int(open_trade), "승률": (len(wins) / len(trades)) if trades else np.nan,
            "손익비(PF)": pf, "보유비중": float(np.mean(held))}


def make_label(df, h):
    o = df["open"]
    fwd = o.shift(-(1 + h)) / o.shift(-1) - 1   # t+1 시가 진입 → t+1+h 시가 청산
    return (fwd > 0).astype(float).where(fwd.notna())


def walkforward_ai(df, h, wf, model_name, feats=FEATURES):
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.neural_network import MLPClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline

    def new_model():
        if model_name == "로지스틱":
            return make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=500))
        if model_name == "트리(GBM)":
            return HistGradientBoostingClassifier(max_depth=3, max_iter=150, learning_rate=0.05)
        return make_pipeline(StandardScaler(), MLPClassifier(hidden_layer_sizes=(16, 8), alpha=1e-3,
                                                             max_iter=600, early_stopping=True, random_state=0))

    X = df[feats].values
    y = make_label(df, h).values
    valid = np.isfinite(X.astype(float)).all(axis=1)
    nwarn = 0
    prob = np.full(len(df), np.nan)
    model, last_fit = None, -10 ** 9
    for t in range(len(df)):
        if not valid[t]:
            continue
        train_end = t - 1 - h                          # 라벨이 확정된 마지막 행
        if train_end < wf["min_train"]:
            continue
        if model is None or t - last_fit >= wf["retrain_every"]:
            idx = np.arange(0, train_end + 1)
            idx = idx[valid[idx] & ~np.isnan(y[idx])]
            if len(idx) < wf["min_train"] * 0.8 or len(np.unique(y[idx])) < 2:
                continue
            with warnings.catch_warnings(record=True) as w:      # 숨기지 않고 센다
                warnings.simplefilter("always")
                model = new_model().fit(X[idx], y[idx]); last_fit = t
            nwarn += any("Convergence" in x.category.__name__ for x in w)
        prob[t] = model.predict_proba(X[t:t + 1])[0, 1]
    pos, cur = [], 0
    for p in prob:  # 진입 0.55 / 청산 0.45 (사전 고정, 튜닝 안 함)
        if np.isnan(p): cur = 0
        elif cur == 0 and p > 0.55: cur = 1
        elif cur == 1 and p < 0.45: cur = 0
        pos.append(cur)
    return np.array(pos, float), prob, y, int(nwarn)


def calibration(prob, y):
    m = ~np.isnan(prob) & ~np.isnan(y)
    if m.sum() < 30:
        return None
    p, t = prob[m], y[m]
    brier = float(np.mean((p - t) ** 2))
    base = float(np.mean((t.mean() - t) ** 2))
    bins = []
    for lo in (0.0, 0.45, 0.55):
        hi = {0.0: 0.45, 0.45: 0.55, 0.55: 1.01}[lo]
        s = (p >= lo) & (p < hi)
        if s.sum():
            bins.append((f"{lo:.2f}~{min(hi,1):.2f}", int(s.sum()), float(p[s].mean()), float(t[s].mean())))
    return {"brier": brier, "brier_base": base, "bins": bins}
