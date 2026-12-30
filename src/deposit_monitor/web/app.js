// The dashboard. It only displays numbers: every calculation happens in Python, behind the API.
"use strict";

const $ = (id) => document.getElementById(id);
const format = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const lira = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 0 });
const minus = (text) => text.replace("-", "−");
const num = (value) => minus(format.format(value));
const signed = (value) => (value > 0 ? "+" : "") + num(value);
const percent = (value) => "%" + num(value);
const longDate = (iso) =>
  new Date(iso + "T00:00").toLocaleDateString("tr-TR", { day: "numeric", month: "long", year: "numeric" });
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const state = { snapshot: null, selected: "deposit_3m", history: [], weeks: 156 };
let chart = null;

async function get(path) {
  const response = await fetch("api/" + path);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : `HTTP ${response.status}`);
  return body;
}

// Text always goes through textContent, so data can never be read as HTML.
function make(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function fillList(list, pairs) {
  list.replaceChildren(...pairs.map(([name, value]) => {
    const row = make("div");
    row.append(make("dt", "", name), make("dd", "", value));
    return row;
  }));
}

const selectedBucket = () => state.snapshot.buckets.find((b) => b.series_id === state.selected);
// Before the reserve rules we checked came into force there is no adjusted figure.
const costOf = (b) => b.usable_cost ?? b.simple;
const gapOf = (b) => b.spread_usable ?? b.spread_funding;
const side = (gap) => (Math.abs(gap) < 0.05 ? "aynı" : gap < 0 ? "ucuz" : "pahalı");
const sideClass = (gap) => (Math.abs(gap) < 0.05 ? "" : gap < 0 ? "cheap" : "dear");

function drawHeadline() {
  const b = selectedBucket();
  const gap = gapOf(b);
  $("headline").textContent = side(gap) === "aynı"
    ? `${b.label} mevduatın maliyeti, TCMB fonlamasıyla aynı.`
    : `${b.label} mevduat, TCMB’den borçlanmaktan ${num(Math.abs(gap))} puan ${side(gap)}.`;
  const misleading = (b.naive_spread > 0) !== (gap > 0);
  $("headline-note").textContent =
    `Yayımlanan ${percent(b.published)} bileşik faiz, ${b.days} günlük basit faizde ${percent(b.simple)} eder. ` +
    (misleading
      ? `Bu dönüşüm yapılmazsa mevduat ${num(Math.abs(b.naive_spread))} puan ${side(b.naive_spread)} görünür.`
      : "") +
    (b.days > 92 ? " Uzun vadede fark, faizin değişeceği beklentisini de içerir." : "");
}

function drawMarket() {
  const w = state.snapshot.week;
  fillList($("market"), [
    ["Politika faizi", percent(w.policy_rate)],
    ["Fiili TCMB fonlaması (AOFM)", percent(w.funding_cost)],
    ["TLREF", percent(w.tlref)],
    ["Yıllık enflasyon", percent(w.inflation)],
    ["12 ay sonrası beklenti", percent(w.expected_inflation)],
    ["Ticari kredi ile mevduat farkı", num(state.snapshot.loan_margin) + " puan"],
  ]);
}

function drawLadder() {
  const buckets = state.snapshot.buckets;
  const all = buckets.flatMap((b) => [b.published, costOf(b), b.funding]);
  const low = Math.min(...all), high = Math.max(...all);
  const place = (element, value) => {
    element.style.left = ((value - low) / (high - low)) * 100 + "%";
    return element;
  };

  $("ladder").replaceChildren(...buckets.map((b) => {
    const cost = costOf(b), gap = gapOf(b), chosen = b.series_id === state.selected;
    const row = make("button", "rung");
    row.type = "button";
    row.setAttribute("role", "radio");
    row.setAttribute("aria-checked", chosen);
    row.tabIndex = chosen ? 0 : -1;
    row.setAttribute("aria-label",
      `${b.label}: yayımlanan ${percent(b.published)}, gerçek maliyet ${percent(cost)}, ` +
      `TCMB fonlaması ${percent(b.funding)}, fark ${num(gap)} puan`);
    row.onclick = () => select(b.series_id);

    const name = make("span", "rung-name", b.label);
    name.append(make("small", "", `${b.days} gün`));

    const track = make("span", "track");
    const shift = place(make("span", "shift"), Math.min(cost, b.published));
    shift.style.width = (Math.abs(b.published - cost) / (high - low)) * 100 + "%";
    track.append(
      shift,
      place(make("span", "mark ring"), b.published),
      place(make("span", "mark tick"), b.funding),
      place(make("span", "mark dot"), cost),
      place(make("span", "value quiet", num(b.published)), b.published),
      place(make("span", "value", num(b.funding)), b.funding),
      place(make("span", "value strong", num(cost)), cost),
    );

    const result = make("span", "gap");
    result.append(make("b", "", signed(gap)), make("small", sideClass(gap), `puan ${side(gap)}`));
    row.append(name, track, result);
    return row;
  }));
}

function drawTable() {
  const head = ["Vade", "Yayımlanan (bileşik)", "Basit", "Zorunlu karşılık sonrası", "TCMB fonlaması",
    "Fark", "TLREF’e göre", "Politika faizine göre", "Reel (geçmiş)", "Reel (beklenen)"];
  const headRow = make("tr");
  headRow.append(...head.map((text) => make("th", "", text)));
  const rows = state.snapshot.buckets.map((b) => {
    const row = make("tr");
    const cells = [b.published, b.simple, b.usable_cost, b.funding, gapOf(b), b.spread_tlref, b.spread_policy,
      b.real_past, b.real_expected];
    row.append(make("td", "", b.label), ...cells.map((v) => make("td", "", v === null ? "yok" : num(v))));
    return row;
  });
  $("table").replaceChildren(headRow, ...rows);
}

function drawSignals() {
  const { signals, naive_sign_errors: errors } = state.snapshot;
  $("signals").replaceChildren(...(signals.length
    ? signals.map((s) => make("li", "", s.text))
    : [make("li", "", "Bu hafta eşikleri aşan bir hareket yok.")]));
  $("naive").textContent =
    `Bileşik faizden basit faizi doğrudan çıkarmak, ${errors.total} haftanın ${errors.wrong} tanesinde ` +
    "ters yönü gösterirdi (3 aya kadar vade).";
}

function drawChart() {
  const rows = state.weeks ? state.history.slice(-state.weeks) : state.history;
  const ink = css("--ink"), quiet = css("--ink-2"), line = css("--line");
  const series = [
    { name: "Mevduat", key: "deposit", color: css("--deposit") },
    { name: "TCMB fonlaması", key: "funding", color: css("--funding") },
    { name: "Politika faizi", key: "policy", color: quiet, dashed: true },
  ];
  const last = rows.at(-1);
  $("history-title").textContent = `${selectedBucket().label} mevduat ve fonlama maliyeti`;
  $("chart").setAttribute("aria-label",
    `Çizgi grafik, son hafta: mevduat ${percent(last.deposit)}, TCMB fonlaması ${percent(last.funding)}, ` +
    `politika faizi ${percent(last.policy)}.`);

  chart ??= echarts.init($("chart"), null, { renderer: "svg" });
  chart.setOption({
    animation: false,
    textStyle: { fontFamily: "Archivo, system-ui, sans-serif", color: ink },
    grid: { left: 36, right: 16, top: 40, bottom: 26 },
    legend: { top: 0, left: 0, itemWidth: 18, itemHeight: 2, textStyle: { color: quiet, fontSize: 13 } },
    xAxis: {
      type: "time",
      axisLine: { lineStyle: { color: line } },
      axisTick: { show: false },
      axisLabel: { color: quiet, hideOverlap: true, formatter: { year: "{yyyy}", month: "{MM}.{yyyy}" } },
    },
    yAxis: {
      type: "value", scale: true,
      axisLabel: { color: quiet, formatter: "%{value}" },
      splitLine: { lineStyle: { color: line } },
    },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "line", lineStyle: { color: quiet, width: 1, type: "solid" } },
      backgroundColor: css("--surface"), borderColor: line, textStyle: { color: ink, fontSize: 13 },
      formatter: (points) => tooltip(rows[points[0].dataIndex], series),
    },
    series: series.map((s) => ({
      name: s.name, type: "line", symbol: "none", step: s.dashed ? "end" : false,
      data: rows.map((r) => [r.day, r[s.key]]),
      lineStyle: { width: s.dashed ? 1.5 : 2, color: s.color, type: s.dashed ? "dashed" : "solid" },
      itemStyle: { color: s.color },
      emphasis: { disabled: true },
    })),
  }, true);
}

