import os, tempfile, unittest
import pandas as pd
import track, marks


def daily(closes, start="2027-01-01"):
    return pd.DataFrame({"date": pd.date_range(start, periods=len(closes), freq="D"), "close": closes})


def row(i, asof, price, tf="일봉", idea="A", at="2027-01-02T12:00:00+09:00"):
    return {"logged_at": at, "id": i, "name": i, "asof": asof, "close": str(price), "tf": tf, "idea": idea, "grade": "통과"}


class Track(unittest.TestCase):
    def test_entry_time(self):
        e = track.entries([row("X", "2027-01-01 00:00", 100), row("Y", "2027-01-01 00:00", 100, "4시간"), row("Y", "2027-01-01 00:00", 100)])
        self.assertEqual([str(x["at"])[:16] for x in e], ["2027-01-02 00:00", "2027-01-01 04:00", "2027-01-01 04:00"])

    def test_returns_against_benchmarks(self):
        x = daily([100, 100, 100, 110, 120])            # 1/1 봉 마감 = 1/2 00:00
        btc = daily([10, 10, 10, 10.5, 11])
        items = track.entries([row("X", "2027-01-01 00:00", 100)])
        out = track.score(items, {"X": x}, {"X": x, "KRW-BTC": btc})
        self.assertEqual([r["h"] for r in out], [3])    # 7·30일은 아직
        r = out[0]
        self.assertAlmostEqual(r["ret"], 0.10 - 0.003)  # 1/5 00:00 마감(1/4 봉) 종가 110
        self.assertAlmostEqual(r["btc"], 0.05)
        self.assertAlmostEqual(r["mkt"], 0.075)

    def test_not_due_and_missing(self):
        items = track.entries([row("X", "2027-01-01 00:00", 100), row("GONE", "2027-01-01 00:00", 1)])
        self.assertEqual(track.score(items, {"X": daily([100, 101])}, {}), [])

    def test_verdict_needs_sample(self):
        s = {"n": 19, "vs_mkt": 0.1, "beat_mkt": 0.9}
        self.assertEqual(track.verdict(s), "판단 보류")
        self.assertEqual(track.verdict({**s, "n": 20}), "시장보다 나음")
        self.assertEqual(track.verdict({**s, "n": 20, "vs_mkt": -0.1}), "시장만 못함")


class Frames(unittest.TestCase):
    def test_bar_column_and_once_a_day(self):
        rows = [{**row("X", "2027-01-01 00:00", 1), "bar": "1d"}, {**row("X", "2027-01-01 00:00", 1, "4시간"), "bar": "4h"},
                {**row("X", "2027-01-01 01:00", 1, "1시간"), "bar": "1h"}]
        e = track.entries(rows)
        self.assertEqual([str(x["at"])[:16] for x in e], ["2027-01-02 00:00", "2027-01-01 04:00", "2027-01-01 02:00"])
        self.assertEqual([x["tf"] for x in track.per_day(e)], ["1시간", "일봉"])

    def test_candidates_keep_own_bar_and_log_upgrade(self):
        import scan
        c = {"grade": "통과", "trades": 12, "ret": 0.1, "hold": 0, "mdd": -0.1, "win": 0.5}
        st = lambda asof, px: {"fresh": {"UT봇": c}, "up": True, "on": [], "close": px, "asof": asof}
        out = scan.candidates([{"id": "X", "name": "x", "market": "코인", "value": 1, "d": st("2026-12-31 00:00", 1), "h": st("2027-01-01 00:00", 2), "h1": st("2027-01-01 03:00", 3)}])
        self.assertEqual([(w["tf"], w["close"]) for w in out[0]["why"]], [("일봉", 1), ("4시간", 2), ("1시간", 3)])
        self.assertEqual(out[0]["close"], 3)
        p = os.path.join(tempfile.mkdtemp(), "c.csv")
        with open(p, "w", encoding="utf-8-sig") as f: f.write("logged_at,id,name,asof,close,tf,idea,grade\nt,X,x,2026-12-31 20:00,5,일봉,A,통과\nt,X,x,2026-12-31 20:00,5,4시간,A,통과\n")
        scan.save_log(out, p); scan.save_log(out, p)          # 두 번 불러도 중복 없음
        rows = track.load_log(p)
        self.assertEqual([r["bar"] for r in rows], ["4h", "4h", "1d", "4h", "1h"])


class Weekly(unittest.TestCase):
    def test_price_from_daily_and_no_late_log(self):
        import scan, datetime as dt
        c = {"grade": "표본부족", "trades": 2, "ret": 0.1, "hold": 0, "mdd": -0.1, "win": 0.5}
        st = lambda asof, px, f: {"fresh": {"UT봇": c} if f else {}, "up": False, "on": [], "close": px, "asof": asof}
        old = (pd.Timestamp.now() - pd.Timedelta(days=13)).strftime("%Y-%m-%d 00:00")
        new = (pd.Timestamp.now() - pd.Timedelta(days=7)).strftime("%Y-%m-%d 00:00")
        for asof, logged in ((old, 0), (new, 1)):
            out = scan.candidates([{"id": "X", "name": "x", "market": "코인", "value": 1, "d": st("2026-12-31 00:00", 5, False), "h": None, "w": st(asof, 9, True)}])
            self.assertEqual((out[0]["close"], out[0]["why"][0]["tf"]), (5, "주봉"))   # 화면 값은 최신 일봉
            p = os.path.join(tempfile.mkdtemp(), "c.csv"); scan.save_log(out, p)
            self.assertEqual(len(track.load_log(p)), logged)
        self.assertEqual(str(track.entries(track.load_log(p))[0]["at"]), str(pd.Timestamp(new) + pd.Timedelta(days=7)))


class Marks(unittest.TestCase):
    def test_new(self):
        p = os.path.join(tempfile.mkdtemp(), "paper", "last.json")
        self.assertEqual(marks.new_ids({"A"}, p, now=3600), set())          # 첫 실행
        self.assertEqual(marks.new_ids({"A", "B"}, p, now=7200), {"B"})
        self.assertEqual(marks.new_ids({"A", "B"}, p, now=7300), {"B"})     # 같은 구간 재실행
        self.assertEqual(marks.new_ids({"A", "B"}, p, now=10800), set())


if __name__ == "__main__":
    unittest.main()
