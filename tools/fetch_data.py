#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
今日は何の日スコープ: データ取得スクリプト

日本語版 Wikipedia の MediaWiki API から 366 日分の日付ページ
（「1月1日」〜「12月31日」、うるう日「2月29日」を含む）を取得し、
「記念日・年中行事」「できごと」「誕生日」「忌日」セクションを抽出して
data/days.json と dataset.js（file:// プレビュー用）を生成する。

あわせて六曜・旧暦を data/rokuyo.json に生成する（sxtwl が必要。
計算式 (旧暦月 + 旧暦日) % 6 は 2026年1月・12月の全日について
実在の暦サイト2件と全件一致を確認済み）。

再実行すると全データを再生成する。GitHub Actions から月1回実行される前提。

使い方: python3 tools/fetch_data.py
"""

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

API = "https://ja.wikipedia.org/w/api.php"
UA = "DayScope/1.0 (https://daigorou-addon.github.io/; data fetcher)"
ROOT = Path(__file__).resolve().parent.parent

MONTH_DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
SECTION_MAP = {
    "できごと": "events",
    "出来事": "events",
    "記念日・年中行事": "anniversaries",
    "誕生日": "births",
    "忌日": "deaths",
}
ROKUYO_NAMES = ["大安", "赤口", "先勝", "友引", "先負", "仏滅"]


def api_get(params):
    qs = urllib.parse.urlencode(params)
    req = urllib.request.Request(API + "?" + qs, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_wikitexts(titles):
    """タイトル一覧のウィキテキストを {title: wikitext} で返す（50件ずつ）。"""
    out = {}
    for i in range(0, len(titles), 50):
        batch = titles[i:i + 50]
        data = api_get({
            "action": "query",
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "titles": "|".join(batch),
            "format": "json",
            "formatversion": "2",
        })
        for page in data.get("query", {}).get("pages", []):
            revs = page.get("revisions") or []
            if revs:
                out[page["title"]] = revs[0]["slots"]["main"]["content"]
        time.sleep(0.3)
    return out


# ---------- ウィキテキスト整形 ----------

def strip_templates(text):
    """{{...}} テンプレートを（入れ子対応で）除去する。"""
    out = []
    depth = 0
    i = 0
    while i < len(text):
        if text.startswith("{{", i):
            depth += 1
            i += 2
        elif text.startswith("}}", i) and depth > 0:
            depth -= 1
            i += 2
        else:
            if depth == 0:
                out.append(text[i])
            i += 1
    return "".join(out)


def clean_text(text):
    t = text
    t = re.sub(r"<!--.*?-->", "", t)
    t = re.sub(r"<ref[^>]*/>", "", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t)
    t = strip_templates(t)

    def link_repl(m):
        inner = m.group(1)
        if re.match(r"(?i)(file|image|ファイル|画像|category|カテゴリ)\s*:", inner):
            return ""
        parts = inner.split("|")
        return parts[-1] if len(parts) > 1 else parts[0]

    t = re.sub(r"\[\[([^\[\]]+)\]\]", link_repl, t)
    t = re.sub(r"\[https?://[^\s\]]+\s+([^\]]+)\]", r"\1", t)
    t = re.sub(r"\[https?://[^\s\]]+\]", "", t)
    t = t.replace("'''", "").replace("''", "")
    t = re.sub(r"<[^>]+>", "", t)
    t = t.replace("&nbsp;", " ")
    t = re.sub(r"[（\(]\s*[）\)]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


HEADING_RE = re.compile(r"^(=+)\s*(.+?)\s*\1\s*$")
ITEM_RE = re.compile(r"^\*(?!\*)\s?(.*)$")
CONT_RE = re.compile(r"^(?:\*[:：]|[:：])\s?(.*)$")


def split_sections(wikitext):
    """[(見出し, レベル, [本文行...]), ...] に分解する。"""
    sections = []
    current = None
    for line in wikitext.split("\n"):
        m = HEADING_RE.match(line.strip())
        if m:
            current = [clean_text(m.group(2)), len(m.group(1)), []]
            sections.append(current)
        elif current is not None:
            current[2].append(line)
    return sections


def extract_items(wikitext):
    """対象セクションの箇条書き項目を抽出する。"""
    result = {"events": [], "anniversaries": [], "births": [], "deaths": []}
    current_key = None
    skip_sub = False
    for heading, level, lines in split_sections(wikitext):
        if level <= 2:
            current_key = SECTION_MAP.get(heading)
            skip_sub = False
        if current_key is None:
            continue
        if level >= 3:
            # 「フィクションの事象」サブセクションは除外
            skip_sub = "フィクション" in heading
            if skip_sub:
                continue
        if skip_sub:
            continue
        for line in lines:
            line = line.strip()
            cm = CONT_RE.match(line)
            if cm and result[current_key]:
                # 「*: 説明」のような継続行は直前の項目に結合する
                text = clean_text(cm.group(1))
                if text:
                    result[current_key][-1] += " " + text
                continue
            m = ITEM_RE.match(line)
            if m:
                text = clean_text(m.group(1))
                if text:
                    result[current_key].append(text)
    return result


# ---------- 年の取り出し ----------

YEAR_HEAD_RE = re.compile(r"^(紀元前)?\s*(\d{1,4})\s*年")
SEP_RE = re.compile(r"^[\s\-–—:：・,、]+")


def parse_year_head(text):
    """先頭の「YYYY年」を取り出す。(year, 残りテキスト) を返す。
    紀元前は負数。見つからなければ (None, 元テキスト)。"""
    m = YEAR_HEAD_RE.match(text)
    if not m:
        return None, text
    year = int(m.group(2))
    if m.group(1):
        year = -year
    rest = text[m.end():]
    # 直後の（…）は元号・旧暦注記なので落とす
    rest = re.sub(r"^[（\(][^）\)]*[）\)]", "", rest)
    rest = SEP_RE.sub("", rest)
    return year, rest


def parse_events(texts):
    out = []
    for t in texts:
        year, rest = parse_year_head(t)
        out.append({"year": year, "text": rest if year is not None else t})
    return out


def parse_births(texts):
    out = []
    for t in texts:
        year, rest = parse_year_head(t)
        death = None
        m = (re.search(r"[（\(]\s*[+＋]\s*(\d{1,4})\s*年", t)
             or re.search(r"(\d{1,4})\s*年(?:没|逝去)", t))
        if m:
            death = int(m.group(1))
        out.append({"year": year, "death": death,
                    "text": rest if year is not None else t})
    return out


def parse_deaths(texts):
    out = []
    for t in texts:
        year, rest = parse_year_head(t)
        birth = None
        m = (re.search(r"[（\(]\s*[*＊]\s*(\d{1,4})\s*年", t)
             or re.search(r"(\d{1,4})\s*年生", t))
        if m:
            birth = int(m.group(1))
        out.append({"year": year, "birth": birth,
                    "text": rest if year is not None else t})
    return out


# ---------- 六曜・旧暦 ----------

def build_rokuyo():
    """実行年の前年1月1日〜翌々年12月31日の六曜・旧暦を返す。
    sxtwl が無い環境では空 dict（六曜は表示しない）。"""
    try:
        import sxtwl
    except ImportError:
        print("sxtwl が無いため六曜データは生成しません", file=sys.stderr)
        return {}
    out = {}
    today = date.today()
    d = date(today.year - 1, 1, 1)
    end = date(today.year + 2, 12, 31)
    while d <= end:
        lunar = sxtwl.fromSolar(d.year, d.month, d.day)
        lm, ld = lunar.getLunarMonth(), lunar.getLunarDay()
        out[d.isoformat()] = {
            "rokuyo": ROKUYO_NAMES[(lm + ld) % 6],
            "lunar": f"{lm}月{ld}日",
        }
        d += timedelta(days=1)
    return out


def main():
    titles = []
    for month in range(1, 13):
        for day in range(1, MONTH_DAYS[month - 1] + 1):
            titles.append(f"{month}月{day}日")
    print(f"{len(titles)} 日分を取得します")
    texts = fetch_wikitexts(titles)
    missing = [t for t in titles if t not in texts]
    if missing:
        print(f"取得できなかったページ: {missing}", file=sys.stderr)

    days = {}
    for month in range(1, 13):
        for day in range(1, MONTH_DAYS[month - 1] + 1):
            title = f"{month}月{day}日"
            raw = extract_items(texts.get(title, ""))
            days[f"{month}-{day}"] = {
                "events": parse_events(raw["events"]),
                "anniversaries": raw["anniversaries"],
                "births": parse_births(raw["births"]),
                "deaths": parse_deaths(raw["deaths"]),
            }

    payload = {"generated": date.today().isoformat(), "days": days}
    rokuyo = build_rokuyo()

    data_dir = ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "days.json").write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")
    (data_dir / "rokuyo.json").write_text(
        json.dumps(rokuyo, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")
    with open(ROOT / "dataset.js", "w", encoding="utf-8") as f:
        f.write("var DAYSCOPE_DAYS = ")
        f.write(json.dumps(payload, ensure_ascii=False))
        f.write(";\nvar DAYSCOPE_ROKUYO = ")
        f.write(json.dumps(rokuyo, ensure_ascii=False))
        f.write(";\n")

    totals = {k: sum(len(v[k]) for v in days.values())
              for k in ("events", "anniversaries", "births", "deaths")}
    print(f"完了: {len(days)} 日分 / {totals} / 六曜 {len(rokuyo)} 日分")


if __name__ == "__main__":
    main()
