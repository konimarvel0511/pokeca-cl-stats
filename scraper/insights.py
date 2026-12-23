"""デッキタイプごとの深掘り分析。

- 標準レシピ: 「k枚目まで入れているデッキの割合」が高い順に60枠を選んだ合意リスト
  ＋ それに最も近い実在の入賞デッキ
- 型の違い: 採用が割れているカード（入り/なし）ごとの比率と成績
- 勝ちにつながる採用カード: TOP4以上と、TOP8〜16での採用率の差
"""
from __future__ import annotations

import math
from collections import Counter

MIN_DECKS = 20      # これ未満のデッキタイプは分析しない
MIN_GROUP = 8       # 比較する各グループの最低デッキ数
CAT_ORDER = ["ポケモン", "グッズ", "ポケモンのどうぐ", "わざマシン", "ACE SPEC", "サポート", "スタジアム", "エネルギー", None]


def _z(p1: float, n1: int, p2: float, n2: int) -> float:
    p = (p1 * n1 + p2 * n2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2)) if 0 < p < 1 else 0
    return (p1 - p2) / se if se else 0.0


def consensus(entries: list[dict], cat_of: dict) -> dict:
    n = len(entries)
    slots = Counter()  # (card, k) -> k枚以上入れているデッキ数
    for e in entries:
        for name, c in e["cards"].items():
            for k in range(1, c + 1):
                slots[(name, k)] += 1
    order = sorted(slots.items(), key=lambda x: (-x[1], x[0][1], x[0][0]))
    chosen = Counter()

    def fill(pred) -> None:
        progress = True
        while progress and sum(chosen.values()) < 60:
            progress = False
            for (name, k), v in order:
                if sum(chosen.values()) >= 60:
                    return
                if chosen[name] == k - 1 and pred(name, k, v):
                    chosen[name] = k
                    progress = True
    # 1) 半数以上が入れている枠 → 2) 既に入れたカードの枚数を増やす → 3) それでも足りなければ何でも
    fill(lambda nm, k, v: v / n >= 0.5)
    fill(lambda nm, k, v: chosen[nm] > 0)
    fill(lambda nm, k, v: True)
    lst = sorted(chosen.items(), key=lambda x: (CAT_ORDER.index(cat_of.get(x[0])) if cat_of.get(x[0]) in CAT_ORDER else 99, -x[1], x[0]))
    # 最も近い実在デッキ（枚数差の合計が最小、同点なら上位）
    best = min(entries, key=lambda e: (sum(abs(e["cards"].get(k, 0) - chosen.get(k, 0))
                                           for k in set(e["cards"]) | set(chosen)), e["rank"]))
    diff = sum(abs(best["cards"].get(k, 0) - chosen.get(k, 0)) for k in set(best["cards"]) | set(chosen))
    return {
        "cards": [[nm, c, cat_of.get(nm), round(slots[(nm, c)] / n, 2)] for nm, c in lst],
        "closest": {"deck": best["deck"], "rank": best["rank"], "date": best["date"],
                    "store": best["store"], "diff": diff // 2},
    }


def _groups(entries: list[dict], basic) -> dict[str, str]:
    """同じデッキ群にだけ入っているカード（進化ライン等）を1つにまとめた表示名 -> 代表カード"""
    sig: dict[frozenset, list[str]] = {}
    for name in {nm for e in entries for nm in e["cards"]}:
        if basic(name):
            continue
        key = frozenset(i for i, e in enumerate(entries) if name in e["cards"])
        sig.setdefault(key, []).append(name)
    out = {}
    for names in sig.values():
        names.sort(key=lambda nm: (not nm.endswith("ex"), nm))
        out["＋".join(names[:3]) + ("…" if len(names) > 3 else "")] = names[0]
    return out


def variants(entries: list[dict], cat_of: dict, basic) -> list:
    n = len(entries)
    adopt = Counter()
    for e in entries:
        for name in e["cards"]:
            adopt[name] += 1
    out = []
    for label, name in _groups(entries, basic).items():
        k = adopt[name]
        r = k / n
        if not 0.2 <= r <= 0.8 or basic(name):
            continue
        with_ = [e for e in entries if name in e["cards"]]
        without = [e for e in entries if name not in e["cards"]]
        if len(with_) < MIN_GROUP or len(without) < MIN_GROUP:
            continue
        t4w = sum(e["rank"] <= 4 for e in with_) / len(with_)
        t4o = sum(e["rank"] <= 4 for e in without) / len(without)
        avg = sum(e["cards"][name] for e in with_) / len(with_)
        out.append({"card": label, "cat": cat_of.get(name), "share": round(r, 3), "avg": round(avg, 1),
                    "n_with": len(with_), "n_without": len(without),
                    "top4_with": round(t4w, 3), "top4_without": round(t4o, 3),
                    "z": round(_z(t4w, len(with_), t4o, len(without)), 2)})
    # 割れ方が大きい（50%に近い）順
    out.sort(key=lambda x: abs(x["share"] - 0.5))
    return out[:8]


def winners(entries: list[dict], cat_of: dict, basic) -> dict:
    top = [e for e in entries if e["rank"] <= 4]
    low = [e for e in entries if e["rank"] >= 8]
    if len(top) < MIN_GROUP or len(low) < MIN_GROUP:
        return {"n_top": len(top), "n_low": len(low), "cards": []}
    rows = []
    for label, name in _groups(entries, basic).items():
        pt = sum(name in e["cards"] for e in top) / len(top)
        pl = sum(name in e["cards"] for e in low) / len(low)
        if max(pt, pl) < 0.1 or min(pt, pl) > 0.95:
            continue
        rows.append({"card": label, "cat": cat_of.get(name), "top": round(pt, 3), "low": round(pl, 3),
                     "diff": round(pt - pl, 3), "z": round(_z(pt, len(top), pl, len(low)), 2)})
    rows.sort(key=lambda x: -x["z"])
    pos = [r for r in rows if r["diff"] > 0][:8]
    neg = [r for r in reversed(rows) if r["diff"] < 0][:5]
    return {"n_top": len(top), "n_low": len(low), "cards": pos, "neg": neg}


def build_insights(arch_entries: dict[str, list[dict]], cat_of: dict, basic) -> dict:
    out = {}
    for arch, entries in arch_entries.items():
        if len(entries) < MIN_DECKS:
            continue
        out[arch] = {
            "n": len(entries),
            "recipe": consensus(entries, cat_of),
            "variants": variants(entries, cat_of, basic),
            "winners": winners(entries, cat_of, basic),
        }
    return out
