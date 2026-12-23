import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))
from fetch_events import parse_list_page, parse_article, title_dates  # noqa: E402
from fetch_decks import parse_hidden, parse_rendered  # noqa: E402

F = Path(__file__).parent / "fixtures"

def test_list():
    items = parse_list_page((F / "list.html").read_text())
    assert [i["date"] for i in items] == ["2026-12-20", "2026-12-14"]

def test_dates():
    assert title_dates("シティリーグ12/14【月】～12/18【金】", "2026-12-14") == ("2026-12-14", "2026-12-18")
    assert title_dates("シティリーグ12/28【月】～1/2【土】", "2026-12-28") == ("2026-12-28", "2027-01-02")

def test_article():
    evs = parse_article((F / "article.html").read_text(), "u", "シティリーグ12/20【日】", "2026-12-20")
    assert len(evs) == 2
    a, b = evs
    assert (a["store"], a["pref"], a["event_id"]) == ("宝島 多治見店", "岐阜", "1170465")
    assert [p["rank"] for p in a["placements"]] == [1, 2, 16]
    assert a["placements"][2]["deck"] is None
    assert (b["store"], b["part"], b["placements"][0]["rank"]) == ("遊ING博多店", 2, 4)

def test_deck_hidden():
    cards = parse_hidden((F / "deck.html").read_text())
    assert ["サルノリ", 4, "ポケモン"] in cards
    assert sum(c[1] for c in cards) == 60

def test_deck_rendered():
    html = '<table><tr><td><img alt="サルノリ"></td></tr><tr><td>4枚</td></tr></table>'
    assert parse_rendered(html) == [["サルノリ", 4, None]]

def test_article_weekday():
    evs = parse_article((F / "article_weekday.html").read_text(), "u",
                        "シティリーグ12/14【月】～12/18【金】ベスト16デッキまとめ", "2026-12-14")
    assert [(e["store"], e["date"], len(e["placements"])) for e in evs] == [
        ("秋葉原チェルモ", "2026-12-14", 1), ("青馬堂矢向店", "2026-12-15", 2)]
