# 今日は何の日スコープ

**👉 [サイトを開く](https://daigorou-addon.github.io/day-scope/)**

「今日は何の日？」を調べられるサイトです。1年366日分について、その日の記念日・年中行事、歴史上の出来事、その日に生まれた人・亡くなった人をまとめています。

## できること

- 開くと今日の日付が表示されます。前日・翌日ボタン、カレンダー、日付の直接指定で移動できます
- 出来事には「○年前」が付きます
- 六曜（大安・赤口など）、旧暦、干支も表示します（1900〜2100年分）
- 「この日に生まれた人」と「この日に亡くなった人」はタブで切り替えて見られます
- ダーク／ライトの表示切替ができます

## データについて

- 出典は Wikipedia 日本語版（CC BY-SA 4.0）です。毎月1回、自動で取り直しています
- 個人が運営する無料サイトです

## リンク

- [Daigorou-Tools](https://daigorou-addon.github.io/daigorou-tools/)
- 開発を応援してくださる方は [Support Me](https://buymeacoffee.com/daigorou) からどうぞ

Copyright (C) daigorou-tools. All rights reserved.

---

## 運用メモ

- GitHub Pages で公開しています。データは `data/` 配下の JSON（出来事などは月別、六曜は年別）です
- 自動更新は Actions の「Update data」が毎月1日に実行され、差分がある時だけコミットします
