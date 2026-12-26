#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
今日は何の日スコープ: データ取得スクリプト

日本語版 Wikipedia の MediaWiki API から 366 日分の日付ページ
（「1月1日」〜「12月31日」、うるう日「2月29日」を含む）を取得し、
「記念日・年中行事」「できごと」「誕生日」「忌日」セクションを抽出して
data/m1.json 〜 data/m12.json（月ごとのデータ）を生成する。

あわせて六曜・旧暦を data/rokuyo/YYYY.json（10年ごと: 1900.json〜2100.json）に生成する（sxtwl が必要。
計算式 (旧暦月 + 旧暦日) % 6 は 2026年1月・12月の全日について
実在の暦サイト2件と全件一致を確認済み）。

再実行すると全データを再生成する。GitHub Actions から月1回実行される前提。

使い方: python3 tools/fetch_data.py
"""

import html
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


def api_get(params, retries=5):
    qs = urllib.parse.urlencode(params)
    req = urllib.request.Request(API + "?" + qs, headers={"User-Agent": UA})
    for attempt in range(retries):
        wait = 5 * (attempt + 1)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8"))
            if "error" not in data:
                return data
            reason = data["error"]
        except (OSError, ValueError) as e:
            reason = e
            if getattr(e, "code", None) == 429:   # アクセス制限
                value = (e.headers.get("Retry-After") or "").strip() if e.headers else ""
                wait = min(int(value), 300) if value.isdigit() else 60
        if attempt < retries - 1:
            print(f"再試行します（{wait}秒後）: {reason}", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(f"Wikipedia API の取得に失敗しました: {reason}")


def fetch_wikitexts(titles):
    """タイトル一覧のウィキテキストを {title: wikitext} で返す（50件ずつ）。"""
    out = {}
    for i in range(0, len(titles), 50):
        params = {
            "action": "query",
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "titles": "|".join(titles[i:i + 50]),
            "format": "json",
            "formatversion": "2",
        }
        cont = {}
        while True:   # 大きすぎる応答は分割されるので、続きを取り切る
            data = api_get({**params, **cont})
            for page in data.get("query", {}).get("pages", []):
                revs = page.get("revisions") or []
                if revs:
                    out[page["title"]] = revs[0]["slots"]["main"]["content"]
            time.sleep(0.5)
            cont = data.get("continue")
            if not cont:
                break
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


def expand_text_templates(text):
    """表示文を持つテンプレートを表示文に置き換える。

    {{仮リンク|表示名|en|English}} は日本語記事が無い項目への仮リンクで、
    表示名が本文そのもの。これを丸ごと落とすと誕生日・忌日の名前や
    出来事の題名が消えて「歌手」「『』が公開」のような項目になる。
    enlink / lang 系 / ruby / Val も同じく表示文・数値を残す。
    それ以外のテンプレートはそのまま返し、後段の strip_templates で落とす。
    """
    out = []
    i = 0
    while i < len(text):
        if not text.startswith("{{", i):
            out.append(text[i])
            i += 1
            continue
        depth = 0
        j = i
        while j < len(text):
            if text.startswith("{{", j):
                depth += 1
                j += 2
            elif text.startswith("}}", j):
                depth -= 1
                j += 2
                if depth == 0:
                    break
            else:
                j += 1
        if depth != 0:  # 閉じていないものはそのまま
            out.append(text[i:])
            break
        inner = text[i + 2:j - 2]
        # 最上位の | で引数を分ける（[[...|...]] や入れ子テンプレート内の | は除く）
        args, buf, d_t, d_l, k = [], [], 0, 0, 0
        while k < len(inner):
            if inner.startswith("{{", k):
                d_t += 1
                buf.append("{{")
                k += 2
            elif inner.startswith("}}", k):
                d_t -= 1
                buf.append("}}")
                k += 2
            elif inner.startswith("[[", k):
                d_l += 1
                buf.append("[[")
                k += 2
            elif inner.startswith("]]", k):
                d_l -= 1
                buf.append("]]")
                k += 2
            elif inner[k] == "|" and d_t == 0 and d_l == 0:
                args.append("".join(buf))
                buf = []
                k += 1
            else:
                buf.append(inner[k])
                k += 1
        args.append("".join(buf))
        name = args[0].strip()
        pos = [a for a in args[1:] if "=" not in a.split("[[")[0]]
        named = {}
        for a in args[1:]:
            m = re.match(r"\s*([A-Za-z_-]+)\s*=(.*)$", a, re.S)
            if m:
                named[m.group(1)] = m.group(2).strip()
        repl = None
        if name == "仮リンク":
            repl = named.get("label") or (pos[0].strip() if pos else "")
        elif name == "enlink":
            # {{enlink|記事名}} / {{enlink|記事名|表示名|es}} の両形
            repl = (pos[1].strip() if len(pos) > 1 and pos[1].strip()
                    else (pos[0].strip() if pos else ""))
        elif name == "lang":
            repl = pos[-1].strip() if pos else ""
        elif name.startswith("lang-"):
            repl = pos[0].strip() if pos else ""
        elif name == "ruby":
            repl = pos[0].strip() if pos else ""
        elif name in ("Val", "val"):
            unit = named.get("ul") or named.get("u") or ""
            repl = ((pos[0].strip() if pos else "") +
                    ((" " + unit) if unit else ""))
        elif name == "Squote":
            repl = pos[0].strip() if pos else ""
        if repl is None:
            out.append(text[i:j])
        else:
            out.append(expand_text_templates(repl))
        i = j
    return "".join(out)


def clean_text(text):
    t = text
    t = re.sub(r"<!--.*?-->", "", t)
    t = re.sub(r"<ref[^>]*/>", "", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t)
    t = expand_text_templates(t)
    t = strip_templates(t)

    def link_repl(m):
        inner = m.group(1)
        if re.match(r"(?i)(file|image|ファイル|画像|category|カテゴリ)\s*:", inner):
            return ""
        parts = inner.split("|")
        # 他言語版へのリンク [[:en:Foo]] は表示文が無ければ丸ごと落とす
        # （そのまま残すと「（:en:Foo）」が本文に出てしまう）
        if re.match(r":?[a-z]{2,3}(?:-[a-z]+)?:", parts[0]):
            return parts[-1] if len(parts) > 1 else ""
        return parts[-1] if len(parts) > 1 else parts[0]

    # 入れ子のリンク（ファイル画像のキャプション内リンクなど）は、内側から順に外す
    while True:
        t2 = re.sub(r"\[\[([^\[\]]+)\]\]", link_repl, t)
        if t2 == t:
            break
        t = t2
    t = re.sub(r"\[https?://[^\s\]]+\s+([^\]]+)\]", r"\1", t)
    t = re.sub(r"\[https?://[^\s\]]+\]", "", t)
    t = t.replace("'''", "").replace("''", "")
    t = re.sub(r"<[^>]+>", "", t)
    t = t.replace("&nbsp;", " ")
    # 半角の句読点・鉤括弧を全角に揃える
    t = (t.replace("､", "、").replace("｡", "。")
          .replace("｢", "「").replace("｣", "」"))
    # &amp; などのHTMLエンティティを戻す（GOLF&amp;MIKE → GOLF&MIKE）
    t = html.unescape(t)
    # 英語記事名だけの括弧（[[1985_Zona_Rosa_attacks]] のような残り）は落とす。
    # fromis_9 のような実名を消さないよう、アンダースコア2つ以上か年始まりに限る
    t = re.sub(r"\s*[（\(](?:\d{4}_[A-Za-z0-9_\-]+|[A-Za-z0-9]+(?:_[A-Za-z0-9\-]+){2,}|[A-Z][A-Za-z]+_[A-Za-z]+-[A-Za-z\-]+)[）\)]", "", t)
    t = t.replace("（、", "（").replace("、）", "）")
    # 国名テンプレートを落とした跡の「（・）」「（）」も落とす
    t = re.sub(r"[（\(][\s・、]*[）\)]", "", t)
    t = re.sub(r"\s+:\s+", ": ", t)
    # 括弧を落とした跡に残る「封筒 の特許」のような空白を詰める
    # （記念日の「名前 説明」の区切り空白を消さないよう、他言語リンクがあった文だけ）
    if re.search(r"\[\[:?[a-z]{2,3}:", text):
        t = re.sub(r"(?<=[\u3040-\u30ff\u4e00-\u9fff])\s+(?=[はがをにのへともら])", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    # 生没年の括弧表記を最頻形「（* 1934年）」「（+ 2023年）」に揃える
    t = re.sub(r"[（\(]\s*[*＊]\s*(\d{1,4})\s*年\s*[）\)]", r"（* \1年）", t)
    t = re.sub(r"[（\(]\s*[+＋]\s*(\d{1,4})\s*年\s*[）\)]", r"（+ \1年）", t)
    # リンクやテンプレートを落とした跡の句読点の連続・先頭記号を掃除する
    t = re.sub(r"。+", "。", t)
    t = re.sub(r"、+", "、", t)
    t = t.replace("、。", "。")
    t = re.sub(r"^[、。・：:）)ｰ\s]+", "", t)
    # 脚注番号の残り（「しゅっ[4]ぱつ[8]」など）を落とす
    t = re.sub(r"\[\d+\]", "", t)
    # 対応する開き括弧の無い「]」は Wikipedia 側の誤記なので落とす
    if t.count("]") > t.count("["):
        t = t.replace("]", "", t.count("]") - t.count("["))
    # 全角・半角が混ざった括弧を全角に揃える（「（DREAMCATCHER)」「(Ted Lapidus）」など）
    t = re.sub(r"（([^（）()]*)\)", r"（\1）", t)
    t = re.sub(r"\(([^（）()]*)）", r"（\1）", t)
    t = t.replace("（（", "（")
    # 末尾に開き括弧だけ残ったものは落とし、閉じ忘れは補う
    t = re.sub(r"（\s*$", "", t)
    diff = t.count("（") - t.count("）") - t.count(")")
    if diff > 0 and not t.endswith("。"):
        t += "）" * diff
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

# 「YYYY年」。Wikipedia 側の表記ゆれ（「1970 - …」「2011円 - …」）も年として拾う
YEAR_HEAD_RE = re.compile(r"^(紀元前)?\s*(\d{1,4})\s*(?:年|円(?=\s*[-–—])|(?=\s*[-–—]))")
SEP_RE = re.compile(r"^[\s\-–—:：・,、ｰ）)]+")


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
        text = rest if year is not None else t
        if not text.strip() or re.fullmatch(r"[、。・：:\s）)ｰ\-]+", text):
            continue  # 本文が空・記号だけの項目は載せない
        out.append({"year": year, "text": text})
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
        text = rest if year is not None else t
        if not text.strip() or re.fullmatch(r"[、。・：:\s）)ｰ\-]+", text):
            continue
        out.append({"year": year, "death": death, "text": text})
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
        text = rest if year is not None else t
        if not text.strip() or re.fullmatch(r"[、。・：:\s）)ｰ\-]+", text):
            continue
        out.append({"year": year, "birth": birth, "text": text})
    return out


# ---------- 六曜・旧暦 ----------

ROKUYO_FIRST_YEAR = 1900
ROKUYO_LAST_YEAR = 2100


def build_lunar_jst(y0, y1):
    """旧暦（日本時間）。国立天文台の暦と同じ考え方で計算する。
    ・月初 = 朔（新月）を含む日本時間の日
    ・冬至を含む月が11月。そこから順に数え、中気を含まない月が閏月（直前の月と同じ番号）
    ・規則で閏月が決まらない区間（2033年問題）だけは、中国式（sxtwl）の月番号で代用する
    （sxtwl は中国時間で朔・節気を判定し、閏月の位置も日本と食い違う年があるため、そのままは使えない）"""
    import bisect
    import sxtwl
    import astronomy
    from datetime import timezone
    jst = timezone(timedelta(hours=9))

    def jd(t):
        return t.Utc().replace(tzinfo=timezone.utc).astimezone(jst).date()

    chu = []
    for y in range(y0 - 1, y1 + 3):
        t0 = astronomy.Time.Make(y, 1, 1, 0, 0, 0)
        for lon in range(0, 360, 30):
            d = jd(astronomy.SearchSunLongitude(lon, t0, 366))
            if d.year == y:
                chu.append((d, lon))
    chu.sort()
    t = astronomy.Time.Make(y0 - 1, 10, 1, 0, 0, 0)
    starts = []
    while True:
        t = astronomy.SearchMoonPhase(0, t, 40)
        d = jd(t)
        if d.year > y1 + 2:
            break
        starts.append(d)
        t = t.AddDays(20)
    has = [[lon for d, lon in chu if starts[i] <= d < starts[i + 1]] for i in range(len(starts) - 1)]
    wint = [i for i, ls in enumerate(has) if 270 in ls]
    nums = [0] * len(starts)
    for k in range(len(wint) - 1):
        i, j = wint[k], wint[k + 1]
        nolead = [m for m in range(i + 1, j) if not has[m]]
        ok = (j - i == 12 and not nolead) or (j - i == 13 and len(nolead) == 1)
        n = 11
        for m in range(i, j):
            if m > i:
                if ok and not has[m]:
                    pass
                elif ok:
                    n = n % 12 + 1
                else:
                    q = starts[m] + timedelta(days=5)
                    n = sxtwl.fromSolar(q.year, q.month, q.day).getLunarMonth()
                    nums[m] = n
                    continue
            nums[m] = n

    def lunar(d):
        i = bisect.bisect_right(starts, d) - 1
        return nums[i], (d - starts[i]).days + 1
    return lunar


def build_rokuyo():
    """{年: {"YYYY-MM-DD": {"rokuyo", "lunar"}}} を返す（1900〜2100年）。
    sxtwl / astronomy-engine が無い環境では空 dict（六曜は表示しない）。"""
    try:
        lunar = build_lunar_jst(ROKUYO_FIRST_YEAR, ROKUYO_LAST_YEAR)
    except ImportError:
        print("sxtwl / astronomy-engine が無いため六曜データは生成しません", file=sys.stderr)
        return {}
    out = {}
    d = date(ROKUYO_FIRST_YEAR, 1, 1)
    end = date(ROKUYO_LAST_YEAR, 12, 31)
    while d <= end:
        lm, ld = lunar(d)
        out.setdefault(d.year, {})[d.isoformat()] = {
            "rokuyo": ROKUYO_NAMES[(lm + ld) % 6],
            "lunar": f"{lm}月{ld}日",
        }
        d += timedelta(days=1)
    return out


def write_rokuyo(rokuyo, rk_dir):
    """六曜を10年ごとのファイル（YYYY.json = YYYY〜YYYY+9年）に書き出す。
    以前の形式（年ごとのファイル）が残っていれば、ここで自動的に消す。"""
    rk_dir.mkdir(parents=True, exist_ok=True)
    groups = {}
    for year, part in rokuyo.items():
        groups.setdefault(year // 10 * 10, {}).update(part)
    for dec, part in groups.items():
        (rk_dir / f"{dec}.json").write_text(
            json.dumps(part, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    keep = {f"{dec}.json" for dec in groups}
    for f in rk_dir.glob("*.json"):
        if f.name not in keep:
            f.unlink()


def check_days(days, data_dir):
    """空の欄がある日や、前回から2割を超える減少があれば保存せず失敗させる。"""
    keys = ("events", "anniversaries", "births", "deaths")
    empty = [f"{d} {k}" for d, v in days.items() for k in keys if not v[k]]
    if empty:
        raise SystemExit(f"空の欄があるため保存しません: {empty[:10]}")
    old = {}
    for f in data_dir.glob("m*.json"):
        old.update(json.loads(f.read_text(encoding="utf-8")))
    for k in keys:
        before = sum(len(v.get(k, [])) for v in old.values())
        after = sum(len(v[k]) for v in days.values())
        if after < before * 0.8:
            raise SystemExit(f"{k} が {before} 件から {after} 件に減ったため保存しません")


def main():
    titles = []
    for month in range(1, 13):
        for day in range(1, MONTH_DAYS[month - 1] + 1):
            titles.append(f"{month}月{day}日")
    print(f"{len(titles)} 日分を取得します")
    texts = fetch_wikitexts(titles)
    missing = [t for t in titles if t not in texts]
    if missing:
        raise SystemExit(f"取得できなかったページがあるため保存しません: {missing[:10]}")

    days = {}
    for month in range(1, 13):
        for day in range(1, MONTH_DAYS[month - 1] + 1):
            title = f"{month}月{day}日"
            raw = extract_items(texts.get(title, ""))
            # Wikipedia 側で同じ項目が重複していることがあるので、完全一致は1件に絞る
            def dedupe(items):
                seen, uniq = set(), []
                for it in items:
                    key = json.dumps(it, ensure_ascii=False, sort_keys=True)
                    if key not in seen:
                        seen.add(key)
                        uniq.append(it)
                return uniq

            days[f"{month}-{day}"] = {
                "events": dedupe(parse_events(raw["events"])),
                "anniversaries": dedupe(raw["anniversaries"]),
                "births": dedupe(parse_births(raw["births"])),
                "deaths": dedupe(parse_deaths(raw["deaths"])),
            }

    rokuyo = build_rokuyo()

    data_dir = ROOT / "data"
    check_days(days, data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    # 表示は1日分だけなので、月ごとのファイルに分けて必要な月だけ読み込めるようにする
    for month in range(1, 13):
        part = {f"{month}-{day}": days[f"{month}-{day}"]
                for day in range(1, MONTH_DAYS[month - 1] + 1)}
        (data_dir / f"m{month}.json").write_text(
            json.dumps(part, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8")
    if rokuyo:
        write_rokuyo(rokuyo, data_dir / "rokuyo")

    totals = {k: sum(len(v[k]) for v in days.values())
              for k in ("events", "anniversaries", "births", "deaths")}
    print(f"完了: {len(days)} 日分 / {totals} / 六曜 {len(rokuyo)} 年分")


if __name__ == "__main__":
    main()
