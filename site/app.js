"use strict";
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pct = (x, d = 1) => (x * 100).toFixed(d) + "%";
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const DECK_URL = "https://www.pokemon-card.com/deck/confirm.html/deckID/";
const CATS = ["ポケモン", "グッズ", "ポケモンのどうぐ", "サポート", "スタジアム", "エネルギー"];

let R, CARDS, DEMAND, REVIEW, INS;
let colorOf = {};
let charts = {};
const state = { tab: "meta", deckCat: "", demandCat: "", demandSort: "rise", arch: null };

const addDays = (iso, n) => {
  const d = new Date(iso + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
};
const md = (iso) => `${+iso.slice(5, 7)}/${+iso.slice(8, 10)}`;

async function load() {
  const get = (f) => fetch(`data/${f}?v=${Date.now()}`).then((r) => (r.ok ? r.json() : null));
  [R, CARDS, DEMAND, REVIEW, INS] = await Promise.all(["results.json", "cards.json", "demand.json", "review.json", "insights.json"].map(get));
  if (!R || !R.rows.length) {
    $("#updated").textContent = "まだデータがありません（初回の自動更新をお待ちください）";
    return;
  }
  $("#updated").textContent = `${md(R.first)}〜${md(R.last)}の大会 ・ 更新 ${R.updated}`;
  // 色はタイプごとに固定（全期間の入賞数順に8色、それ以外はグレー）
  const total = {};
  R.rows.forEach((r) => (total[r[2]] = (total[r[2]] || 0) + 1));
  const order = Object.keys(total).map(Number).filter((a) => R.archetypes[a] !== "未取得").sort((a, b) => total[b] - total[a]);
  order.forEach((a, i) => (colorOf[a] = i < 8 ? `--s${i + 1}` : "--other"));
  R.order = order;
  R.missing = R.archetypes.indexOf("未取得");
  R.regions.forEach((g) => $("#f-region").insertAdjacentHTML("beforeend", `<option>${esc(g)}</option>`));
  order.forEach((a) => $("#f-arch").insertAdjacentHTML("beforeend", `<option value="${a}">${esc(R.archetypes[a])}</option>`));
  state.arch = order[0];
  setupSeg("#deck-cat", ["", ...CATS], (v) => { state.deckCat = v; renderDeck(); });
  setupSeg("#demand-cat", ["", ...CATS], (v) => { state.demandCat = v; renderDemand(); });
  document.querySelectorAll("#demand-sort button").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll("#demand-sort button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    state.demandSort = b.dataset.v; renderDemand();
  }));
  ["#f-period", "#f-region", "#f-rank"].forEach((s) => $(s).addEventListener("change", render));
  $("#f-arch").addEventListener("change", (e) => { state.arch = +e.target.value; renderDeck(); });
  $("#demand-energy").addEventListener("change", renderDemand);
  const hash = location.hash.slice(1);
  if (hash && $(`#tab-${hash}`)) setTab(hash);
  render();
}

function setupSeg(sel, values, onPick) {
  const el = $(sel);
  el.innerHTML = values.map((v) => `<button data-v="${esc(v)}" aria-pressed="${v === ""}">${esc(v || "すべて")}</button>`).join("");
  el.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
    el.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    onPick(b.dataset.v);
  }));
}

document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));
function setTab(t) {
  state.tab = t;
  document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === t));
  document.querySelectorAll(".panel").forEach((p) => (p.hidden = p.id !== `tab-${t}`));
  $("#filters").hidden = t === "review" || t === "demand";
  history.replaceState(null, "", `#${t}`);
  if (R) render();
}

