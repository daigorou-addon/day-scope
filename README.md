# 今日は何の日スコープ

その日の記念日・出来事・生まれた人・亡くなった人を、366日分まとめた個人運営のサイトです。
データ出典: 日本語版 Wikipedia（CC BY-SA 4.0）。月1回、GitHub Actions で自動更新します。

公開先: https://daigorou-addon.github.io/day-scope/

## アップロード手順

1. GitHub でリポジトリ `day-scope` を新規作成します（Public）。
2. このフォルダ（dayscope）の中身を、リポジトリのルートにそのままアップロードします。
   - 本番版は `data/days.json` を読み込んで表示します。パソコン上で直接開いた
     （file://）場合は `dataset.js` から読み込むので、そのまま表示確認もできます。
3. リポジトリの Settings → Pages で、公開元を `main` ブランチのルートに設定します。

## 自動更新（GitHub Actions）の設定手順

GitHub の Web アップロードでは、隠しフォルダ（`.github`）がアップロードできません。
そのため、ワークフローは Actions タブから作成してください。

1. リポジトリの「Actions」タブを開きます。
2. 「New workflow」→「set up a workflow yourself」を選びます。
3. ファイル名を `update.yml` にして、同梱の `.github/workflows/update.yml` と
   同じ内容を貼り付けてコミットします。
   （このZIPの中に `.github/workflows/update.yml` が入っているので、手元で開いて
   内容をコピーしても同じです。パソコンの設定によっては隠しフォルダが見えない
   場合があります。）
4. 以後は毎月1日に Wikipedia からデータを取り直し、差分がある時だけ自動で
   コミットされます。Actions タブの「Update data」から手動実行もできます。

## ファイル構成

- `index.html` / `terms.html` / `privacy.html` — ページ本体
- `assets/` — 表示用 CSS・JS
- `data/days.json` / `data/rokuyo.json` — 記念日データと六曜データ
- `dataset.js` — file:// で開いた時用のデータ（内容は data/ と同じ。自動更新で一緒に更新されます）
- `tools/fetch_data.py` — Wikipedia API からデータを取得するスクリプト（Actions が使用）
- `og-image.png` — SNS 共有用の画像
- `favicon.svg` / `favicon-32.png` / `apple-touch-icon.png` — ファビコン
