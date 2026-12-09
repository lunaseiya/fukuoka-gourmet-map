# -*- coding: utf-8 -*-
"""開店閉店.com(福岡)の見張り — チェーン店・モールのテナント単位の開店/閉店を拾う(2026-12-10 追加)

きっかけ: ユーザーが見せた他アカウントの開店/閉店まとめ10件のうち、こちらのリストに載っていたのは0件。
  大店立地法・市の発表・ニュース検索では、チェーン店1店舗の開店やテナント1軒の閉店は通らない。
  ※10月に「2024年8月から更新なし」と判断して外した源だが、2026-12-10 に更新再開を確認。

方針(ユーザー確定=A案): 全件を控え(data/開店閉店_控え.json)に取り、撮影ボードに出すのは下の条件に合うものだけ。
  外したものは「何が理由で外したか」を必ず表示する(ユーザー「これは○○じゃないから除外、と告知されると嬉しい」)。

採用の条件(どれか):
  1 見納め対象の建物のテナント(パルコ・新天町など)
  2 「九州初」「福岡初」などの記載がある(地域を問わない)
  3 福岡市とその周辺 かつ 業種が 飲食・遊び場・商業施設
除外の理由: 地域が対象外 / 業種が対象外 / 閉店日がもう過ぎた / 日付が読めない

使い方:
  python tools/kaiten_watch.py            # 新着を取りに行き、採用と除外(理由つき)を表示
  python tools/kaiten_watch.py --daily    # 今日すでに回していれば何もしない(定期確認から呼ぶ用)
  python tools/kaiten_watch.py --pages 4  # さかのぼるページ数(既定2・1ページ24件)
  python tools/kaiten_watch.py --list     # 控えの直近30件を表示(取りに行かない)
"""
import sys, os, re, json, time, datetime, urllib.request, html as _html

HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(HERE, '..', 'data')
LEDGER = os.path.join(DATA, '開店閉店_控え.json')
LIST_URL = 'https://kaiten-heiten.com/category/newopen/kyushu-okinawa/fukuoka/'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
TODAY = datetime.date.today()

# 福岡市とその周辺(撮りに行ける範囲)
NEAR = ['福岡市', '糟屋郡', '古賀市', '福津市', '宗像市', '春日市', '大野城市', '太宰府市', '筑紫野市', '那珂川市', '糸島市']
# 見納め対象の建物(テナントの閉店・開店も材料になる)
LANDMARK = ['PARCO', 'パルコ', '新天町', '天神コア', '天神ビブレ', 'イムズ', 'ミーナ天神', 'マリノア']
FIRST = re.compile(r'九州初|福岡初|日本初|西日本初|初出店|初上陸|1号店|一号店')
# 業種: パンくずの大分類で判定。対象は 飲食店 / レジャー・遊び / 商業施設・小売
OK_CAT = re.compile(r'小売|飲食|カフェ|スイーツ|パン|ラーメン|そば|うどん|寿司|焼肉|居酒屋|レストラン|ファストフード|ハンバーガー|弁当|'
                    r'商業施設|ショッピング|スーパー|百貨店|ディスカウント|ホームセンター|雑貨|アパレル|ファッション|書店|玩具|おもちゃ|'
                    r'レジャー|アミューズメント|遊|映画|温浴|ホテル|宿泊|リユース|リサイクル|ドラッグストア|家電|100円|コンビニ')
NG_CAT = re.compile(r'自動車|カーディーラー|バイク|修理|携帯|スマホ|不動産|医療|病院|歯科|薬局|美容|理容|エステ|ネイル|学習塾|予備校|教室|'
                    r'金融|銀行|保険|ガソリン|クリーニング|葬|パチンコ|スロット|買取|質屋|コインランドリー|フィットネス|ジム')


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    return urllib.request.urlopen(req, timeout=40).read().decode('utf-8', 'ignore')


def text_of(h):
    t = re.sub(r'<(script|style)[\s\S]*?</\1>', '', h); t = re.sub(r'<[^>]+>', '\n', t)
    return _html.unescape(re.sub(r'[ \t　]*\n\s*', '\n', t))


def list_items(pages):
    out = []
    for p in range(1, pages + 1):
        u = LIST_URL if p == 1 else LIST_URL + 'page/%d/' % p
        try: h = fetch(u)
        except Exception as e: print('  ※一覧が取れない', u, e); break
        for href, title in re.findall(r'<a[^>]*href="(https://kaiten-heiten\.com/[^"]+/)"[^>]*title="([^"]+)"', h):
            title = _html.unescape(title)
            if ('【開店】' in title or '【閉店】' in title) and (href, title) not in out: out.append((href, title))
        time.sleep(2)
    return out


