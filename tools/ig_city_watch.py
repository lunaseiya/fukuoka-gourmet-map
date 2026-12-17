# -*- coding: utf-8 -*-
"""自治体・公園の公式Instagramの見回り(フォローせずに新しい公表を拾う)  2026-12-17

きっかけ: 筑紫野市総合公園のローラースライダー改修を、市のIG(12/2)が先に出していたのに拾えなかった。
自治体の一次情報はIGに先に出ることが多い。フォローすると要らない情報がタイムラインに増えるので、
ログイン済みChrome(instagram.com のタブ)でプロフィールを開き、投稿の文章を読んで拾う。

回し方(Claude が Chrome で):
  1) python -X utf8 tools/ig_city_watch.py setup   … 出たJSを instagram.com のタブで1回実行(見回り用の関数を localStorage に入れる・前回分を消す)
  2) python -X utf8 tools/ig_city_watch.py list    … アカウントのURL一覧
     各URLへ navigate → RUN_JS(下の1行)を実行。browser_batch で2アカウントずつ(長いとタイムアウト)。**batch は並列に投げない**
  3) DUMP_JS を実行 → get_page_text で本文を取る(javascript の返り値は約1,500字で切れるが get_page_text は切れない)
  4) 取った本文(引っかかった行だけ)を python -X utf8 tools/ig_city_watch.py ingest - に渡す → ★/◆/・の一覧になり台帳に残る
     ★=変わる話×子連れの対象 → 公表元を開いて中身を確認し、工事ウォッチ/速報と同じく報告する
台帳: data/自治体IG台帳.json  { code: {acct, text, first_seen, hit} }   アカウント: data/自治体IGアカウント.json
"""
import sys, json, os, re, datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(ROOT, 'data', '自治体IG台帳.json')
ACCTS = os.path.join(ROOT, 'data', '自治体IGアカウント.json')

# 拾う=「変わる」言葉。施設名(公園・駅)だけでは拾わない(初回657件で149件引っかかり、ほぼ行事・季節の話だった)
HIT = r'拡充|新しい(?:公園|広場|施設|遊具)|リニューアル|新設|新しく|オープン|開業|開園|開館|完成予定|竣工|着工|工事|改修|整備|建て替え|建替|閉鎖|閉園|閉館|休園|休館|通行止め|撤去|移転|供用開始|再開発|跡地|お披露目|営業終了|生まれ変わ'
DROP = r'募集|選挙|投票|ワクチン|接種|健診|検診|税|給付|マイナ|ごみ|防災訓練|求人|採用試験|職員|議会|パブリックコメント|講座|セミナー|相談会|LINE|キッチンカー|フリーマーケット|中止のお知らせ'
STRONG = r'リニューアル|新設|開業|開園|竣工|着工|改修|撤去|閉鎖|閉園|供用開始|お披露目|生まれ変わ|営業終了|再開発|跡地'
# 子連れの題材になる対象(★の印に使う)
KIDS = r'公園|遊具|広場|こども|子ども|子育て|図書館|プール|動物園|水族館|科学館|児童|キッズ|駅|商業施設|ショッピング'

