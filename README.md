# シティリーグ環境分析

ポケカ シティリーグの入賞（TOP16）デッキを毎日自動で集めて、使用率・採用カード・地域差・カード需要を見られるサイトです。GitHub Pages で公開し、GitHub Actions で毎日 23:17（日本時間）に更新します。

## しくみ

1. `scraper/fetch_events.py` … [ポケカブックのシティリーグまとめ](https://pokecabook.com/archives/category/tournament/city-league) から、大会（店舗・都道府県・日付）と順位ごとの公式デッキコードを取得
2. `scraper/fetch_decks.py` … 公式サイトのデッキページから、カード名と枚数を取得（取得済みは `data/decks.json` に保存して二度と取りに行かない）
3. `scraper/build.py` … デッキタイプを分類して集計し、`site/data/*.json` を作る
4. `site/` … 静的サイト（環境 / デッキ / 地域 / カード需要 / 大会 / 分類 の6タブ）

## 初回セットアップ

1. GitHub で新しいリポジトリ（例: `pokeca-city-league`、Public）を作り、このフォルダの中身を push
2. リポジトリの **Settings → Pages → Source** を「GitHub Actions」にする
3. **Settings → Actions → General → Workflow permissions** を「Read and write permissions」にする
4. （任意）**Settings → Secrets and variables → Actions → Variables** に `START_DATE`（例 `2026-12-05`）を作ると、その日以降の記事だけ集めます
5. **Actions → update → Run workflow** で初回実行

初回はデッキ数が多いので、1回 1500 デッキまで取って止まります。数回 Run workflow を押すか、翌日以降の自動実行で追いつきます。

## デッキタイプの名前を直す

最初はすべて「主役らしいポケモン」の名前で自動分類されます（サイト上で「自動」タグ付き）。
サイトの **分類** タブにルール案が出るので、`scraper/archetypes.yml` に貼って名前や条件を直し、push すると集計だけ作り直されます。

```yaml
archetypes:
  - name: ドラパルトex
    all: [ドラパルトex]
  - name: サーナイトex
    all: [サーナイトex]
    none: [ドラパルトex]
support_pokemon: [マナフィ]   # 主役にしないポケモン
```

## 手元で動かす

```bash
pip install -r scraper/requirements.txt
python scraper/fetch_events.py
python scraper/fetch_decks.py
python scraper/build.py
cd site && python -m http.server 8000   # http://localhost:8000
```

画面だけ試すなら `python tests/make_demo_data.py && python scraper/build.py`（ダミーデータ。試したあとは `git checkout data site/data` で戻す）。テストは `python -m pytest tests`。

## 注意

- 相手サイトに負担をかけないよう、リクエストは1.5秒以上の間隔で、取得済みのものは再取得しません。間隔を短くしないでください
- カード画像や記事本文は転載せず、大会名・順位・デッキコードとカード名・枚数だけを使っています。出典へのリンクを残しています
- 集計対象は入賞デッキのみなので「シェア」は入賞デッキ内の割合です（参加者全体の使用率ではありません）
- ポケカブックや公式サイトのページ構成が変わると取得が止まることがあります。その場合は Actions のログを見て `parse_article` / `parse_hidden` を直してください
