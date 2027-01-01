"""훑기 결과 한 장짜리 HTML. 외부 자원 없음."""
import datetime as dt, html, json
from ideas import IDEAS, CATS
from market_data import KST

CSS = """body{font-family:'Malgun Gothic',sans-serif;margin:0;background:#f4f5f2;color:#222}main{max-width:1180px;margin:auto;padding:20px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 8px}small,.m{color:#666}
.box{background:#fff;border-radius:8px;padding:12px 16px;margin:10px 0}
button{border:1px solid #bbb;background:#fff;border-radius:16px;padding:5px 14px;cursor:pointer}button.on{background:#145046;color:#fff}
input{padding:6px 10px;border:1px solid #bbb;border-radius:6px}
table{border-collapse:collapse;width:100%;background:#fff;font-size:13px}th,td{border-bottom:1px solid #e4e4e4;padding:7px 8px;text-align:left;vertical-align:top}
th{background:#e9ede7;position:sticky;top:0}.g0{color:#0a7d3c;font-weight:bold}.g1{color:#8a6d00}.g2{color:#a33}.n{text-align:right}
.wrap{overflow-x:auto}
@media(max-width:700px){main{padding:12px}#c thead{display:none}#c,#c tbody,#c tr,#c td{display:block}
#c{background:none}#c tr{background:#fff;border-radius:8px;margin:0 0 10px;padding:8px 0}#c td{border:0;text-align:left;padding:3px 12px}
#c td:first-child{display:none}#c td br{display:none}#c td small{margin-left:6px}#c td:last-child br{display:block}#c td:last-child small{display:block;margin:0 0 6px}
#c td:nth-child(3)::before{content:'종가 '}#c td:nth-child(4)::before{content:'거래대금 '}#c td:nth-child(5)::before{content:'일봉 '}}"""
JS = """let m='전체',g=false;function f(){const q=document.getElementById('q').value.toLowerCase();let n=0;
document.querySelectorAll('#c tbody tr').forEach(r=>{const ok=(m=='전체'||r.dataset.m==m)&&(!g||r.dataset.g=='통과')&&r.textContent.toLowerCase().includes(q);r.style.display=ok?'':'none';n+=ok});
document.getElementById('cnt').textContent=n+'개'}
function pick(b,v){m=v;document.querySelectorAll('.mk').forEach(x=>x.classList.remove('on'));b.classList.add('on');f()}
function only(b){g=!g;b.classList.toggle('on');f()}f()"""
e = lambda s: html.escape(str(s), quote=True)
pct = lambda x: "-" if x is None else (f"{x * 100:.1f}%" if 0 < abs(x) < 0.01 else f"{x * 100:,.0f}%")
price = lambda x: f"{x:,.0f}" if x >= 1000 else f"{x:,.4g}"


def write_scan(path, cands, board, notes, n_rows):
    now = dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    body = []
    for c in cands:
        why = "<br>".join(
            f"<span class=g{('통과', '표본부족', '미달').index(w['grade'])}>{e(w['grade'])}</span> {e(w['tf'])} · {e(w['idea'])} "
            f"<small>(거래 {w['trades']}회, 전략 {pct(w['ret'])} / 보유 {pct(w['hold'])}, 최대낙폭 {pct(w['mdd'])})</small>" for w in c["why"])
        body.append(
            f"<tr data-m='{e(c['market'])}' data-g='{e(c['grade'])}'><td>{e(c['market'])}</td><td><b>{e(c['name'])}</b><br><small>{e(c['id'])}</small></td>"
            f"<td class=n>{price(c['close'])}<br><small>{e(c['asof'])}</small></td><td class=n>{c['value'] / 1e8:,.0f}억</td>"
            f"<td>{'상승' if c['up'] else '아님'}<br><small>{len(c['cats'])}/{len(CATS)} {e(' '.join(c['cats']))}</small></td><td>{why}</td></tr>")
    rows = "".join(
        f"<tr><td>{e(b['market'])}</td><td>{e(b['tf'])}</td><td>{e(IDEAS[b['idea']][0])}</td><td><b>{e(b['idea'])}</b><br><small>{e(IDEAS[b['idea']][1])}</small></td>"
        f"<td class=n>{b['n']}</td><td class=n>{pct(b['plus'])}</td><td class=n>{pct(b['beat'])}</td><td class=n>{pct(b['med'])}</td><td class=n>{pct(b['hold_med'])}</td></tr>"
        for b in board)
    passed = sum(c["grade"] == "통과" for c in cands)
    markets = [m for m in ("코인", "주식", "ETF") if any(c["market"] == m for c in cands)]
    tabs = "" if len(markets) < 2 else "<button class=\"mk on\" onclick=\"pick(this,'전체')\">전체</button> " + " ".join(
        f"<button class=mk onclick=\"pick(this,'{m}')\">{m}</button>" for m in markets)
    doc = f"""<!doctype html><html lang=ko><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>AI QUANT 훑기 {now}</title><style>{CSS}</style></head><body><main>
<h1>JAJAKNAMU AI QUANT — 관심 후보 찾기</h1><div class=m>{now} (KST) · 마감된 봉만 사용 · 점검 대상 {n_rows}종목 · 후보 {len(cands)}개 중 점검 통과 {passed}개</div>
<div class=box><b>읽는 법.</b> 이 목록은 <b>살펴볼 후보</b>이며 매수 추천이 아닙니다. 일봉에서 새 신호가 나왔거나, 일봉이 상승 흐름인데 4시간봉에 새 신호가 나온 종목입니다.
<b class=g0>통과</b>=완료 거래 10회 이상이고 전체·뒤 절반 모두 그냥 보유보다 나았으며 낙폭이 작음. <span class=g1>표본부족</span>=거래 10회 미만. <span class=g2>미달</span>=나머지.<br>
<small>수천 종목에 11개 규칙을 대면 우연히 좋아 보이는 것이 나옵니다. 통과도 미래를 보장하지 않습니다. 상장폐지 종목은 빠져 있어 과거 성적이 실제보다 좋게 보일 수 있습니다.</small></div>
<p>{tabs} <button onclick="only(this)">통과만</button> <input id=q placeholder="종목·아이디어 검색" oninput="f()"> <span id=cnt class=m></span></p>
<div class=wrap><table id=c><thead><tr><th>시장</th><th>종목</th><th>종가</th><th>거래대금(20일 평균)</th><th>일봉 흐름·동의 갈래</th><th>걸린 이유와 점검 결과</th></tr></thead><tbody>{''.join(body)}</tbody></table></div>
<h2>거래 아이디어 성적표</h2><div class=m>완료 거래 10회 이상인 종목만 집계. '플러스'는 수익이 난 종목 비율, '보유 이김'은 그냥 보유보다 나았던 비율. 하락장에서는 쉬기만 해도 보유를 이기므로 두 칸을 함께 보십시오.</div>
<div class=wrap><table><thead><tr><th>시장</th><th>봉</th><th>갈래</th><th>아이디어</th><th>종목 수</th><th>플러스</th><th>보유 이김</th><th>수익 중앙값</th><th>보유 중앙값</th></tr></thead><tbody>{rows}</tbody></table></div>
<h2>수집 상태</h2><div class=box>{'<br>'.join(e(n) for n in notes)}</div></main><script>{JS}</script></body></html>"""
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(doc)
