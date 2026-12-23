"""ポケカブックのシティリーグ記事から、大会・順位・デッキIDを集める。

記事の構造（2026-12時点）:
  h2「店舗名（都道府県）」
  p > a[href=players.pokemon-card.com/event/detail/<id>/result]
  figure > figure(figcaption=優勝/準優勝/TOP4/TOP8/TOP16) > a[href=.../deckID/<id>]
"""
from __future__ import annotations

import re
import sys
from datetime import date

from bs4 import BeautifulSoup

from common import (ARTICLES_FILE, CATEGORY_URL, EVENTS_FILE, START_DATE, get,
                    load_json, save_json)

RANKS = {"優勝": 1, "準優勝": 2, "TOP4": 4, "TOP8": 8, "TOP16": 16,
         "ベスト4": 4, "ベスト8": 8, "ベスト16": 16}
DECK_RE = re.compile(r"deckID/([0-9A-Za-z]{6}-[0-9A-Za-z]{6}-[0-9A-Za-z]{6})")
EVENT_RE = re.compile(r"event/detail/(\d+)")
STORE_RE = re.compile(r"^(.*?)\s*[（(]([^（）()]+)[）)]\s*(?:-\s*(\d+))?\s*$")
TITLE_DATE_RE = re.compile(r"(\d{1,2})/(\d{1,2})")
LIST_DATE_RE = re.compile(r"(\d{4})\.(\d{2})\.(\d{2})")


def parse_list_page(html: str) -> list[dict]:
    """カテゴリ一覧ページ → [{url, title, date}]"""
    soup = BeautifulSoup(html, "lxml")
    out = []
    for a in soup.select("a[href*='/archives/']"):
        href = a.get("href", "")
        if not re.search(r"/archives/\d+/?$", href):
            continue
        h = a.find(["h2", "h3"])
        title = (h.get_text(strip=True) if h else a.get_text(" ", strip=True))
        if "シティリーグ" not in title:
            continue
        m = LIST_DATE_RE.search(a.get_text(" ", strip=True))
        out.append({"url": href.rstrip("/"), "title": title,
                    "date": f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None})
    # 重複除去（順序維持）
    seen, uniq = set(), []
    for x in out:
        if x["url"] not in seen:
            seen.add(x["url"])
            uniq.append(x)
    return uniq


def title_dates(title: str, post_date: str | None) -> tuple[str, str]:
    """タイトルの「12/14【月】～12/18【金】」から開始日・終了日を得る。年は投稿日から推定。"""
    year = int(post_date[:4]) if post_date else date.today().year
    post_month = int(post_date[5:7]) if post_date else 12
    ds = []
    for mo, d in TITLE_DATE_RE.findall(title):
        mo, d = int(mo), int(d)
        y = year + 1 if mo < post_month - 6 else year - 1 if mo > post_month + 6 else year  # 年またぎ
        ds.append(date(y, mo, d).isoformat())
    if not ds:
        ds = [post_date or date.today().isoformat()]
    return ds[0], ds[-1]


def parse_article(html: str, url: str, title: str, post_date: str | None) -> list[dict]:
    """記事 → 大会のリスト"""
    soup = BeautifulSoup(html, "lxml")
    body = soup.select_one(".entry-content, .post_content, article") or soup
    start, end = title_dates(title, post_date)
    events = []
    heads = body.find_all(["h2", "h3", "h4"])
    cur_date = start
    for h in heads:
        name = h.get_text(strip=True)
        # 平日まとめ記事: 「シティリーグ12/14【月】」の見出しの下に店舗が並ぶ
        dm = TITLE_DATE_RE.search(name)
        if "シティリーグ" in name and dm:
            d0, _ = title_dates(name, start)
            cur_date = d0
            continue
        m = STORE_RE.match(name)
        if not m:
            continue
        store, pref, part = m.group(1).strip(), m.group(2).strip(), m.group(3)
        event_id, placements = None, []
        for sib in h.find_all_next():
            if sib.name in ("h2", "h3", "h4"):
                break
            if sib.name == "a" and event_id is None:
                em = EVENT_RE.search(sib.get("href", ""))
                if em:
                    event_id = em.group(1)
            if sib.name == "figure" and sib.find("figcaption", recursive=False):
                cap = sib.find("figcaption", recursive=False).get_text(strip=True)
                rank = next((RANKS[k] for k in sorted(RANKS, key=len, reverse=True) if k in cap), None)
                if rank is None:
                    continue
                link = sib.find("a", href=DECK_RE)
                deck_id = DECK_RE.search(link["href"]).group(1) if link else None
                placements.append({"rank": rank, "deck": deck_id})
        if not placements:
            continue
        key = f"{event_id}#{part or ''}" if event_id else f"{url}#{name}"
        events.append({
            "key": key,
            "event_id": event_id,
            "store": store,
            "pref": pref,
            "part": int(part) if part else None,
            "date": cur_date,
            "date_end": cur_date if cur_date != start else end,
            "source": url,
            "placements": placements,
        })
    return events


def main() -> None:
    articles = load_json(ARTICLES_FILE, {})
    events = {e["key"]: e for e in load_json(EVENTS_FILE, [])}
    new_articles = []
    page = 1
    while True:
        url = CATEGORY_URL if page == 1 else f"{CATEGORY_URL}/page/{page}"
        print(f"list page {page}")
        try:
            items = parse_list_page(get(url))
        except FileNotFoundError:
            break
        if not items:
            break
        stop = False
        for it in items:
            if it["date"] and it["date"] < START_DATE:
                stop = True
                continue
            # 直近3日の記事は追記される可能性があるので取り直す
            recent = it["date"] and (date.today() - date.fromisoformat(it["date"])).days <= 3
            if it["url"] not in articles or recent or articles[it["url"]].get("events") == 0:
                new_articles.append(it)
        if stop:
            break
        page += 1

    print(f"{len(new_articles)} articles to fetch")
    for it in reversed(new_articles):
        try:
            evs = parse_article(get(it["url"]), it["url"], it["title"], it["date"])
        except Exception as e:  # noqa: BLE001
            print(f"  ! {it['url']}: {e}", file=sys.stderr)
            continue
        for ev in evs:
            events[ev["key"]] = ev
        articles[it["url"]] = {"title": it["title"], "date": it["date"], "events": len(evs)}
        print(f"  {it['title']}: {len(evs)} events")

    save_json(EVENTS_FILE, sorted(events.values(), key=lambda e: (e["date"], e["key"])))
    save_json(ARTICLES_FILE, articles)
    print(f"total events: {len(events)}")


if __name__ == "__main__":
    main()
