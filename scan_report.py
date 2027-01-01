"""훑기 결과 한 장짜리 HTML. 외부 자원 없음."""
import datetime as dt, html, json
from ideas import IDEAS, CATS
from market_data import KST
from track import MIN_N

# 색 약속: 오름=빨강, 내림=파랑(국내 거래소 관례). 점검 등급은 이 두 색을 피한다.
CSS = """:root{--bg:#f2f4f6;--card:#fff;--ink:#17202a;--sub:#5f6b76;--line:#e3e8ec;--up:#c84a31;--down:#1261c4;--key:#093687;--soft:#eef2f8;--head:#093687;--warn:#8a5a00;color-scheme:light}
@media(prefers-color-scheme:dark){:root{--bg:#0f1418;--card:#171e24;--ink:#e8edf1;--sub:#9aa7b2;--line:#28323a;--up:#ff6b62;--down:#5b9dff;--key:#6d9bff;--soft:#1f2833;--head:#0d1f45;--warn:#e0a94a;color-scheme:dark}}
*{box-sizing:border-box}body{font-family:Pretendard,'Apple SD Gothic Neo','Malgun Gothic',sans-serif;margin:0;background:var(--bg);color:var(--ink);font-size:15px;line-height:1.5;font-variant-numeric:tabular-nums;-webkit-text-size-adjust:100%}
header{background:var(--head);color:#fff;padding:12px 16px}header div{max-width:1090px;margin:auto}header small{color:#c9d6f2}main{max-width:1120px;margin:auto;padding:0 16px 16px}h1{font-size:19px;margin:0}h2{font-size:17px;margin:28px 0 6px}.m,small{color:var(--sub);font-size:13px}
.up{color:var(--up)}.down{color:var(--down)}
.panel,details{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 14px;margin:10px 0}summary{cursor:pointer;font-weight:600}
.btc{display:flex;flex-wrap:wrap;gap:4px 18px;align-items:baseline}.btc b{font-size:18px}
.bar{position:sticky;top:0;z-index:2;background:var(--bg);padding:8px 0;display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.seg{display:flex;background:var(--card);border-bottom:1px solid var(--line);flex:1 1 360px;max-width:520px}
button,input{font:inherit;color:inherit}button{background:none;border:0;border-radius:8px;padding:7px 4px;cursor:pointer}.seg button{flex:1;white-space:nowrap}
.seg button{border-radius:0;border-bottom:3px solid transparent;color:var(--sub)}.seg button.on{color:var(--key);border-bottom-color:var(--key);font-weight:700}.chip.on{background:var(--key);border-color:var(--key);color:#fff;font-weight:600}.chip{background:var(--card);border:1px solid var(--line);padding:9px 14px}
input{flex:1 1 180px;padding:9px 12px;border:1px solid var(--line);border-radius:10px;background:var(--card)}:focus-visible{outline:2px solid var(--key);outline-offset:1px}
.cols,.c{display:grid;grid-template-columns:210px 110px 84px 110px 1fr;gap:12px;align-items:start}
.cols{padding:0 14px 4px;color:var(--sub);font-size:12px}.cols button{font-size:12px;padding:2px 0;text-align:right}.cols button:first-child{text-align:left}.cols i{font-style:normal}.cols button[data-dir]{color:var(--key);font-weight:700}
#c{background:var(--card);border:1px solid var(--line);border-radius:10px}.c{padding:12px 14px;border-top:1px solid var(--line)}.c:first-child{border-top:0}
.name a{color:inherit;text-decoration:none;font-weight:700;font-size:16px}.name a.tv{font-weight:400;font-size:12px;color:var(--key);text-decoration:underline}
.px,.ch,.vol{text-align:right}.px b{font-size:16px}.star{float:left;padding:0 7px 0 0;color:var(--sub);font-size:17px;line-height:1.35}.star[aria-pressed=true]{color:#e8a500}
.w{display:grid;grid-template-columns:54px 1fr auto;gap:2px 10px;align-items:center;padding:3px 0}.w+.w{border-top:1px dashed var(--line)}
.tag{background:var(--soft);border-radius:6px;font-size:12px;text-align:center;padding:1px 0}
.g{font-size:12px;border-radius:6px;padding:1px 8px;white-space:nowrap;border:1px solid var(--line);color:var(--sub)}.g0{background:var(--key);border-color:var(--key);color:#fff;font-weight:700}.g1{border-color:var(--warn);color:var(--warn)}
.stat{grid-column:2/-1;color:var(--sub);font-size:12px}.cat{font-size:12px;color:var(--sub)}
.new{background:var(--warn);color:var(--card);border-radius:4px;font-size:10px;padding:1px 5px;margin-left:5px;vertical-align:2px}
.empty{padding:28px;text-align:center;color:var(--sub);display:none}
.wrap{overflow-x:auto;margin-top:8px}table{border-collapse:collapse;width:100%;font-size:13px;white-space:nowrap}th,td{border-bottom:1px solid var(--line);padding:7px 9px;text-align:left}th{color:var(--sub);font-weight:600}.n{text-align:right}
@media(max-width:700px){main{padding:0 10px 10px}.cols,.c{grid-template-columns:minmax(0,1fr) auto 62px 74px;gap:4px 8px}.cols{padding:0 10px 4px}.cols i{display:none}.c{padding:10px}.vol{font-size:13px}.sig{grid-column:1/-1}.px b{font-size:15px}input{flex:1 1 110px}.chip{padding:9px 10px}}"""
JS = """let g=false,t='전체',fv=false,sk=null,sd=0;let fav=new Set();try{fav=new Set(JSON.parse(localStorage.getItem('fav')||'[]'))}catch(e){}
const list=document.getElementById('c');const rows=[...document.querySelectorAll('.c')];
function star(b){const id=b.closest('.c').dataset.id;fav.has(id)?fav.delete(id):fav.add(id);try{localStorage.setItem('fav',JSON.stringify([...fav]))}catch(e){}paint();f()}
function paint(){rows.forEach(r=>{const on=fav.has(r.dataset.id),s=r.querySelector('.star');s.setAttribute('aria-pressed',on);s.textContent=on?'★':'☆'})}
function favs(b){fv=!fv;b.classList.toggle('on');b.setAttribute('aria-pressed',fv);f()}
function sort(b,k){sd=sk!==k?-1:sd===-1?1:0;sk=sd?k:null;document.querySelectorAll('.cols button').forEach(x=>{x.removeAttribute('data-dir');x.querySelector('b').textContent='↕'});
if(sd){b.setAttribute('data-dir',sd);b.querySelector('b').textContent=sd<0?'↓':'↑'}
const o=sd?[...rows].sort((a,c)=>k=='n'?sd*a.dataset.n.localeCompare(c.dataset.n,'ko'):sd*((+a.dataset[k])-(+c.dataset[k]))):rows;o.forEach(r=>list.insertBefore(r,document.getElementById('none')))}
paint();function f(){const q=document.getElementById('q').value.toLowerCase();let n=0;
document.querySelectorAll('.c').forEach(r=>{let hit=0;r.querySelectorAll('.w').forEach(w=>{const s=(t=='전체'||w.dataset.t==t)&&(!g||w.dataset.g=='통과');w.style.display=s?'':'none';hit+=s});
const ok=hit>0&&(!fv||fav.has(r.dataset.id))&&r.textContent.toLowerCase().includes(q);r.style.display=ok?'':'none';n+=ok});
document.getElementById('cnt').textContent=n+'개';document.getElementById('none').style.display=n?'none':'block'}
function tf(b,v){t=v;document.querySelectorAll('.tf').forEach(x=>{x.classList.remove('on');x.setAttribute('aria-pressed','false')});b.classList.add('on');b.setAttribute('aria-pressed','true');f()}
function only(b){g=!g;b.classList.toggle('on');b.setAttribute('aria-pressed',g);f()}f()"""
e = lambda s: html.escape(str(s), quote=True)
pct = lambda x: "-" if x is None else (f"{x * 100:.1f}%" if 0 < abs(x) < 0.01 else f"{x * 100:,.0f}%")
price = lambda x: f"{x:,.0f}" if x >= 1000 else f"{x:,.4g}"


