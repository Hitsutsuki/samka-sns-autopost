# SamKa Instagram 自動投稿

`queue.json` に載っている投稿を、その日の19時（日本時間）に @samka_app へ自動で投稿します。GitHub の定時実行は数時間遅れることがあるため、1時間おきに起動し、19時までの5時間半以内に始まった回が19時まで待って投稿します。リールは `tags` にユーザー名を書くとタグ付けします。

- `media/`：投稿する画像（JPEG）とリール動画。GitHub Pages で公開し、Instagram はここから読み込みます
- `queue.json`：日付・形式（carousel / reel）・素材・概要欄。ここに載せる＝代表が承認したもの
- `posted.json`：投稿済みの記録。同じ投稿を二度出さないために使います
- `post.py`：投稿の本体。`python3 post.py --dry-run --date 2026-12-13` で、投稿せずに中身を確認できます
- X は自動にしていません（API が有料のため。代表が X の予約投稿機能で予約する）

## 最初の準備（代表）

1. @samka_app をプロアカウント（ビジネスまたはクリエイター）にする
2. Meta for Developers（developers.facebook.com）でアプリを作り、ユースケース「Instagramでメッセージとコンテンツを管理」を追加して、SamKaのビジネスポートフォリオ（samka_app）に紐づける。新しいアプリでは「Instagramログイン」方式は選べないため、「統合ログイン（Unified login）」の設定を使う
3. @samka_app をInstagramテスターとして追加・承認し、「トークンを生成」でアクセストークンを発行する（post.py はトークンの種類を見て接続先を自動で選ぶ）
4. このリポジトリの Settings → Secrets and variables → Actions に次の2つを登録する（トークンはチャットに貼らない）
   - `IG_USER_ID`：@samka_app の Instagram ビジネスアカウントID
   - `IG_ACCESS_TOKEN`：発行したアクセストークン
5. Actions タブで「instagram-autopost」を開き、Run workflow を押す。「確認だけ」にチェックが入ったまま実行すると、投稿せずにトークンとアカウント名だけ確認できる（ログに「OK: @samka_app」と出れば準備完了）。チェックを外すと、その日の分を投稿する

## 注意

- トークンの有効期限は発行画面の表示に従います。期限があるもの（Instagramユーザートークンは60日）は、期限前に発行し直して Secret を差し替えてください
- その日の実行が失敗した投稿は、翌日には自動で出し直しません。Actions のメール通知を見て、Run workflow で出し直すか日付を直してください
- 投稿を止めたいときは、Actions タブでワークフローを Disable にします
