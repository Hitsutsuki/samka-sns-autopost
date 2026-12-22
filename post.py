# -*- coding: utf-8 -*-
"""queue.json のうち、今日（日本時間）の分を Instagram に投稿する。

使い方:
  python3 post.py --dry-run [--date 2026-12-13]   投稿せずに、何を出すかだけ表示
  python3 post.py                                  本番（GitHub Actions から実行。19時まで待って投稿）
必要な環境変数（GitHub の Secrets に入れる）: IG_USER_ID, IG_ACCESS_TOKEN, MEDIA_BASE_URL
"""
import argparse, datetime, json, os, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

# トークンの種類で接続先を選ぶ: Instagramユーザートークン(IGで始まる)は graph.instagram.com、
# Facebook/システムユーザートークン(EAAで始まる)は graph.facebook.com。IG_API_BASE を設定すればそれを優先する
def api_base():
    if os.environ.get('IG_API_BASE'):
        return os.environ['IG_API_BASE'].rstrip('/')
    host = 'graph.instagram.com' if os.environ.get('IG_ACCESS_TOKEN', '').strip().startswith('IG') else 'graph.facebook.com'
    return f'https://{host}/v23.0'


JST = datetime.timezone(datetime.timedelta(hours=9))
MAX_WAIT = 5.5 * 3600  # GitHub の1回の実行は6時間まで


def due(queue, posted, today):
    return [q for q in queue if q['date'] == today and q['id'] not in posted]


def wait_sec(now, start):
    """19時（日本時間）までの秒数。19時を過ぎていれば0。遠すぎて待てなければ None（後の実行に任せる）。"""
    target = now.replace(hour=19, minute=0, second=0, microsecond=0)
    if now >= target:
        return 0
    s = (target - now).total_seconds()
    return s if s <= start else None


def call(method, path, **params):
    params['access_token'] = os.environ['IG_ACCESS_TOKEN'].strip()  # 貼り付け時の改行・空白を除く
    data = urllib.parse.urlencode(params).encode()
    url = f'{api_base()}/{path}'
    req = urllib.request.Request(url, data=data if method == 'POST' else None, method=method)
    if method == 'GET':
        req = urllib.request.Request(url + '?' + data.decode())
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        # トークンを含むURLは出さず、APIのエラー本文だけ出す
        raise SystemExit(f'API error {e.code} {path.split("?")[0]}: {e.read().decode()[:500]}')


def wait_ready(cid, tries=60):
    for _ in range(tries):
        st = call('GET', cid, fields='status_code')['status_code']
        if st == 'FINISHED':
            return
        if st in ('ERROR', 'EXPIRED'):
            raise SystemExit(f'container {cid} status {st}')
        time.sleep(10)
    raise SystemExit(f'container {cid} not ready')


def prepare(item, base, uid):
    """Instagram に素材を取り込ませる（まだ公開しない）。"""
    url = lambda m: f'{base.rstrip("/")}/media/{m}'
    if item['type'] == 'reel':
        tags = {'user_tags': json.dumps([{'username': u} for u in item['tags']])} if item.get('tags') else {}
        cid = call('POST', f'{uid}/media', media_type='REELS', video_url=url(item['media'][0]),
                   caption=item['caption'], share_to_feed='true', **tags)['id']
    else:
        # 1枚ずつ取り込みを待ってから次へ（一度に頼むと 12/14 投稿3の4枚目のように欠けることがあった）
        kids = []
        for m in item['media']:
            k = call('POST', f'{uid}/media', image_url=url(m), is_carousel_item='true')['id']
            wait_ready(k)
            kids.append(k)
            time.sleep(5)
        cid = call('POST', f'{uid}/media', media_type='CAROUSEL', children=','.join(kids),
                   caption=item['caption'])['id']
    wait_ready(cid)
    return cid


def publish(item, base, uid):
    cid = prepare(item, base, uid)
    return call('POST', f'{uid}/media_publish', creation_id=cid)['id']