/* ---------- 絞り込み ---------- */
function filt({ useRegion = true, useRank = true, shift = 0 } = {}) {
  const p = +$("#f-period").value;
  const region = useRegion ? $("#f-region").value : "";
  const rank = useRank ? +$("#f-rank").value : 16;
  let from = "0000", to = "9999";
  if (p) {
    to = addDays(R.last, -p * shift);
    from = addDays(to, -(p - 1));
  }
  return R.rows.filter((r) => {
    const e = R.events[r[0]];
    return e[0] >= from && e[0] <= to && (!region || e[2] === region) && r[1] <= rank && r[2] !== R.missing;
  });
}
function countBy(rows) {
  const c = {};
  rows.forEach((r) => (c[r[2]] = (c[r[2]] || 0) + 1));
  return c;
}
const swatch = (a) => `<span class="sw" style="background:var(${colorOf[a] || "--other"})"></span>`;
const archLabel = (a) => `${swatch(a)}${esc(R.archetypes[a])}${R.auto[a] ? '<span class="tag">自動</span>' : ""}`;
const kpi = (k, v) => `<div class="kpi"><div class="k">${k}</div><div class="v">${v}</div></div>`;

function render() {
  ({ meta: renderMeta, deck: renderDeck, region: renderRegion, demand: renderDemand, events: renderEvents, review: renderReview })[state.tab]();
}

function chartBase() {
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.color = css("--text-2");
  Chart.defaults.borderColor = css("--line");
}

/* ---------- 環境 ---------- */
function renderMeta() {
  chartBase();
  const rows = filt();
  const nEv = new Set(rows.map((r) => r[0])).size;
  const c = countBy(rows);
  const n = rows.length;
  const ranked = Object.keys(c).map(Number).sort((a, b) => c[b] - c[a]);
  $("#kpis").innerHTML = kpi("大会数", nEv) + kpi("入賞デッキ数", n) +
    kpi("最多タイプ", ranked.length ? esc(R.archetypes[ranked[0]]) : "-") +
    kpi("そのシェア", ranked.length ? pct(c[ranked[0]] / n) : "-");

  // シェア棒グラフ（上位10＋その他）
  const top = ranked.slice(0, 10);
  const rest = ranked.slice(10).reduce((s, a) => s + c[a], 0);
  const labels = top.map((a) => R.archetypes[a]).concat(rest ? ["その他"] : []);
  const vals = top.map((a) => c[a] / n).concat(rest ? [rest / n] : []);
  const colors = top.map((a) => css(colorOf[a] || "--other")).concat(rest ? [css("--other")] : []);
  charts.share?.destroy();
  charts.share = new Chart($("#c-share"), {
    type: "bar",
    data: { labels, datasets: [{ data: vals, backgroundColor: colors, borderRadius: 4, barPercentage: 0.8, categoryPercentage: 0.9 }] },
    options: {
      indexAxis: "y", maintainAspectRatio: false, animation: false,
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (x) => ` ${pct(x.raw)}（${Math.round(x.raw * n)}件）` } } },
      scales: { x: { ticks: { callback: (v) => pct(v, 0) }, grid: { color: css("--line") } }, y: { grid: { display: false }, ticks: { color: css("--text") } } },
    },
  });

  // 推移（7日移動）
  const p = +$("#f-period").value;
  const allRows = filt({}); // 期間内
  const region = $("#f-region").value, rank = +$("#f-rank").value;
  const dates = [...new Set(allRows.map((r) => R.events[r[0]][0]))].sort();
  const byDate = {};
  R.rows.forEach((r) => {
    const e = R.events[r[0]];
    if ((region && e[2] !== region) || r[1] > rank) return;
    (byDate[e[0]] ||= []).push(r[2]);
  });
  const top8 = ranked.slice(0, 8);
  const ds = top8.map((a) => ({
    label: R.archetypes[a],
    data: dates.map((d) => {
      let tot = 0, k = 0;
      for (let i = 0; i < 7; i++) {
        const arr = byDate[addDays(d, -i)] || [];
        tot += arr.length; k += arr.filter((x) => x === a).length;
      }
      return tot ? k / tot : null;
    }),
    borderColor: css(colorOf[a] || "--other"), backgroundColor: css(colorOf[a] || "--other"),
    borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0.25, spanGaps: true,
  }));
  charts.trend?.destroy();
  charts.trend = new Chart($("#c-trend"), {
    type: "line",
    data: { labels: dates.map(md), datasets: ds },
    options: {
      maintainAspectRatio: false, animation: false, interaction: { mode: "index", intersect: false },
      plugins: { legend: { position: "bottom", labels: { boxWidth: 10, boxHeight: 10, useBorderRadius: true, borderRadius: 2 } },
        tooltip: { itemSort: (a, b) => b.raw - a.raw, callbacks: { label: (x) => ` ${x.dataset.label} ${pct(x.raw)}` } } },
      scales: { y: { min: 0, ticks: { callback: (v) => pct(v, 0) }, grid: { color: css("--line") } }, x: { grid: { display: false }, ticks: { maxTicksLimit: 8 } } },
    },
  });

  // 一覧
  const all16 = filt({ useRank: false });
  const c16 = countBy(all16);
  const wins = countBy(all16.filter((r) => r[1] === 1));
  const top4 = countBy(all16.filter((r) => r[1] <= 4));
  const prev = p ? filt({ shift: 1 }) : null;
  const cp = prev ? countBy(prev) : null;
  let h = `<tr><th>デッキタイプ</th><th>入賞数</th><th>シェア</th><th>優勝</th><th>優勝率</th><th>TOP4率</th>${p ? "<th>前期間比</th>" : ""}</tr>`;
  ranked.forEach((a) => {
    const share = c[a] / n;
    let diff = "";
    if (cp) {
      const ps = prev.length ? (cp[a] || 0) / prev.length : 0;
      const d = (share - ps) * 100;
      diff = `<td class="${d > 0.5 ? "up" : d < -0.5 ? "down" : ""}">${d > 0 ? "+" : ""}${d.toFixed(1)}pt</td>`;
    }
    h += `<tr><td>${archLabel(a)}</td><td>${c[a]}</td><td>${pct(share)}</td><td>${wins[a] || 0}</td>` +
      `<td>${c16[a] ? pct((wins[a] || 0) / c16[a], 0) : "-"}</td><td>${c16[a] ? pct((top4[a] || 0) / c16[a], 0) : "-"}</td>${diff}</tr>`;
  });
  $("#t-meta").innerHTML = n ? h : `<tr><td class="empty">該当する大会がありません</td></tr>`;
}