function tooltip(row, series) {
  const box = make("div");
  box.append(make("div", "", longDate(row.day) + " haftası"));
  for (const s of series) {
    const entry = make("div");
    const key = make("span");
    key.style.cssText = `display:inline-block;width:14px;height:2px;margin-right:8px;vertical-align:middle;background:${s.color}`;
    entry.append(key, make("b", "", percent(row[s.key])), ` ${s.name}`);
    box.append(entry);
  }
  box.append(make("div", "", `Fark ${signed(row.spread)} puan`));
  return box;
}

let scenarioRequest = 0;
async function drawScenario() {
  const days = Number($("days").value), rate = Number($("rate").value);
  const funding = Number($("funding").value), amount = Number($("amount").value.replace(/\D/g, ""));
  $("days-out").textContent = `${days} gün`;
  $("rate-out").textContent = percent(rate);
  $("funding-out").textContent = percent(funding);
  $("amount").value = amount ? lira.format(amount) : "";
  if (!amount) {
    $("verdict").textContent = "Sıfırdan büyük bir tutar girin.";
    $("result").replaceChildren();
    return;
  }

  // Dragging a slider sends many requests. Only the answer to the newest one is shown.
  const request = ++scenarioRequest;
  const query = new URLSearchParams({ days, rate, amount, funding_rate: funding });
  let s;
  try {
    s = await get("scenario?" + query);
  } catch (error) {
    if (request === scenarioRequest) $("verdict").textContent = `Hesaplanamadı: ${error.message}`;
    return;
  }
  if (request !== scenarioRequest) return;

  $("verdict").className = "verdict " + sideClass(-s.margin);
  $("verdict").textContent = Math.abs(s.margin) < 0.05
    ? "Başabaş: TCMB’den borçlanmakla aynı maliyet."
    : `TCMB’den borçlanmaktan ${num(Math.abs(s.margin))} puan ${side(-s.margin)}, ` +
      `${days} günde ${lira.format(Math.abs(s.margin_lira))} TL ${s.margin > 0 ? "tasarruf" : "ek maliyet"}.`;
  fillList($("result"), [
    ["Başabaş faiz", percent(s.break_even)],
    ["Bu vadede sektör ortalaması", percent(s.market_rate)],
    [`Gerçek maliyet (%${lira.format(s.reserve_ratio)} zorunlu karşılıkla)`, percent(s.usable_cost)],
    ["Müşterinin stopaj sonrası faizi", percent(s.customer_net)],
    ["Müşterinin beklenen reel getirisi", percent(s.customer_real)],
  ]);
}