def already_live(media, caption, since):
    """投稿はできたのに記録に失敗した場合、次の実行で二重に出さないための確認。"""
    ts = lambda m: datetime.datetime.strptime(m['timestamp'], '%Y-%m-%dT%H:%M:%S%z')
    return next((m['id'] for m in media if (m.get('caption') or '').strip() == caption.strip() and ts(m) >= since), None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--date')
    ap.add_argument('--check', action='store_true', help='投稿せずにトークンとアカウントだけ確認')
    a = ap.parse_args()
    if a.check:
        me = call('GET', os.environ['IG_USER_ID'].strip(), fields='username')
        print(f"OK: @{me.get('username')}")
    here = os.path.dirname(os.path.abspath(__file__))
    queue = json.load(open(os.path.join(here, 'queue.json'), encoding='utf-8'))
    ppath = os.path.join(here, 'posted.json')
    posted = json.load(open(ppath, encoding='utf-8'))
    today = a.date or datetime.datetime.now(JST).strftime('%Y-%m-%d')
    items = due(queue, posted, today)
    print(f'{today}: {len(items)} 件')
    if a.check:  # 今日の分を取り込ませて、動画とタグ付けが受け付けられるかだけ見る（公開しない）
        for it in items:
            prepare(it, os.environ['MEDIA_BASE_URL'], os.environ['IG_USER_ID'].strip())
            print(f"取り込みOK（未公開）: {it['id']} タグ付け: {it.get('tags')}")
        return
    if items and not a.dry_run:
        s = wait_sec(datetime.datetime.now(JST), MAX_WAIT)
        if s is None:
            print('19時まで遠いので、後の実行に任せます')
            return
        print(f'19時まで {s / 60:.0f} 分待ちます', flush=True)
        time.sleep(s)
        # 待っている間に予約が変わっていれば、それに従う
        subprocess.run(['git', 'pull', '-q', '--ff-only'], cwd=here, check=True)
        queue, posted = (json.load(open(os.path.join(here, f), encoding='utf-8')) for f in ('queue.json', 'posted.json'))
        items = due(queue, posted, today)
        since = datetime.datetime.now(JST).replace(hour=19, minute=0, second=0, microsecond=0)
    for it in items:
        print(f"- {it['id']} ({len(it['media'])} files)")
        if a.dry_run:
            print(it['caption'], '\nタグ付け:', it.get('tags'))
            continue
        live = call('GET', f"{os.environ['IG_USER_ID'].strip()}/media", fields='id,caption,timestamp', limit='10')['data']
        mid = already_live(live, it['caption'], since) or publish(it, os.environ['MEDIA_BASE_URL'], os.environ['IG_USER_ID'].strip())
        posted[it['id']] = {'media_id': mid, 'at': datetime.datetime.now(JST).isoformat(timespec='seconds')}
        json.dump(posted, open(ppath, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)  # 1件ごとに保存し二重投稿を防ぐ
        print(f'  投稿しました media_id={mid}')


def _selftest():
    q = [{'id': 'a', 'date': '2026-12-13'}, {'id': 'b', 'date': '2026-12-13'}, {'id': 'c', 'date': '2026-12-14'}]
    assert [x['id'] for x in due(q, {'a': {}}, '2026-12-13')] == ['b']
    assert due(q, {}, '2026-12-15') == []
    at = lambda h, m=0: wait_sec(datetime.datetime(2026, 12, 22, h, m, tzinfo=JST), MAX_WAIT)
    assert (at(18, 30), at(19), at(23), at(14), at(0)) == (1800, 0, 0, 18000, None)
    t0 = datetime.datetime(2026, 12, 22, 19, tzinfo=JST)
    m = [{'id': '1', 'caption': 'x', 'timestamp': '2026-12-22T10:01:00+0000'}, {'id': '2', 'caption': 'y', 'timestamp': '2026-12-21T19:40:00+0000'}]
    assert (already_live(m, 'x', t0), already_live(m, 'y', t0)) == ('1', None)


if __name__ == '__main__':
    _selftest()
    main()