SETUP_JS = r"""
localStorage.removeItem('igwatch');
localStorage.setItem('igjs', String.raw`
await new Promise(r=>setTimeout(r,3500)); window.scrollBy(0,2200); await new Promise(r=>setTimeout(r,2500));
const SKIP=new Set(JSON.parse(localStorage.getItem('igskip')||'[]'));
const ps=[...new Map([...document.querySelectorAll('a[href*="/p/"],a[href*="/reel/"]')].map(a=>{const m=a.getAttribute('href').match(/\/(p|reel)\/([^/]+)/); return [m[2], {code:m[2], kind:m[1], text:(a.querySelector('img')?.alt||'')}];})).values()].filter(p=>!SKIP.has(p.code));
const ta=document.createElement('textarea');
for (const p of ps.slice(0,15)) { if (p.text && !/^Photo (by|shared by)/.test(p.text)) continue; p.text=''; try { const h=await (await fetch('/p/'+p.code+'/')).text(); const m=h.match(/<meta property="og:description" content="([^"]*)"/); if (m) { ta.innerHTML=m[1]; p.text=ta.value.replace(/^.*? - [^:]+: "?/,''); } } catch(e) {} await new Promise(r=>setTimeout(r,700)); }
const HIT=/__HIT__/, DROP=/__DROP__/, STRONG=/__STRONG__/;
const acct=location.pathname.split('/')[1]; let n=0;
const lines=ps.map(p=>{ const t=p.text.replace(/\s+/g,' ').replace(/\|/g,'/'); const h=!/^Photo (by|shared by)/.test(t)&&HIT.test(t)&&!(DROP.test(t)&&!STRONG.test(t)); if(h) n++; return acct+'|'+p.kind+'|'+p.code+'|'+(h?t.slice(0,140):''); });
localStorage.setItem('igwatch', (localStorage.getItem('igwatch')||'') + lines.filter(l=>!l.endsWith('|')).join('\n') + '\n');
localStorage.setItem('igskip', JSON.stringify([...SKIP, ...ps.map(p=>p.code)]));
return acct+' new '+ps.length+' / hit '+n;`);
'setup ok / 既読 ' + JSON.parse(localStorage.getItem('igskip')||'[]').length
"""
# 既読(igskip)はブラウザの localStorage に持つ(ブラウザ→手元ファイルへ大量に移す手段が無いため。
#  javascript の返り値は約1,500字で切れ、クリップボードも手元のサーバーへの送信も塞がっている)。
#  localStorage が消えたら次の1回は全部「新しい」と出るので、そのときは結果を読み流して既読にするだけでよい
RUN_JS = "await (new Function('return (async()=>{'+localStorage.getItem('igjs')+'})()'))()"
DUMP_JS = "document.body.innerHTML='<pre id=x></pre>'; document.getElementById('x').textContent='IGWATCH\\n'+(localStorage.getItem('igwatch')||''); 'dump ok'"

def load(p, d):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def main():
    a = sys.argv[1:]
    if not a or a[0] == 'list':
        for x in load(ACCTS, []): print(f"{x['name']:<12} https://www.instagram.com/{x['handle']}/")
        return
    if a[0] == 'setup':
        print(SETUP_JS.strip().replace('__HIT__', HIT).replace('__DROP__', DROP).replace('__STRONG__', STRONG)); return
    if a[0] == 'run': print(RUN_JS); return
    if a[0] == 'dump': print(DUMP_JS); return
    if a[0] != 'ingest': raise SystemExit(__doc__)
    raw = sys.stdin.read() if a[1:2] == ['-'] else open(a[1], encoding='utf-8').read()
    names = {x['handle']: x['name'] for x in load(ACCTS, [])}
    led = load(LEDGER, {}); today = datetime.date.today().isoformat()
    hits = []; n_new = 0; accts = set()
    for ln in raw.splitlines():
        m = re.match(r'^([\w.]+)\|(p|reel)\|([\w-]+)\|(.*)$', ln.strip())
        if not m: continue
        acct, kind, code, t = m.groups(); accts.add(acct)
        if code in led: continue
        n_new += 1
        hit = bool(t) and bool(re.search(HIT, t)) and not (re.search(DROP, t) and not re.search(STRONG, t))
        led[code] = {'acct': acct, 'text': t[:200], 'first_seen': today, 'hit': hit}
        if hit: hits.append((names.get(acct, acct), kind, code, t, bool(re.search(STRONG, t)), bool(re.search(KIDS, t))))
    json.dump(led, open(LEDGER, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f"アカウント {len(accts)} / 新しい投稿 {n_new} / 引っかかった {len(hits)}")
    for nm, kind, code, t, strong, kids in sorted(hits, key=lambda x: (not (x[4] and x[5]), not x[4])):
        mark = '★' if strong and kids else '◆' if strong else '・'
        print(f"{mark}[{nm}] https://www.instagram.com/{kind}/{code}/\n    {t[:130]}")

if __name__ == '__main__':
    main()