def parse_article(url, title):
    t = text_of(fetch(url)); lines = [x.strip() for x in t.split('\n') if x.strip()]
    ev = '閉店' if '【閉店】' in title else '開店'; name = re.sub(r'【(開店|閉店)】', '', title).strip()
    cats = []                                # 日付の行のあとに並ぶ分類タグ(「そば・うどん店 , 九州・沖縄 , 福岡 , 開店情報 , 飲食店」)
    for i, x in enumerate(lines):
        if re.fullmatch(r'20\d\d-\d\d-\d\d', x):
            for y in lines[i + 1:i + 30]:
                if y.startswith('福岡県') or y == '住所' or '年' in y and '月' in y: break
                if y not in (',', '九州・沖縄', '福岡', '開店情報', '閉店情報') and y not in cats: cats.append(y)
            break
    body = '\n'.join(lines)
    m = re.search(r'(20\d\d)年(\d{1,2})月(\d{1,2})日[^\n]{0,8}(オープン|開店|閉店|開業|移転)', body)
    when = when_iso = ''
    if m:
        when = '%s年%s月%s日' % m.group(1, 2, 3)
        try: when_iso = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except ValueError: pass
    addr = ''
    if '住所' in lines:
        a = lines[lines.index('住所') + 1] if lines.index('住所') + 1 < len(lines) else ''
        addr = re.sub(r'^〒?\d{3}-?\d{4}\s*', '', a).strip()
    city = ''
    cm = re.search(r'福岡県((?:福岡市|北九州市)?[^市郡区町村\s]{0,6}(?:市|郡))?', addr)
    cm2 = re.match(r'福岡県(福岡市[^区]+区|北九州市[^区]+区|[^市郡]+市|[^郡]+郡[^町村]+[町村])', addr)
    if cm2: city = cm2.group(1)
    first = bool(FIRST.search(body[:body.find('コメントを残す')] if 'コメントを残す' in body else body))
    return dict(title=title, event=ev, name=name, cats=cats, when=when, when_iso=when_iso, address=addr, city=city, first=first, found=TODAY.isoformat())


def judge(e):
    """(採用か, 理由) を返す"""
    key = e['name'] + ' ' + e['address']; cat = ' '.join(e['cats'])
    if not e['when_iso']: return False, '日付が読めない(記事を開いて確認)'
    d = datetime.date.fromisoformat(e['when_iso'])
    if e['event'] == '閉店' and d < TODAY: return False, 'もう閉店している(%s)' % e['when']
    if e['event'] == '開店' and (TODAY - d).days > 30: return False, '開店から1か月以上たっている(%s)' % e['when']
    if any(k in key for k in LANDMARK): return True, '見納め対象の建物のテナント'
    if e['first']: return True, '「初出店」などの記載あり(公式で要確認)'
    near = any(e['city'].startswith(n) or n in e['city'] for n in NEAR)
    if not near: return False, '福岡市とその周辺ではない(%s)' % (e['city'] or '市区が読めない')
    if NG_CAT.search(cat) or NG_CAT.search(e['name']): return False, '業種が対象外(%s)' % (cat or '不明')
    if OK_CAT.search(cat): return True, '福岡市周辺の%s' % (e['cats'][0] if e['cats'] else '店')
    return False, '業種が対象外(%s)' % (cat or '不明')


def jl(name, default):
    p = os.path.join(DATA, name)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else default


def jw(name, obj):
    json.dump(obj, open(os.path.join(DATA, name), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def _nk(s): return re.sub(r'[\s®™\(\)（）・]', '', s).lower()


def push_board(e):
    """採用分を撮影ボードの元リストへ(同じ名前があれば足さない)"""
    if e['event'] == '開店':
        o = jl('openings.json', [])
        if any(_nk(x.get('name', '')) == _nk(e['name']) for x in o): return
        kind = '飲食' if re.search(r'飲食|カフェ|スイーツ', ' '.join(e['cats'])) else '商業'
        o.append(dict(name=e['name'], kind=kind, event='オープン', when=e['when'], when_iso=e['when_iso'], title=e['title'],
                      address=e['address'], area=e['city'], src='開店閉店.com', src_url=e['url'], found=e['found'],
                      note='開店閉店.comの掲載(%s)。日付と中身は公式で確かめてから使う' % e['reason']))
        jw('openings.json', o)
    else:
        c = jl('closings.json', [])
        if any(_nk(e['name']) in _nk(x.get('name', '')) for x in c): return
        c.append(dict(name=e['name'] + ' 閉店', when=e['when'], when_iso=e['when_iso'], area=e['city'], url=e['url'], src='開店閉店.com', pub=e['found']))
        jw('closings.json', c)


def show(rows):
    ad = [e for e in rows if e['verdict'] == '採用']; ex = [e for e in rows if e['verdict'] == '除外']
    print('== 開店閉店.com(新着): 採用 %d件 / 除外 %d件 ==' % (len(ad), len(ex)))
    for e in ad: print('  ○ [%s] %s %s(%s)… %s' % (e['event'], e['when'], e['name'], e['city'], e['reason']))
    for e in ex: print('  × [%s] %s(%s)… 除外: %s' % (e['event'], e['name'], e['city'] or '-', e['reason']))


def main():
    a = sys.argv[1:]; led = jl('開店閉店_控え.json', dict(last_run='', items={}))
    if '--list' in a:
        rows = sorted(led['items'].values(), key=lambda e: e['found'], reverse=True)[:30]; show(rows); return
    if '--daily' in a and led.get('last_run') == TODAY.isoformat():
        print('== 開店閉店.com: 今日は確認ずみ =='); return
    pages = int(a[a.index('--pages') + 1]) if '--pages' in a else 2
    new = []
    for url, title in list_items(pages):
        if url in led['items']: continue
        try: e = parse_article(url, title)
        except Exception as ex_: print('  ※記事が取れない', title, ex_); continue
        e['url'] = url; ok, why = judge(e); e['verdict'] = '採用' if ok else '除外'; e['reason'] = why
        led['items'][url] = e; new.append(e)
        if ok: push_board(e)
        time.sleep(2)
    led['last_run'] = TODAY.isoformat(); jw('開店閉店_控え.json', led)
    if new: show(new)
    else: print('== 開店閉店.com(新着): 0件 ==')


if __name__ == '__main__':
    main()
