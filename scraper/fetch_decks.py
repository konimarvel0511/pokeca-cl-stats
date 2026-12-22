"""公式サイトのデッキページから、カード名・枚数・種別を取得してキャッシュする。

公式デッキページの読み取り方（上から順に試す）:
 1. 隠しinput deck_pke / deck_gds / deck_tool / deck_tech / deck_sup / deck_sta / deck_ene / deck_ajs
    値は「カードID_枚数_番号-カードID_枚数_番号…」、カード名は
    スクリプト内の PCGDECK.searchItemNameAlt[ID]='名前' から引く
 2. 表示済みHTMLの「画像alt + N枚」
 3. （Playwrightが入っていれば）ブラウザで描画して 2 と同じ読み取り
"""
from __future__ import annotations

import re
import sys

from bs4 import BeautifulSoup

from common import DECK_URL, DECKS_FILE, EVENTS_FILE, MAX_DECKS_PER_RUN, get, load_json, save_json

CATS = {"pke": "ポケモン", "gds": "グッズ", "tool": "ポケモンのどうぐ", "tech": "わざマシン",
        "sup": "サポート", "sta": "スタジアム", "ene": "エネルギー", "ajs": "ACE SPEC"}
NAME_RE = re.compile(r"PCGDECK\.searchItemName(?:Alt)?\[(\d+)\]\s*=\s*['\"]([^'\"]*)['\"]")
COUNT_RE = re.compile(r"(\d+)\s*枚")


def parse_hidden(html: str) -> list[list] | None:
    soup = BeautifulSoup(html, "lxml")
    names: dict[str, str] = {}
    for cid, nm in NAME_RE.findall(html):
        names.setdefault(cid, nm)  # Alt（正式名）が先に来ない場合もあるので最初を優先
    for cid, nm in re.findall(r"PCGDECK\.searchItemNameAlt\[(\d+)\]\s*=\s*['\"]([^'\"]*)['\"]", html):
        names[cid] = nm
    cards = []
    for key, cat in CATS.items():
        inp = soup.find("input", attrs={"id": f"deck_{key}"}) or soup.find("input", attrs={"name": f"deck_{key}"})
        if not inp or not inp.get("value"):
            continue
        for part in inp["value"].split("-"):
            bits = part.split("_")
            if len(bits) < 2 or not bits[1].isdigit():
                continue
            cid, n = bits[0], int(bits[1])
            cards.append([names.get(cid, f"#{cid}"), n, cat])
    return cards or None


def parse_rendered(html: str) -> list[list] | None:
    soup = BeautifulSoup(html, "lxml")
    cards = []
    for table in soup.find_all("table"):
        img = table.find("img", alt=True)
        m = COUNT_RE.search(table.get_text(" ", strip=True))
        if img and m:
            cards.append([img["alt"].strip(), int(m.group(1)), None])
    return cards or None


def render_with_browser(url: str) -> str | None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        page.goto(url, wait_until="networkidle", timeout=60000)
        html = page.content()
        b.close()
        return html


def fetch_deck(deck_id: str) -> list[list] | None:
    url = DECK_URL.format(deck_id)
    html = get(url)
    cards = parse_hidden(html) or parse_rendered(html)
    if not cards:
        rendered = render_with_browser(url)
        if rendered:
            cards = parse_hidden(rendered) or parse_rendered(rendered)
    if cards and sum(c[1] for c in cards) < 40:  # 読み取り失敗とみなす
        return None
    return cards


def main() -> None:
    events = load_json(EVENTS_FILE, [])
    decks = load_json(DECKS_FILE, {})
    # 新しい大会から優先して取得
    wanted = []
    for ev in sorted(events, key=lambda e: e["date"], reverse=True):
        for pl in ev["placements"]:
            d = pl.get("deck")
            if d and d not in decks and d not in wanted:
                wanted.append(d)
    print(f"{len(wanted)} decks missing; fetching up to {MAX_DECKS_PER_RUN}")
    fails = 0
    for i, d in enumerate(wanted[:MAX_DECKS_PER_RUN]):
        try:
            cards = fetch_deck(d)
        except FileNotFoundError:
            decks[d] = None  # 削除済みデッキ
            continue
        except Exception as e:  # noqa: BLE001
            print(f"  ! {d}: {e}", file=sys.stderr)
            fails += 1
            if fails >= 20:
                print("too many failures, stopping", file=sys.stderr)
                break
            continue
        if cards is None:
            fails += 1
            print(f"  ? {d}: could not parse", file=sys.stderr)
            if fails >= 20:
                break
            continue
        decks[d] = cards
        if (i + 1) % 50 == 0:
            print(f"  {i + 1} done")
            save_json(DECKS_FILE, decks, compact=True)
    save_json(DECKS_FILE, decks, compact=True)
    print(f"decks cached: {len(decks)}")


if __name__ == "__main__":
    main()