/* ---------- デッキ ---------- */
function renderDeck() {
  const a = state.arch;
  $("#f-arch").value = a;
  const rows = filt();
  const mine = rows.filter((r) => r[2] === a);
  const all16 = filt({ useRank: false }).filter((r) => r[2] === a);
  $("#deck-kpis").innerHTML = kpi("入賞数", mine.length) + kpi("シェア", rows.length ? pct(mine.length / rows.length) : "-") +
    kpi("優勝", all16.filter((r) => r[1] === 1).length) + kpi("TOP4以上", all16.filter((r) => r[1] <= 4).length);

  renderInsights(R.archetypes[a]);
  const info = CARDS?.[R.archetypes[a]];
  if (!info) {
    $("#t-cards").innerHTML = `<tr><td class="empty">カード情報がありません</td></tr>`;
  } else {
    const list = info.cards.filter((c) => !state.deckCat || c[1] === state.deckCat);
    let h = `<tr><th>カード</th><th>採用率</th><th>平均枚数</th><th>直近採用率</th><th>差</th></tr>`;
    list.forEach(([name, cat, ad, avg, adR]) => {
      const d = (adR - ad) * 100;
      const dcls = info.n_recent && Math.abs(d) >= 5 ? (d > 0 ? "up" : "down") : "";
      h += `<tr><td>${esc(name)}</td><td>${pct(ad, 0)}<span class="bar"><i style="width:${ad * 100}%"></i></span></td>` +
        `<td>${avg.toFixed(1)}</td><td>${info.n_recent ? pct(adR, 0) : "-"}</td><td class="${dcls}">${info.n_recent ? (d > 0 ? "+" : "") + d.toFixed(0) + "pt" : "-"}</td></tr>`;
    });
    $("#t-cards").innerHTML = h + `<tr><td colspan="5" class="l note">対象 ${info.n}デッキ（直近 ${info.n_recent}）</td></tr>`;
  }

  const sorted = mine.slice().sort((x, y) => R.events[y[0]][0].localeCompare(R.events[x[0]][0]) || x[1] - y[1]).slice(0, 150);
  const rk = (r) => (r === 1 ? "優勝" : r === 2 ? "準優勝" : `TOP${r}`);
  let h = `<tr><th>日付</th><th class="l">順位</th><th class="l">店舗</th><th class="l">デッキ</th></tr>`;
  sorted.forEach((r) => {
    const e = R.events[r[0]];
    h += `<tr><td>${md(e[0])}</td><td class="l">${rk(r[1])}</td><td class="l">${esc(e[3])}（${esc(e[1])}）</td>` +
      `<td class="l">${r[3] ? `<a href="${DECK_URL}${esc(r[3])}" target="_blank" rel="noopener">${esc(r[3])}</a>` : "-"}</td></tr>`;
  });
  $("#t-decklist").innerHTML = sorted.length ? h : `<tr><td class="empty">該当なし</td></tr>`;
}

