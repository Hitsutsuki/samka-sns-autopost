# -*- coding: utf-8 -*-
"""queue.json のうち、今日（日本時間）の分を Instagram に投稿する。

使い方:
  python3 post.py --dry-run [--date 2026-12-13]   投稿せずに、何を出すかだけ表示
  python3 post.py                                  本番（GitHub Actions から毎日19時に実行）
必要な環境変数（GitHub の Secrets に入れる）: IG_USER_ID, IG_ACCESS_TOKEN, MEDIA_BASE_URL
"""
import argparse, datetime, json, os, sys, time, urllib.error, urllib.parse, urllib.request

# トークンの種類で接続先を選ぶ: Instagramユーザートークン(IGで始まる)は graph.instagram.com、
# Facebook/システムユーザートークン(EAAで始まる)は graph.facebook.com。IG_API_BASE を設定すればそれを優先する
def api_base():
    if os.environ.get('IG_API_BASE'):
        return os.environ['IG_API_BASE'].rstrip('/')
    host = 'graph.instagram.com' if os.environ.get('IG_ACCESS_TOKEN', '').strip().startswith('IG') else 'graph.facebook.com'
    return f'https://{host}/v23.0'


JST = datetime.timezone(datetime.timedelta(hours=9))


def due(queue, posted, today):
    return [q for q in queue if q['date'] == today and q['id'] not in posted]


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


def publish(item, base, uid):
    url = lambda m: f'{base.rstrip("/")}/media/{m}'
    if item['type'] == 'reel':
        cid = call('POST', f'{uid}/media', media_type='REELS', video_url=url(item['media'][0]),
                   caption=item['caption'], share_to_feed='true')['id']
    else:
        kids = [call('POST', f'{uid}/media', image_url=url(m), is_carousel_item='true')['id'] for m in item['media']]
        for k in kids:
            wait_ready(k)
        cid = call('POST', f'{uid}/media', media_type='CAROUSEL', children=','.join(kids),
                   caption=item['caption'])['id']
    wait_ready(cid)
    return call('POST', f'{uid}/media_publish', creation_id=cid)['id']


def verify(mid, tries=6):
    """投稿後、Instagram 側の画像・動画が実際に読めるか確かめる（12/14 投稿3の4枚目が表示されなかったため）"""
    for _ in range(tries):
        d = call('GET', mid, fields='media_type,media_url,children{media_type,media_url}')
        items = d.get('children', {}).get('data') or [d]
        bad = []
        for i, c in enumerate(items, 1):
            try:
                req = urllib.request.Request(c['media_url'], headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req, timeout=60) as r:
                    n = len(r.read(4096))
                    if n < 2048:
                        bad.append(i)
            except Exception as e:  # URL はログ（公開）に出さない
                print(f'  {i}枚目: {type(e).__name__} {getattr(e, "code", "")} media_url={"あり" if c.get("media_url") else "なし"}')
                bad.append(i)
        if not bad:
            return
        time.sleep(30)
    raise SystemExit(f'投稿 {mid} の {bad} 枚目が Instagram 上で表示されません。アプリで確認してください')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--date')
    ap.add_argument('--check', action='store_true', help='投稿せずにトークンとアカウントだけ確認')
    a = ap.parse_args()
    if a.check:
        me = call('GET', os.environ['IG_USER_ID'].strip(), fields='username')
        print(f"OK: @{me.get('username')}")
        last = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'posted.json'), encoding='utf-8'))
        if last:
            k = list(last)[-1]
            print(f'直近の投稿 {k} の表示を確認します')
            verify(last[k]['media_id'], tries=1)
            print('  表示を確認しました')
        return
    here = os.path.dirname(os.path.abspath(__file__))
    queue = json.load(open(os.path.join(here, 'queue.json'), encoding='utf-8'))
    ppath = os.path.join(here, 'posted.json')
    posted = json.load(open(ppath, encoding='utf-8'))
    today = a.date or datetime.datetime.now(JST).strftime('%Y-%m-%d')
    items = due(queue, posted, today)
    print(f'{today}: {len(items)} 件')
    for it in items:
        print(f"- {it['id']} ({len(it['media'])} files)")
        if a.dry_run:
            print(it['caption'])
            continue
        mid = publish(it, os.environ['MEDIA_BASE_URL'], os.environ['IG_USER_ID'].strip())
        posted[it['id']] = {'media_id': mid, 'at': datetime.datetime.now(JST).isoformat(timespec='seconds')}
        json.dump(posted, open(ppath, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)  # 1件ごとに保存し二重投稿を防ぐ
        print(f'  投稿しました media_id={mid}')
        verify(mid)
        print('  表示を確認しました')


def _selftest():
    q = [{'id': 'a', 'date': '2026-12-13'}, {'id': 'b', 'date': '2026-12-13'}, {'id': 'c', 'date': '2026-12-14'}]
    assert [x['id'] for x in due(q, {'a': {}}, '2026-12-13')] == ['b']
    assert due(q, {}, '2026-12-15') == []


if __name__ == '__main__':
    _selftest()
    main()