sign = lambda x: "-" if x is None else f"{round(x * 100, 1) + 0.0:+.1f}%"


tone = lambda x: "" if not x else ("up" if x > 0 else "down")
span = lambda x: f"<span class={tone(x)}>{sign(x)}</span>"


def name_cell(c, new):
    """종목명을 누르면 업비트, '차트'는 트레이딩뷰."""
    badge = "<span class=new>NEW</span>" if c["id"] in new else ""
    code = c["id"][4:] if c["id"].startswith("KRW-") else c["id"]
    up = f"https://upbit.com/exchange?code=CRIX.UPBIT.{e(c['id'])}"
    tv = f"https://www.tradingview.com/chart/?symbol=UPBIT%3A{e(code)}KRW"
    return (f"<a href='{up}' target=_blank rel=noopener>{e(c['name'])}</a>{badge}<br><small>{e(code)} · "
            f"<a class=tv href='{tv}' target=_blank rel=noopener>트레이딩뷰</a></small>")


def card(c, new):
    why = "".join(
        f"<div class=w data-t='{e(w['tf'])}' data-g='{e(w['grade'])}'><span class=tag>{e(w['tf'])}</span><span>{e(w['idea'])}</span>"
        f"<span class='g g{('통과', '표본부족', '미달').index(w['grade'])}'>{e(w['grade'])}</span>"
        f"<span class=stat>과거 전략 {span(w['ret'])} · 보유 {span(w['hold'])} · 최대낙폭 {pct(w['mdd'])} · 거래 {w['trades']}회</span></div>" for w in c["why"])
    chg = c.get("chg")
    trend = "일봉 상승 흐름" if c["up"] else "일봉 상승 아님"
    px = c.get("price", c["close"])
    return (f"<div class=c data-id='{e(c['id'])}' data-n='{e(c['name'])}' data-p='{px}' data-r='{chg or 0}' data-v='{c['value']}'>"
            f"<div class=name><button class=star aria-label='관심 종목' aria-pressed=false onclick='star(this)'>☆</button>{name_cell(c, new)}<div class=cat>{trend} · {e(' '.join(c['cats']) or '-')}</div></div>"
            f"<div class=px><b class='{tone(chg)}'>{price(px)}</b></div><div class=ch>{span(chg)}</div>"
            f"<div class=vol>{c['value'] / 1e6:,.0f}<small>백만</small></div><div class=sig>{why}</div></div>")