function renderInsights(name) {
  const x = INS?.[name];
  const none = (msg) => `<p class="empty">${msg}</p>`;
  if (!x) {
    const msg = "入賞デッキが20件未満のため、分析はまだありません";
    $("#recipe").innerHTML = none(msg);
    $("#t-variants").innerHTML = `<tr><td class="empty">${msg}</td></tr>`;
    $("#t-winners").innerHTML = `<tr><td class="empty">${msg}</td></tr>`;
    return;
  }
  // 標準レシピ
  let h = '<div class="recipe">';
  let cur;
  x.recipe.cards.forEach(([nm, c, cat, p]) => {
    if (cat !== cur) {
      cur = cat;
      const sum = x.recipe.cards.filter((r) => r[2] === cat).reduce((s, r) => s + r[1], 0);
      h += `<h3>${esc(cat || "その他")}（${sum}枚）</h3>`;
    }
    h += `<div class="rc"><span><b>${c}</b> ${esc(nm)}</span><span class="p">${pct(p, 0)}</span></div>`;
  });
  const cl = x.recipe.closest;
  const rk = (r) => (r === 1 ? "優勝" : r === 2 ? "準優勝" : `TOP${r}`);
  h += `</div><p class="closest">いちばん近い実在デッキ：<a href="${DECK_URL}${esc(cl.deck)}" target="_blank" rel="noopener">${esc(cl.deck)}</a>
    （${md(cl.date)} ${esc(cl.store)} ${rk(cl.rank)}・標準レシピとの違い ${cl.diff}枚）</p>`;
  $("#recipe").innerHTML = h;

  // 型の違い
  const mark = (z) => (z >= 1.96 ? ' <span class="sig">★</span>' : z <= -1.96 ? ' <span class="sig neg">★</span>' : "");
  let v = `<tr><th class="l">カード</th><th>入り</th><th>TOP4率<br>入り型</th><th>TOP4率<br>なし型</th></tr>`;
  x.variants.forEach((r) => {
    const d = r.top4_with - r.top4_without;
    v += `<tr><td class="l wrap">${esc(r.card)}<div class="note">平均${r.avg.toFixed(1)}枚</div></td><td>${pct(r.share, 0)}</td>` +
      `<td class="${d > 0.03 ? "up" : ""}">${pct(r.top4_with, 0)}${mark(r.z)}</td>` +
      `<td class="${d < -0.03 ? "up" : ""}">${pct(r.top4_without, 0)}${mark(-r.z)}</td></tr>`;
  });
  $("#t-variants").innerHTML = x.variants.length ? v + `<tr><td colspan="4" class="l note">TOP4率＝その型でTOP16に入ったうちTOP4以上に残った割合。対象 ${x.n}デッキ。</td></tr>`
    : `<tr><td class="empty">採用が大きく割れているカードはありません</td></tr>`;

  // 勝ちにつながる採用カード
  const W = x.winners;
  if (!W.cards.length) {
    $("#t-winners").innerHTML = `<tr><td class="empty">比べるには上位・下位それぞれ8デッキ以上が必要です</td></tr>`;
    return;
  }
  const row = (r) => `<tr><td class="l wrap">${esc(r.card)}</td><td>${pct(r.top, 0)}</td><td>${pct(r.low, 0)}</td>` +
    `<td class="${r.diff > 0 ? "up" : "down"}">${r.diff > 0 ? "+" : ""}${(r.diff * 100).toFixed(0)}pt${mark(r.z)}</td></tr>`;
  let w = `<tr><th class="l">カード</th><th>TOP4以上</th><th>TOP8〜16</th><th>差</th></tr>`;
  w += `<tr><td colspan="4" class="l note">上位で多く採用</td></tr>` + W.cards.filter((r) => r.diff > 0).map(row).join("");
  if (W.neg?.length) w += `<tr><td colspan="4" class="l note">上位で少ない</td></tr>` + W.neg.map(row).join("");
  w += `<tr><td colspan="4" class="l note">対象 TOP4以上 ${W.n_top}デッキ / TOP8〜16 ${W.n_low}デッキ（全期間・全国）</td></tr>`;
  $("#t-winners").innerHTML = w;
}

