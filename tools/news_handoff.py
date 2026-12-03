# -*- coding: utf-8 -*-
"""速報ウォッチが拾った「これから開く」候補を、開業予定リストへ渡す(2026-12-03)

きっかけ: しまむら FUKUOKA TENJIN(12/2開業)を 11/19 に速報ウォッチが拾っていたのに、
開業日が先の日付だったため、その日は見送り → 開業予定リストにも撮影ボードにも残らず、開業日に気づけなかった。

やること:
  1. data/速報候補.json の見出しから「時期 + 開業/オープン」を読む(opening_watch.find_when)
  2. 開業日が今日より先のものを data/openings.json に足す(src=速報ウォッチ)
  3. 日まで分かるものは、前日 9:00 のリマインドを data/呼び水コメント.json に足す
     → 定期確認(yobimizu.py)が前日に「明日開業: ◯◯」を出す

使い方: python -X utf8 tools/news_handoff.py        (news_watch.py の最後からも呼ばれる)
"""
import io, json, os, re, sys
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
D = os.path.join(HERE, '..', 'data')
CAND = os.path.join(D, '速報候補.json')
YOBI = os.path.join(D, '呼び水コメント.json')
MAX_AHEAD = 550           # これより先(約1年半)は見出しの読み違いが多いので渡さない
SKIP_RE = re.compile(r'閉店|閉館|営業終了|香港|関東初|池袋|期間限定|ポップアップ|催事|フェア|展$')
# 九州の外の地名が見出しにあり、福岡の地名が無いものは渡さない(2026-12-03「広島初出店…南区」を拾った)
OUT_PREF_RE = re.compile(r'北海道|青森|岩手|宮城|仙台|秋田|山形|福島|茨城|栃木|群馬|埼玉|千葉|東京|神奈川|横浜|新潟|富山|石川|金沢|福井|山梨|長野|岐阜|静岡|愛知|名古屋|三重|滋賀|京都|大阪|兵庫|神戸|奈良|和歌山|鳥取|島根|岡山|広島|徳島|香川|愛媛|高知')
FUK_RE = re.compile(r'福岡|博多|天神|北九州|小倉|久留米|糸島|新宮|古賀|香椎|アミュ|マークイズ|キャナル')


def jload(p, default):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def key(s):
    return re.sub(r'[\W\d]', '', s)[:12]


def run(quiet=False):
    import opening_watch as ow
    today = date.today()
    cands = jload(CAND, [])
    items = ow.load()
    yobi = jload(YOBI, [])
    known = [key(x.get('title') or x.get('name', '')) for x in items]
    # 既に追っているもの(開業予定リストの名前・撮影リスト・制作台帳)は渡さない
    known_text = ' '.join(x.get('name', '') + ' ' + x.get('title', '') for x in items)
    for f in ('撮影リスト.json', '制作台帳.json'):
        try:
            known_text += open(os.path.join(D, f), encoding='utf-8').read()
        except Exception:
            pass
    ow.load_watch()
    known_names = [ow.name_key(x.get('name', '')) for x in items if x.get('src') != '速報ウォッチ']
    known_names = [n for n in known_names if len(n) >= 4]
    topics = {x.get('topic', '') for x in yobi}
    new, rem, seen = [], [], set()
    for c in cands:
        t = c.get('title', '')
        if SKIP_RE.search(t) or (OUT_PREF_RE.search(t) and not FUK_RE.search(t)):
            continue
        when, iso, ev = ow.find_when(t)
        if not iso or not ev:
            continue
        try:
            d = date.fromisoformat(iso)
        except ValueError:
            continue
        if not (today < d <= today + timedelta(days=MAX_AHEAD)):
            continue
        k = key(t)
        if k in seen or any(k and (k in o or o in k) for o in known if o):
            continue
        seen.add(k)
        qs = re.findall(r'[「『]([^」』]{2,40})[」』]', t)
        if any(len(q) >= 3 and q in known_text for q in qs):
            continue
        tk = ow.name_key(t)
        if ow.watch_mentioned(t) or any(n in tk for n in known_names) or re.search(r'JR貝塚駅', t):
            continue
        name = max(qs, key=len) if qs else re.sub(r'^[【＼][^】／]*[】／]\s*', '', t)[:40]
        if (iso, name) in seen:
            continue
        seen.add((iso, name))
        new.append(dict(name=name, kind=ow.guess_kind(t), event=ev, when=when, when_iso=iso, title=t, address='',
                        area='', src='速報ウォッチ', src_url=c.get('url', ''), pub=(c.get('at') or '')[:10],
                        note='速報ウォッチが %s に拾った見出し。作る前に公式の原本で日付と文言を確かめる' % (c.get('found') or '')[:10]))
        if re.search(r'\d日', when or ''):
            topic = '【明日開業】%s(%s)' % (name, when)
            if topic not in topics:
                rem.append(dict(topic=topic, platform='reminder',
                                publish_at=(d - timedelta(days=1)).isoformat() + ' 09:00', where=c.get('url', ''),
                                text='明日 %s に開業(速報ウォッチの見出し: %s)。公式の原本で日付を確かめ、撮りに行くか・速報を作るかをユーザーに聞く。'
                                     '撮影ルールも調べて渡す' % (when, t[:60]),
                                status='pending', posted_at=None))
                topics.add(topic)
    added = ow.merge(items, new) if new else 0
    if added:
        ow.save(items)
    if rem:
        yobi.extend(rem)
        with open(YOBI, 'w', encoding='utf-8') as f:
            json.dump(yobi, f, ensure_ascii=False, indent=1)
    if not quiet or added or rem:
        print('== 開業予定リストへ渡した: %d件 / 前日リマインド: %d件 ==' % (added, len(rem)))
        for n in new:
            print('  %s  %s  %s' % (n['when_iso'], n['when'], n['name'][:40]))
    return added, len(rem)


if __name__ == '__main__':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    run()