def btc_box(b):
    if not b: return ""
    state = "<b>비트코인 상승 흐름</b>" if b["up"] else "<b>비트코인 상승 흐름 아님</b> <small>아래 신호는 더 조심해서 보십시오</small>"
    return f"<div class='panel btc'>{state}<span>{price(b['close'])}원</span><span>7일 {span(b['d7'])}</span><span>30일 {span(b['d30'])}</span></div>"


def perf_section(p):
    if not p: return ""
    cells = lambda s: (f"<td class=n>{s['n']}</td><td class=n>{sign(s['med'])}</td><td class=n>{pct(s['plus'])}</td>"
                       f"<td class=n>{sign(s['vs_btc'])}</td><td class=n>{sign(s['vs_mkt'])}</td><td class=n>{pct(s['beat_mkt'])}</td>")
    head = "<th>건수</th><th>수익 중앙값</th><th>수익 난 비율</th><th>비트코인 대비</th><th>코인 전체 대비</th><th>전체를 이긴 비율</th>"
    body = "".join(f"<tr><td>{h}일 뒤</td>{cells(s) if s else '<td colspan=6 class=m>아직 기간이 안 찼습니다</td>'}</tr>" for h, s in p["overall"])
    first = f" · 첫 기록 {p['first'].strftime('%Y-%m-%d')}" if p["first"] is not None else ""
    gone = f" · 시세를 못 받아 빠진 종목 {len(p['missing'])}개({e(', '.join(p['missing']))})" if p["missing"] else ""
    rules = "".join(f"<tr><td>{e(r['tf'])}</td><td><b>{e(r['idea'])}</b></td><td>{r['h']}일</td>{cells(r)}<td>{e(r['verdict'])}</td></tr>" for r in p["rules"])
    rules = (f"<h2>규칙별 실제 성과</h2><div class=m>{MIN_N}건이 안 되면 '판단 보류'입니다.  20건을 넘어도 차이가 작으면 우연일 수 있습니다.</div><div class=wrap><table><thead><tr><th>봉</th><th>아이디어</th><th>기간</th>{head}<th>판단</th></tr></thead><tbody>{rules}</tbody></table></div>") if rules else ""
    return (f"<h2>후보 성과 추적</h2><div class=m>목록에 오른 뒤 실제로 어떻게 됐는지. 왕복 비용 0.3%를 뺀 값이며, 기록가는 그 봉의 종가라 화면을 보고 산 가격과 다를 수 있습니다. "
            f"기록 {p['logged']}건{first}{gone}</div><div class=wrap><table><thead><tr><th>기간</th>{head}</tr></thead><tbody>{body}</tbody></table></div>{rules}")


