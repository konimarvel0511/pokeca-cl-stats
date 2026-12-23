"""収集データを分類・集計して、サイト用のJSONを書き出す。"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import yaml

from insights import build_insights
from common import DECKS_FILE, EVENTS_FILE, SITE_DATA, load_json, save_json

RULES_FILE = Path(__file__).with_name("archetypes.yml")

REGIONS = {
    "北海道": ["北海道"],
    "東北": ["青森", "岩手", "宮城", "秋田", "山形", "福島"],
    "関東": ["茨城", "栃木", "群馬", "埼玉", "千葉", "東京", "神奈川"],
    "中部": ["新潟", "富山", "石川", "福井", "山梨", "長野", "岐阜", "静岡", "愛知"],
    "近畿": ["三重", "滋賀", "京都", "大阪", "兵庫", "奈良", "和歌山"],
    "中国": ["鳥取", "島根", "岡山", "広島", "山口"],
    "四国": ["徳島", "香川", "愛媛", "高知"],
    "九州・沖縄": ["福岡", "佐賀", "長崎", "熊本", "大分", "宮崎", "鹿児島", "沖縄"],
}
PREF_REGION = {p: r for r, ps in REGIONS.items() for p in ps}
BASIC_ENERGY = re.compile(r"^基本.+エネルギー$")


def norm_pref(p: str) -> str:
    p = p.strip()
    if p in PREF_REGION:
        return p
    q = re.sub(r"[都府県]$", "", p)
    return q if q in PREF_REGION else p


def week_of(d: str) -> str:
    dt = date.fromisoformat(d)
    return (dt - timedelta(days=dt.weekday())).isoformat()


class Classifier:
    def __init__(self, rules: dict, decks: dict):
        self.rules = rules.get("archetypes") or []
        self.support = set(rules.get("support_pokemon") or [])
        self.aliases = rules.get("aliases") or {}
        # 全デッキ中で何割のデッキに入っているか（汎用サポートポケモンの検出用）
        df = Counter()
        n = 0
        for cards in decks.values():
            if not cards:
                continue
            n += 1
            for name in {self.alias(c[0]) for c in cards}:
                df[name] += 1
        self.df = {k: v / max(n, 1) for k, v in df.items()}

    def alias(self, name: str) -> str:
        return self.aliases.get(name, name)

    def classify(self, cards: list) -> tuple[str, bool]:
        counts = Counter()
        for name, n, *_ in cards:
            counts[self.alias(name)] += n
        names = set(counts)
        for r in self.rules:
            if r.get("all") and not set(r["all"]) <= names:
                continue
            if r.get("any") and not (set(r["any"]) & names):
                continue
            if r.get("none") and set(r["none"]) & names:
                continue
            if r.get("min") and any(counts.get(k, 0) < v for k, v in r["min"].items()):
                continue
            return r["name"], False
        return self.auto_name(cards), True

    def auto_name(self, cards: list) -> str:
        best, best_score = None, 0.0
        for name, n, *rest in cards:
            name = self.alias(name)
            cat = rest[0] if rest else None
            if cat not in ("ポケモン", None) or "エネルギー" in name or name in self.support:
                continue
            # ex などのルールを持つポケモンが2枚以上あれば最優先（進化前の4枚より主役らしい）
            score = n + (10 if n >= 2 and re.search(r"(ex|EX|V|VMAX|VSTAR|GX)$", name) else 0)
            if self.df.get(name, 0) > 0.35:  # 多くのデッキに入る汎用枠は控えめに
                score *= 0.2
            if score > best_score:
                best, best_score = name, score
        return best or "不明"


def main() -> None:
    events = load_json(EVENTS_FILE, [])
    decks = load_json(DECKS_FILE, {})
    rules = yaml.safe_load(RULES_FILE.read_text(encoding="utf-8")) or {}
    clf = Classifier(rules, decks)

    arch_of: dict[str, tuple[str, bool]] = {}
    for d, cards in decks.items():
        if cards:
            arch_of[d] = clf.classify(cards)

    arch_names: list[str] = []
    arch_idx: dict[str, int] = {}
    auto_flags: list[bool] = []

    def aidx(name: str, auto: bool) -> int:
        if name not in arch_idx:
            arch_idx[name] = len(arch_names)
            arch_names.append(name)
            auto_flags.append(auto)
        return arch_idx[name]

    ev_rows, rows = [], []
    for ev in events:
        pref = norm_pref(ev["pref"])
        ev_rows.append([ev["date"], pref, PREF_REGION.get(pref, "不明"), ev["store"],
                        ev.get("event_id"), ev["source"]])
        ei = len(ev_rows) - 1
        for pl in ev["placements"]:
            d = pl.get("deck")
            if d and d in arch_of:
                a = aidx(*arch_of[d])
            else:
                a = aidx("未取得", False)
            rows.append([ei, pl["rank"], a, d])

    dates = sorted(e[0] for e in ev_rows) or [date.today().isoformat()]
    last = date.fromisoformat(dates[-1])
    recent_from = (last - timedelta(days=13)).isoformat()

    # --- アーキタイプ別の採用カード（全期間 / 直近14日） ---
    per_arch = defaultdict(lambda: {"all": [], "recent": []})
    for ei, rank, a, d in rows:
        cards = decks.get(d) if d else None
        if not cards:
            continue
        per_arch[a]["all"].append(cards)
        if ev_rows[ei][0] >= recent_from:
            per_arch[a]["recent"].append(cards)

    def card_stats(deck_lists: list) -> tuple[int, dict]:
        n = len(deck_lists)
        stat: dict[str, list] = {}
        for cards in deck_lists:
            merged = Counter()
            cat_of = {}
            for name, c, *rest in cards:
                nm = clf.alias(name)
                merged[nm] += c
                cat_of[nm] = rest[0] if rest else None
            for nm, c in merged.items():
                s = stat.setdefault(nm, [cat_of[nm], 0, 0])
                s[1] += 1
                s[2] += c
        return n, stat

    arch_cards = {}
    for a, v in per_arch.items():
        n_all, s_all = card_stats(v["all"])
        n_rec, s_rec = card_stats(v["recent"])
        out = []
        for nm, (cat, k, tot) in s_all.items():
            r = s_rec.get(nm)
            out.append([nm, cat,
                        round(k / n_all, 3), round(tot / k, 2),
                        round(r[1] / n_rec, 3) if r and n_rec else 0,
                        round(r[2] / r[1], 2) if r else 0])
        out.sort(key=lambda x: (-x[2], -x[3]))
        arch_cards[arch_names[a]] = {"n": n_all, "n_recent": n_rec, "cards": out}

    # --- カード需要（週ごとの入賞デッキでの総採用枚数・採用デッキ数） ---
    weeks = sorted({week_of(e[0]) for e in ev_rows})
    wi = {w: i for i, w in enumerate(weeks)}
    copies = defaultdict(lambda: [0] * len(weeks))
    ndecks = defaultdict(lambda: [0] * len(weeks))
    cat_of: dict[str, str | None] = {}
    decks_per_week = [0] * len(weeks)
    for ei, rank, a, d in rows:
        cards = decks.get(d) if d else None
        if not cards:
            continue
        w = wi[week_of(ev_rows[ei][0])]
        decks_per_week[w] += 1
        merged = Counter()
        for name, c, *rest in cards:
            nm = clf.alias(name)
            merged[nm] += c
            cat_of[nm] = rest[0] if rest else None
        for nm, c in merged.items():
            copies[nm][w] += c
            ndecks[nm][w] += 1
    demand = [[nm, cat_of[nm], copies[nm], ndecks[nm], bool(BASIC_ENERGY.match(nm))]
              for nm in copies]
    demand.sort(key=lambda x: -sum(x[2]))

    # --- 分類チェック用：自動分類されたタイプの代表カード ---
    review = []
    for a, name in enumerate(arch_names):
        if not auto_flags[a] or a not in per_arch:
            continue
        n, st = card_stats(per_arch[a]["all"])
        sig = sorted(((nm, k / n) for nm, (cat, k, tot) in st.items()
                      if cat in ("ポケモン", None) and k / n >= 0.6 and clf.df.get(nm, 0) < 0.35),
                     key=lambda x: -x[1])[:8]
        review.append({"name": name, "n": n, "signature": [s[0] for s in sig]})
    review.sort(key=lambda x: -x["n"])

    now = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")
    save_json(SITE_DATA / "results.json", {
        "updated": now,
        "first": dates[0], "last": dates[-1],
        "archetypes": arch_names, "auto": auto_flags,
        "events": ev_rows, "rows": rows,
        "regions": list(REGIONS),
    }, compact=True)
    save_json(SITE_DATA / "cards.json", arch_cards, compact=True)
    save_json(SITE_DATA / "demand.json", {"weeks": weeks, "decks": decks_per_week, "cards": demand},
              compact=True)
    save_json(SITE_DATA / "review.json", review)
    # --- 深掘り分析（標準レシピ・型の違い・勝ちにつながるカード） ---
    arch_entries: dict[str, list] = defaultdict(list)
    for ei, rank, a, d in rows:
        cards = decks.get(d) if d else None
        if not cards or arch_names[a] == "未取得":
            continue
        merged = Counter()
        for name, c, *rest in cards:
            merged[clf.alias(name)] += c
        e = ev_rows[ei]
        arch_entries[arch_names[a]].append({"rank": rank, "deck": d, "date": e[0],
                                            "store": f"{e[3]}（{e[1]}）", "cards": dict(merged)})
    save_json(SITE_DATA / "insights.json",
              build_insights(arch_entries, cat_of, lambda nm: bool(BASIC_ENERGY.match(nm))), compact=True)
    print(f"events={len(ev_rows)} placements={len(rows)} archetypes={len(arch_names)} weeks={len(weeks)}")


if __name__ == "__main__":
    main()