/* ---------- 地域 ---------- */
function renderRegion() {
  const rows = filt({ useRegion: false });
  const c = countBy(rows);
  const top = Object.keys(c).map(Number).filter((a) => R.archetypes[a] !== "未取得").sort((a, b) => c[b] - c[a]).slice(0, 8);
  const byReg = {};
  rows.forEach((r) => {
    const g = R.events[r[0]][2];
    (byReg[g] ||= { n: 0, ev: new Set(), c: {} });
    byReg[g].n++; byReg[g].ev.add(r[0]);
    byReg[g].c[r[2]] = (byReg[g].c[r[2]] || 0) + 1;
  });
  let max = 0;
  R.regions.forEach((g) => top.forEach((a) => { const b = byReg[g]; if (b) max = Math.max(max, (b.c[a] || 0) / b.n); }));
  let h = `<tr><th>地域</th><th>大会</th>${top.map((a) => `<th>${swatch(a)}${esc(R.archetypes[a])}</th>`).join("")}</tr>`;
  const heat = css("--heat");
  R.regions.concat(["全国"]).forEach((g) => {
    const b = g === "全国" ? { n: rows.length, ev: new Set(rows.map((r) => r[0])), c } : byReg[g];
    if (!b) return;
    h += `<tr><td>${esc(g)}</td><td>${b.ev.size}</td>` + top.map((a) => {
      const s = (b.c[a] || 0) / b.n;
      const alpha = max ? (s / max) * 0.55 : 0;
      return `<td style="background:rgba(${heat},${alpha.toFixed(2)})" title="${esc(R.archetypes[a])} ${b.c[a] || 0}件">${pct(s, 0)}</td>`;
    }).join("") + "</tr>";
  });
  $("#t-region").innerHTML = rows.length ? h : `<tr><td class="empty">該当なし</td></tr>`;

  const byPref = {};
  rows.forEach((r) => {
    const e = R.events[r[0]];
    (byPref[e[1]] ||= { g: e[2], ev: new Set(), win: {} }).ev.add(r[0]);
    if (r[1] === 1) byPref[e[1]].win[r[2]] = (byPref[e[1]].win[r[2]] || 0) + 1;
  });
  let ph = `<tr><th>都道府県</th><th class="l">地域</th><th>大会数</th><th class="l">最多優勝タイプ</th></tr>`;
  Object.entries(byPref).sort((x, y) => y[1].ev.size - x[1].ev.size).forEach(([p, v]) => {
    const w = Object.entries(v.win).sort((x, y) => y[1] - x[1])[0];
    ph += `<tr><td>${esc(p)}</td><td class="l">${esc(v.g)}</td><td>${v.ev.size}</td><td class="l">${w ? `${archLabel(+w[0])}（${w[1]}）` : "-"}</td></tr>`;
  });
  $("#t-pref").innerHTML = ph;
}

