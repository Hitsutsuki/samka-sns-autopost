# SamKa Instagram 自動投稿

`queue.json` に載っている投稿を、その日の19時（日本時間）に @samka_app へ自動で投稿します。

- `media/`：投稿する画像（JPEG）とリール動画。GitHub Pages で公開し、Instagram はここから読み込みます
- `queue.json`：日付・形式（carousel / reel）・素材・概要欄。ここに載せる＝代表が承認したもの
- `posted.json`：投稿済みの記録。同じ投稿を二度出さないために使います
- `post.py`：投稿の本体。`python3 post.py --dry-run --date 2026-12-13` で、投稿せずに中身を確認できます
- X は自動にしていません（API が有料のため。代表が X の予約投稿機能で予約する）

## 最初の準備（代表）

1. @samka_app をプロアカウント（ビジネスまたはクリエイター）にする
2. Meta for Developers（developers.facebook.com）でアプリを作り、「Instagram API（Instagramログイン）」を追加して @samka_app をつなぐ
3. 権限 `instagram_business_basic` と `instagram_business_content_publish` で長期アクセストークン（60日有効）を発行する
4. このリポジトリの Settings → Secrets and variables → Actions に次の2つを登録する（トークンはチャットに貼らない）
   - `IG_USER_ID`：Instagram のユーザーID
   - `IG_ACCESS_TOKEN`：長期アクセストークン
5. Actions タブで「instagram-autopost」を開き、Run workflow を押す。「確認だけ」にチェックが入ったまま実行すると、投稿せずにトークンとアカウント名だけ確認できる（ログに「OK: @samka_app」と出れば準備完了）。チェックを外すと、その日の分を投稿する

## 注意

- トークンは60日で切れます。期限前に発行し直して Secret を差し替えてください
- その日の実行が失敗した投稿は、翌日には自動で出し直しません。Actions のメール通知を見て、Run workflow で出し直すか日付を直してください
- 投稿を止めたいときは、Actions タブでワークフローを Disable にします
