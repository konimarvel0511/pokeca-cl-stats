"""シティリーグ週報を site/data の集計から作り、Discord の Webhook に投稿する。

  python scraper/post_weekly.py --dry-run              文面を表示するだけ
  python scraper/post_weekly.py                        投稿する（環境変数 DISCORD_WEBHOOK_URL が必要）
  python scraper/post_weekly.py --today 2026-12-23     基準日を指定する

標準ライブラリだけで動く。
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "site" / "data"
JST = timezone(timedelta(hours=9))
UNKNOWN = "未取得"
MIN_DECK_TOTAL = 10   # 伸びた／落ちたデッキに載せる、両週合計の最低件数
MIN_CARD_DECKS = 20   # 注目カードに載せる、今週の最低採用デッキ数
MAX_CHARS = 2000      # Discord の1投稿の上限
WEBHOOK = re.compile(r"https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[\w-]+")


class NoReport(Exception):
    """週報を作れない理由"""


def esc(s):
    return re.sub(r"([\\*_~`|>])", r"\\\1", s)


def pt(x):
    return "±0.0pt" if abs(x) < 0.05 else f"{x:+.1f}pt"


def week_stats(res, start):
    lo, hi = start.isoformat(), (start + timedelta(days=6)).isoformat()
    ids = {i for i, e in enumerate(res["events"]) if lo <= e[0] <= hi}
    rows = [r for r in res["rows"] if r[0] in ids]
    name = res["archetypes"]
    decks = Counter(name[r[2]] for r in rows)
    unknown = decks.pop(UNKNOWN, 0)
    wins = Counter(name[r[2]] for r in rows if r[1] == 1)
    wins.pop(UNKNOWN, None)
    return {"events": len(ids), "rows": len(rows), "decks": decks,
            "total": sum(decks.values()), "unknown": unknown, "wins": wins}


def rising_cards(dem, this, prev):
    weeks = dem["weeks"]
    if this.isoformat() not in weeks or prev.isoformat() not in weeks:
        return []
    i, j = weeks.index(this.isoformat()), weeks.index(prev.isoformat())
    di, dj = dem["decks"][i], dem["decks"][j]
    if not di or not dj:
        return []
    out = [(c[0], 100 * c[3][j] / dj, 100 * c[3][i] / di)
           for c in dem["cards"] if not c[4] and c[3][i] >= MIN_CARD_DECKS]
    out = [c for c in out if c[2] - c[1] >= 0.05]
    return sorted(out, key=lambda c: c[1] - c[2])[:5]


def build(res, dem, today):
    this = today - timedelta(days=today.weekday() + 7)   # 直前の月〜日
    prev = this - timedelta(days=7)
    a, b = week_stats(res, this), week_stats(res, prev)
    end = this + timedelta(days=6)
    if not a["events"] or not a["total"]:
        raise NoReport(f"{this}〜{end} の大会データがありません")

    def share(s, d):
        return 100 * s["decks"][d] / s["total"] if s["total"] else 0.0

    has_prev = b["total"] > 0
    diff = {d: share(a, d) - share(b, d) for d in set(a["decks"]) | set(b["decks"])}

    def md(d):
        return f"{d.month}/{d.day}"

    L = []
    updated = datetime.strptime(res["updated"][:10], "%Y-%m-%d").date()
    if (today - updated).days >= 3 or a["events"] * 2 < b["events"]:
        L += ["⚠️ データが途中の可能性あり", ""]
    L += [f"**【ポケカ シティリーグ週報】{md(this)}〜{md(end)}**",
          f"大会数：{a['events']}（前週{b['events']}）",
          f"入賞デッキ：{a['rows']:,}（前週{b['rows']:,}）"]
    if a["unknown"]:
        L.append(f"※デッキ未取得{a['unknown']}件はシェアの計算から除外")

    L += ["", "**■ TOP16内シェア 上位8" + ("（前週比）**" if has_prev else "**")]
    top = sorted(a["decks"].items(), key=lambda x: (-x[1], x[0]))
    for n, (d, _) in enumerate(top[:8], 1):
        L.append(f"{n}. {esc(d)} {share(a, d):.1f}%" + (f"（{pt(diff[d])}）" if has_prev else ""))

    wins = sorted(a["wins"].items(), key=lambda x: (-x[1], x[0]))
    if wins:
        L += ["", "**■ 優勝数 上位3**"]
        for d, w in wins[:3]:
            L.append(f"{esc(d)} {w}回" + (f"（前週{b['wins'][d]}）" if has_prev else ""))

    if has_prev:
        big = [d for d in diff if a["decks"][d] + b["decks"][d] >= MIN_DECK_TOTAL]
        up = sorted((d for d in big if diff[d] >= 0.05), key=lambda d: -diff[d])[:3]
        down = sorted((d for d in big if diff[d] <= -0.05), key=lambda d: diff[d])[:3]
        for title, ds in (("伸びたデッキ", up), ("落ちたデッキ", down)):
            if ds:
                L += ["", f"**■ {title}**"]
                L += [f"{esc(d)} {pt(diff[d])}（{b['decks'][d]}→{a['decks'][d]}件）" for d in ds]

    cards = rising_cards(dem, this, prev)
    if cards:
        L += ["", "**■ 注目カード（採用率の伸び）**"]
        L += [f"{esc(c)} {p:.1f}→{q:.1f}%（{pt(q - p)}）" for c, p, q in cards]

    two = [d for d, _ in top[:2]]
    s2 = f"上位{len(two)}デッキで入賞の{sum(share(a, d) for d in two):.1f}%"
    if has_prev:
        s2 += f"（同じデッキの前週は{sum(share(b, d) for d in two):.1f}%）"
    L += ["", "**■ ひとこと**", s2 + "。"]
    if wins:
        lead = [d for d, w in wins if w == wins[0][1]]
        if len(lead) <= 3:
            L.append(f"最多優勝は{'・'.join(esc(d) for d in lead)}（{wins[0][1]}回）でした。")

    L += ["", "※入賞デッキ（TOP16）のみの集計。デッキ名は自動分類です", "データ元: ポケカブック"]
    text = "\n".join(L)
    if len(text) > MAX_CHARS:
        raise NoReport(f"文面が{len(text)}字で、Discord の上限{MAX_CHARS}字を超えました")
    return text


def post(url, text):
    if not WEBHOOK.fullmatch(url):
        raise NoReport("DISCORD_WEBHOOK_URL が未登録か、Discord のウェブフックURLの形ではありません")
    body = json.dumps({"content": text, "allowed_mentions": {"parse": []}}).encode()
    # User-Agent を付けないと Discord 側で拒否される
    req = urllib.request.Request(url + "?wait=true", data=body, headers={
        "Content-Type": "application/json", "User-Agent": "pokeca-cl-stats-weekly/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30):
            pass
    except urllib.error.HTTPError as e:
        hint = "（ウェブフックが削除されたか、URLが違います）" if e.code in (401, 404) else ""
        raise NoReport(f"Discord がエラーを返しました: HTTP {e.code}{hint}") from None
    except OSError as e:
        raise NoReport(f"Discord に接続できませんでした: {type(e).__name__}") from None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--today", type=date.fromisoformat, default=datetime.now(JST).date())
    args = ap.parse_args()
    try:
        res = json.loads((DATA / "results.json").read_text(encoding="utf-8"))
        dem = json.loads((DATA / "demand.json").read_text(encoding="utf-8"))
        text = build(res, dem, args.today)
        print(text)
        if args.dry_run:
            print("\n--- 確認のみ。投稿していません ---")
        else:
            post(os.environ.get("DISCORD_WEBHOOK_URL", "").strip(), text)
            print("\n--- 投稿しました ---")
    except NoReport as e:
        sys.exit(f"投稿しませんでした: {e}")


if __name__ == "__main__":
    main()