/* ---------- カード需要 ---------- */
function renderDemand() {
  if (!DEMAND || !DEMAND.weeks.length) return;
  const W = DEMAND.weeks.length - 1;
  const showEnergy = $("#demand-energy").checked;
  const nowN = DEMAND.decks[W], prevN = W > 0 ? DEMAND.decks[W - 1] : 0;
  const list = DEMAND.cards
    .filter(([name, cat, cp, nd, basic]) => (showEnergy || !basic) && (!state.demandCat || cat === state.demandCat))
    .map(([name, cat, cp, nd]) => {
      const now = nowN ? cp[W] / nowN : 0, prev = prevN ? cp[W - 1] / prevN : null;
      return { name, cat, now, prev, rate: nowN ? nd[W] / nowN : 0, diff: prev == null ? 0 : now - prev };
    })
    .filter((x) => x.rate >= 0.01 || (x.prev || 0) > 0.05);
  list.sort(state.demandSort === "rise" && prevN ? (a, b) => b.diff - a.diff : (a, b) => b.now - a.now);
  const wk = (i) => `${md(DEMAND.weeks[i])}週`;
  let h = `<tr><th>カード</th><th>${wk(W)}</th>${prevN ? `<th>${wk(W - 1)}</th><th>変化</th>` : ""}<th>採用率</th></tr>`;
  list.slice(0, 120).forEach((x) => {
    const cls = x.diff > 0.05 ? "up" : x.diff < -0.05 ? "down" : "";
    h += `<tr><td>${esc(x.name)}</td><td>${x.now.toFixed(2)}</td>` +
      (prevN ? `<td>${x.prev.toFixed(2)}</td><td class="${cls}">${x.diff > 0 ? "+" : ""}${x.diff.toFixed(2)}</td>` : "") +
      `<td>${pct(x.rate, 0)}</td></tr>`;
  });
  $("#t-demand").innerHTML = h + `<tr><td colspan="6" class="l note">数値は入賞デッキ1つあたりの平均採用枚数。対象 ${wk(W)} ${nowN}デッキ${prevN ? ` / ${wk(W - 1)} ${prevN}デッキ` : ""}。今週分は集計途中のことがあります。</td></tr>`;
}

/* ---------- 大会 ---------- */
function renderEvents() {
  const rows = filt({ useRank: false });
  const evs = {};
  rows.forEach((r) => { (evs[r[0]] ||= []).push(r); });
  const ids = Object.keys(evs).map(Number).sort((a, b) => R.events[b][0].localeCompare(R.events[a][0]));
  let h = `<tr><th>日付</th><th class="l">店舗</th><th class="l">優勝デッキ</th><th class="l">リンク</th></tr>`;
  ids.slice(0, 300).forEach((i) => {
    const e = R.events[i];
    const win = evs[i].find((r) => r[1] === 1);
    h += `<tr><td>${md(e[0])}</td><td class="l">${esc(e[3])}（${esc(e[1])}）</td>` +
      `<td class="l">${win ? (win[3] ? `<a href="${DECK_URL}${esc(win[3])}" target="_blank" rel="noopener">${archLabel(win[2])}</a>` : archLabel(win[2])) : "-"}</td>` +
      `<td class="l">${e[4] ? `<a href="https://players.pokemon-card.com/event/detail/${esc(e[4])}/result" target="_blank" rel="noopener">公式</a> ・ ` : ""}<a href="${esc(e[5])}" target="_blank" rel="noopener">出典</a></td></tr>`;
  });
  $("#t-events").innerHTML = ids.length ? h : `<tr><td class="empty">該当なし</td></tr>`;
}

/* ---------- 分類 ---------- */
function renderReview() {
  if (!REVIEW || !REVIEW.length) {
    $("#review").innerHTML = `<p class="empty">自動分類のデッキはありません。すべてルールで分類されています。</p>`;
    return;
  }
  $("#review").innerHTML = REVIEW.map((x) => `<div class="review-item">
      <strong>${esc(x.name)}</strong> <span class="note">${x.n}デッキ</span>
      <div class="note">よく入っているポケモン：${x.signature.map(esc).join("、") || "-"}</div>
      <pre>  - name: ${esc(x.name)}
    all: [${x.signature.slice(0, 2).map(esc).join(", ")}]</pre></div>`).join("");
}

window.addEventListener("hashchange", () => {
  const h = location.hash.slice(1);
  if (h && h !== state.tab && $(`#tab-${h}`)) setTab(h);
});

load();