def write_scan(path, cands, board, notes, n_rows, new=(), btc=None, perf=None):
    now = dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    body = [card(c, new) for c in cands]
    rows = "".join(
        f"<tr><td>{e(b['market'])}</td><td>{e(b['tf'])}</td><td>{e(IDEAS[b['idea']][0])}</td><td><b>{e(b['idea'])}</b><br><small>{e(IDEAS[b['idea']][1])}</small></td>"
        f"<td class=n>{b['n']}</td><td class=n>{pct(b['plus'])}</td><td class=n>{pct(b['beat'])}</td><td class=n>{pct(b['med'])}</td><td class=n>{pct(b['hold_med'])}</td></tr>"
        for b in board)
    passed = sum(c["grade"] == "통과" for c in cands)
    tfs = "".join(f'<button class="tf{" on" if x == "전체" else ""}" aria-pressed="{str(x == "전체").lower()}" onclick="tf(this,&quot;{x}&quot;)">{x}</button>'
                  for x in ("전체", "주봉", "일봉", "4시간", "1시간"))
    doc = f"""<!doctype html><html lang=ko><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>AI QUANT 훑기 {now}</title><style>{CSS}</style></head><body><header><div>
<h1>JAJAKNAMU AI QUANT</h1><small>업비트 원화 · {now} 갱신 · 점검 {n_rows}종목 · 후보 {len(cands)}개 · 통과 {passed}개</small></div></header><main>
{btc_box(btc)}
<details><summary>읽는 법 — 매수 추천이 아니라 살펴볼 후보입니다</summary><p>주봉이나 일봉에서 새 신호가 나왔거나, 일봉이 상승 흐름인데 4시간봉이나 1시간봉에 새 신호가 나온 종목입니다.</p>
<p><span class="g g0">통과</span> 완료 거래 10회 이상, 전체와 뒤 절반 모두 그냥 보유보다 나았고 낙폭이 작음<br><span class="g g1">표본부족</span> 거래 10회 미만<br><span class="g g2">미달</span> 나머지</p>
<p>종가와 전일대비는 마지막으로 마감한 일봉(오전 9시 마감) 기준이라 업비트의 현재가와 다릅니다. 거래대금은 최근 20일 하루 평균입니다. 빨강은 오름, 파랑은 내림입니다. 별표(관심)는 누른 기기에만 저장됩니다.</p>
<p class=m>점검 기간은 주봉 상장 후 전체(최소 2년, 대부분 표본부족), 일봉 약 2~3년, 4시간봉 약 200일, 1시간봉 약 50일입니다. 여러 종목에 11개 규칙을 대면 우연히 좋아 보이는 것이 나옵니다. 통과도 미래를 보장하지 않으며, 상장폐지 종목이 빠져 있어 과거 성적이 실제보다 좋게 보일 수 있습니다.</p></details>
<div class=bar><div class=seg role=group aria-label="봉 선택">{tfs}</div><button class=chip aria-pressed=false onclick="favs(this)">★ 관심</button><button class=chip aria-pressed=false onclick="only(this)">통과만</button><input id=q type=search aria-label="종목·아이디어 검색" placeholder="종목·아이디어 검색" oninput="f()"><span id=cnt class=m></span></div>
<div class=cols><button onclick="sort(this,'n')">한글명 <b>↕</b></button><button onclick="sort(this,'p')">종가 <b>↕</b></button><button onclick="sort(this,'r')">전일대비 <b>↕</b></button><button onclick="sort(this,'v')">거래대금<i>(20일)</i> <b>↕</b></button></div>
<div id=c>{''.join(body)}<div class=empty id=none>조건에 맞는 종목이 없습니다. 봉을 '전체'로 바꾸거나 '통과만'을 끄십시오.</div></div>
{perf_section(perf)}
<details><summary>거래 아이디어 성적표 (과거 재현)</summary><div class=m>완료 거래 10회 이상인 종목만 집계. '플러스'는 수익이 난 종목 비율, '보유 이김'은 그냥 보유보다 나았던 비율. 하락장에서는 쉬기만 해도 보유를 이기므로 두 칸을 함께 보십시오.</div>
<div class=wrap><table><thead><tr><th>시장</th><th>봉</th><th>갈래</th><th>아이디어</th><th>종목 수</th><th>플러스</th><th>보유 이김</th><th>수익 중앙값</th><th>보유 중앙값</th></tr></thead><tbody>{rows}</tbody></table></div></details>
<h2>수집 상태</h2><div class=panel>{'<br>'.join(e(n) for n in notes)}</div></main><script>{JS}</script></body></html>"""
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(doc)
