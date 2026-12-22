"""画面確認用のダミーデータを作る（本物の大会結果ではありません）。
使い方: python tests/make_demo_data.py && python scraper/build.py
本番前に data/ を空に戻すこと。"""
import json, random, sys
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))
from common import EVENTS_FILE, DECKS_FILE, save_json  # noqa: E402

random.seed(7)
PREFS = ["東京","神奈川","埼玉","千葉","大阪","兵庫","京都","愛知","福岡","北海道","宮城","広島","香川","静岡","新潟","沖縄"]
TRAINERS = [("ハイパーボール","グッズ",4),("なかよしポフィン","グッズ",3),("ボスの指令","サポート",2),
            ("ネストボール","グッズ",3),("夜のタンカ","グッズ",2),("ポケモンいれかえ","グッズ",2),
            ("スタジアムX","スタジアム",2),("サポートY","サポート",4),("グッズZ","グッズ",2)]
ARCH = {"デモA ex":(["デモA","デモA ex"],[0.30,0.26,0.22]), "デモB ex":(["デモB","デモB ex"],[0.22,0.22,0.24]),
        "デモC":(["デモC前","デモC"],[0.15,0.17,0.20]), "デモD ex":(["デモD ex"],[0.12,0.10,0.08]),
        "デモE":(["デモE前","デモE"],[0.08,0.10,0.12]), "デモF ex":(["デモF ex"],[0.06,0.07,0.06]),
        "デモG":(["デモG"],[0.04,0.04,0.04]), "デモH ex":(["デモH ex"],[0.03,0.04,0.04])}
events, decks = [], {}
start = date(2026,12,5)
for day in range(16):
    d = start + timedelta(days=day)
    phase = min(day // 6, 2)
    for e in range(random.randint(6, 18) if d.weekday() >= 5 else random.randint(1, 4)):
        pls = []
        for rank in [1,2,4,4,8,8,8,8,16,16,16,16,16,16,16,16]:
            names = list(ARCH); w = [ARCH[n][1][phase] for n in names]
            a = random.choices(names, w)[0]
            did = f"D{len(decks):05d}-demo00-xxxxxx"
            cards = [[p, 4 if i == 0 else 3, "ポケモン"] for i, p in enumerate(ARCH[a][0])]
            cards.append(["マナフィ", 1, "ポケモン"])
            for t, cat, n in TRAINERS:
                if random.random() < 0.8:
                    cards.append([t, max(1, n + random.choice([-1,0,0,1])), cat])
            if phase == 2 and random.random() < 0.6:
                cards.append(["新弾グッズ", random.choice([2,3,4]), "グッズ"])
            total = sum(c[1] for c in cards)
            cards.append(["基本草エネルギー", 60 - total, "エネルギー"])
            decks[did] = cards
            pls.append({"rank": rank, "deck": did})
        pref = random.choice(PREFS)
        events.append({"key": f"demo{len(events)}", "event_id": None, "store": f"デモ店舗{len(events)}",
                       "pref": pref, "part": None, "date": d.isoformat(), "date_end": d.isoformat(),
                       "source": "https://pokecabook.com/archives/category/tournament/city-league",
                       "placements": pls})
save_json(EVENTS_FILE, events); save_json(DECKS_FILE, decks, compact=True)
print(len(events), "events", len(decks), "decks")
