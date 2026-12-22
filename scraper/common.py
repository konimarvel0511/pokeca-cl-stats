"""共通設定とHTTPユーティリティ。"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SITE_DATA = ROOT / "site" / "data"

EVENTS_FILE = DATA / "events.json"     # 大会と入賞デッキID
DECKS_FILE = DATA / "decks.json"       # デッキID -> カードリスト
ARTICLES_FILE = DATA / "articles.json"  # 取得済み記事URL

CATEGORY_URL = "https://pokecabook.com/archives/category/tournament/city-league"
DECK_URL = "https://www.pokemon-card.com/deck/confirm.html/deckID/{}"

# この日付より前の記事は取得しない（シーズン開始日などに設定）
START_DATE = os.environ.get("START_DATE", "2026-12-05")
# 1回の実行で取得するデッキ数の上限（残りは次回に回す）
MAX_DECKS_PER_RUN = int(os.environ.get("MAX_DECKS_PER_RUN", "1500"))
# リクエスト間隔（秒）。相手サイトに負荷をかけないため短くしない
REQUEST_INTERVAL = float(os.environ.get("REQUEST_INTERVAL", "1.5"))

HEADERS = {
    "User-Agent": "pokeca-city-league-stats/1.0 (personal, non-commercial; low-rate)",
    "Accept-Language": "ja,en;q=0.8",
}

_session = requests.Session()
_session.headers.update(HEADERS)
_last = 0.0


def get(url: str, retries: int = 3) -> str:
    """間隔を空けてGETする。失敗時は少し待って再試行。"""
    global _last
    for attempt in range(retries):
        wait = REQUEST_INTERVAL - (time.time() - _last)
        if wait > 0:
            time.sleep(wait)
        _last = time.time()
        try:
            r = _session.get(url, timeout=30)
            if r.status_code == 404:
                raise FileNotFoundError(url)
            r.raise_for_status()
            r.encoding = r.apparent_encoding or "utf-8"
            return r.text
        except FileNotFoundError:
            raise
        except Exception as e:  # noqa: BLE001
            if attempt == retries - 1:
                raise
            print(f"  retry {attempt + 1}: {url} ({e})")
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def save_json(path: Path, obj, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if compact and isinstance(obj, dict):
        # 1件1行（git の差分が読みやすいように）
        lines = [f"{json.dumps(k, ensure_ascii=False)}:{json.dumps(v, ensure_ascii=False, separators=(',', ':'))}"
                 for k, v in obj.items()]
        text = "{\n" + ",\n".join(lines) + "\n}\n"
    elif compact:
        text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    else:
        text = json.dumps(obj, ensure_ascii=False, indent=1)
    path.write_text(text, encoding="utf-8")
