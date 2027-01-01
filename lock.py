"""화면과 후보 기록을 비밀번호로 잠근다. 비밀번호는 환경변수 SCAN_PASSWORD 로만 받는다.

python lock.py restore   저장된 기록(paper/candidates.enc)을 풀어 paper/candidates.csv 로
python lock.py seal      기록을 다시 잠그고, 잠긴 화면 site/index.html 을 만든다
"""
import base64, os, sys, unicodedata
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

BASE = os.path.dirname(os.path.abspath(__file__))
ITER, MIN_LEN = 600_000, 12
CSV, ENC = os.path.join(BASE, "paper", "candidates.csv"), os.path.join(BASE, "paper", "candidates.enc")


def password():
    p = unicodedata.normalize("NFC", os.environ.get("SCAN_PASSWORD", "").strip())
    if len(p) < MIN_LEN:                       # 비밀번호가 없으면 평문을 올리지 않고 멈춘다
        sys.exit(f"SCAN_PASSWORD 비밀값이 없거나 {MIN_LEN}자보다 짧습니다. 게시하지 않습니다.")
    return p


def _key(pw, salt):
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(pw.encode())


def encrypt(data, pw):
    salt, iv = os.urandom(16), os.urandom(12)
    return base64.b64encode(salt + iv + AESGCM(_key(pw, salt)).encrypt(iv, data, None)).decode()


def decrypt(text, pw):
    raw = base64.b64decode(text)
    return AESGCM(_key(pw, raw[:16])).decrypt(raw[16:28], raw[28:], None)


PAGE = """<!doctype html><html lang=ko><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<meta name=robots content="noindex,nofollow"><title>coin-scan</title>
<style>body{font-family:'Malgun Gothic',sans-serif;background:#f4f5f2;margin:0;display:flex;justify-content:center;padding:18vh 16px}
form{background:#fff;border-radius:10px;padding:24px;width:100%;max-width:320px}input[type=password]{box-sizing:border-box;width:100%;padding:10px;font-size:16px;border:1px solid #bbb;border-radius:6px}
button{width:100%;margin-top:12px;padding:10px;font-size:16px;border:0;border-radius:6px;background:#145046;color:#fff}label{display:block;margin-top:10px;font-size:13px;color:#555}p{font-size:13px;color:#a33;min-height:18px;margin:10px 0 0}</style></head>
<body><form id=form><input type=password id=pw placeholder="비밀번호" autocomplete=current-password autofocus>
<label><input type=checkbox id=keep> 이 기기에서 기억 (내 기기에서만)</label><button>열기</button><p id=msg></p></form>
<script>(()=>{const DATA="__DATA__",KEY="coin-scan-pw";
const $=i=>document.getElementById(i);
async function open_(pw){const raw=Uint8Array.from(atob(DATA),c=>c.charCodeAt(0));
const base=await crypto.subtle.importKey("raw",new TextEncoder().encode(pw.trim().normalize("NFC")),"PBKDF2",false,["deriveKey"]);
const key=await crypto.subtle.deriveKey({name:"PBKDF2",hash:"SHA-256",salt:raw.slice(0,16),iterations:__ITER__},base,{name:"AES-GCM",length:256},false,["decrypt"]);
return new TextDecoder().decode(await crypto.subtle.decrypt({name:"AES-GCM",iv:raw.slice(16,28)},key,raw.slice(28)))}
async function go(pw,keep){$("msg").textContent="여는 중...";let html;
try{html=await open_(pw)}catch(e){$("msg").textContent="비밀번호가 맞지 않습니다";try{localStorage.removeItem(KEY)}catch(_){}return}
if(keep){try{localStorage.setItem(KEY,pw)}catch(_){}}
document.open();document.write(html);document.close()}
$("form").addEventListener("submit",e=>{e.preventDefault();go($("pw").value,$("keep").checked)});
let saved=null;try{saved=localStorage.getItem(KEY)}catch(_){}if(saved)go(saved,false)})();</script></body></html>"""


def locked_page(report, pw):
    return PAGE.replace("__ITER__", str(ITER)).replace("__DATA__", encrypt(report.encode(), pw))


def restore():
    pw = password()
    if os.path.exists(ENC):
        os.makedirs(os.path.dirname(CSV), exist_ok=True)
        with open(ENC) as f: data = decrypt(f.read(), pw)      # 비밀번호를 바꾸면 여기서 멈춘다
        with open(CSV, "wb") as f: f.write(data)


def seal():
    pw = password()
    with open(os.path.join(BASE, "last_scan.txt"), encoding="utf-8") as f: path = f.read().strip()
    with open(path, encoding="utf-8") as f: report = f.read()
    if os.path.exists(CSV):
        with open(CSV, "rb") as f: data = f.read()
        with open(ENC, "w") as f: f.write(encrypt(data, pw))
        link = (f"<p><a download='candidates.csv' href='data:text/csv;base64,{base64.b64encode(data).decode()}'>"
                "후보 기록 내려받기 (CSV)</a></p>")
        report = report.replace("<h2>수집 상태</h2>", link + "<h2>수집 상태</h2>")
    os.makedirs(os.path.join(BASE, "site"), exist_ok=True)
    with open(os.path.join(BASE, "site", "index.html"), "w", encoding="utf-8") as f: f.write(locked_page(report, pw))


if __name__ == "__main__":
    {"restore": restore, "seal": seal}[sys.argv[1]]()
