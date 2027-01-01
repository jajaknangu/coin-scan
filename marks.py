"""직전 4시간 훑기에 없던 종목 표시."""
import json, os, time


def new_ids(ids, path, now=None):
    """같은 4시간 구간에서 다시 돌려도 표시가 사라지지 않는다. 비교 대상이 없으면 빈 집합."""
    bar = int((now or time.time()) // 14400)
    state = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fp: state = json.load(fp)
    prev = state.get("ids") if state.get("bar") != bar else state.get("prev")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        json.dump({"bar": bar, "ids": sorted(ids), "prev": prev}, fp)
    return set() if prev is None else set(ids) - set(prev)