async function select(seriesId) {
  const changed = seriesId !== state.selected;
  state.selected = seriesId;
  drawHeadline();
  drawLadder();
  if (changed) document.querySelector('.rung[aria-checked="true"]').focus();
  const b = selectedBucket();
  $("days").value = b.days;
  $("rate").value = Math.round(b.simple * 4) / 4;
  drawScenario();
  const history = await get("history/" + seriesId);
  if (seriesId !== state.selected) return;
  state.history = history;
  drawChart();
}

function showNotice(text) {
  $("notice").textContent = text;
  $("notice").hidden = false;
}

async function start() {
  try {
    state.snapshot = await get("snapshot");
  } catch (error) {
    showNotice(`Veri yüklenemedi: ${error.message}`);
    return;
  }
  const { week, rules_checked_on: checked } = state.snapshot;
  $("week").textContent = `${longDate(week.day)} haftası`;
  $("rules").textContent = `Zorunlu karşılık ve stopaj kuralları ${longDate(checked)} tarihinde kontrol edildi.`;
  const age = Math.floor((Date.now() - new Date(week.day)) / 86400000);
  if (age > 21) showNotice(`Veri ${age} gün önceye ait. Güncellemek için: python -m deposit_monitor update`);

  $("main").hidden = false;
  $("funding").value = Math.round(week.funding_cost * 4) / 4;
  drawMarket();
  drawTable();
  drawSignals();
  await select(state.selected);

  $("scenario").addEventListener("input", drawScenario);
  $("scenario").addEventListener("submit", (event) => event.preventDefault());
  // Arrow keys move between maturities, as in any group of radio buttons.
  $("ladder").addEventListener("keydown", (event) => {
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const ids = state.snapshot.buckets.map((b) => b.series_id);
    select(ids[(ids.indexOf(state.selected) + step + ids.length) % ids.length]);
  });
  for (const button of document.querySelectorAll(".ranges button")) {
    button.onclick = () => {
      state.weeks = Number(button.dataset.weeks);
      for (const other of document.querySelectorAll(".ranges button")) {
        other.setAttribute("aria-pressed", other === button);
      }
      drawChart();
    };
  }
  addEventListener("resize", () => chart?.resize());
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", drawChart);
}

start();
