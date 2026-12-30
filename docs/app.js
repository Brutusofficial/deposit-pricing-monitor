// The dashboard. It only displays numbers: every calculation happens in Python, behind the API.
"use strict";

const $ = (id) => document.getElementById(id);
const decimals = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const whole = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 0 });
const num = (value) => decimals.format(value).replace("-", "−");
const percent = (value) => "%" + num(value);
const longDate = (iso) =>
  new Date(iso + "T00:00").toLocaleDateString("tr-TR", { day: "numeric", month: "long", year: "numeric" });
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const state = { snapshot: null, selected: "deposit_3m", history: [], weeks: 156 };
let chart = null;

// The public demo has no server. `export` marks the page and stores the API answers as files.
const demo = document.documentElement.dataset.demo === "true";

async function get(path) {
  if (demo) {
    if (path.startsWith("scenario?")) return demoScenario(new URLSearchParams(path.split("?")[1]));
    path = path.replace("/", "_") + ".json";
  }
  const response = await fetch((demo ? "data/" : "api/") + path);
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
const isEven = (gap) => Math.abs(gap) < 0.05;
const side = (gap) => (gap < 0 ? "ucuz" : "pahalı");

function drawMarket() {
  const w = state.snapshot.week;
  fillList($("market"), [
    ["Politika faizi", percent(w.policy_rate)],
    ["TCMB fonlama faizi (AOFM)", percent(w.funding_cost)],
    ["TLREF", percent(w.tlref)],
    ["Yıllık enflasyon", percent(w.inflation)],
    ["12 ay sonrası beklenti", percent(w.expected_inflation)],
  ]);
}

function drawConclusion() {
  const b = selectedBucket(), gap = gapOf(b);
  $("conclusion").textContent = isEven(gap)
    ? `${b.label} mevduat ile TCMB fonlaması aynı maliyette.`
    : `${b.label} mevduat, TCMB’den borçlanmaktan ${num(Math.abs(gap))} puan ${side(gap)}.`;

  const misleading = !isEven(gap) && (b.naive_spread > 0) !== (gap > 0);
  $("table-note").textContent =
    `${b.label} vadede yayımlanan ${percent(b.published)}, ${b.days} günlük basit faizde ${percent(b.simple)} eder` +
    (b.usable_cost === null ? ". " : `, zorunlu karşılıkla ${percent(b.usable_cost)} olur. `) +
    (misleading ? `Bu çeviri yapılmasa mevduat ${num(Math.abs(b.naive_spread))} puan ${side(b.naive_spread)} görünürdü. ` : "") +
    (b.days > 92 ? "Uzun vadede fark, faizin değişeceği beklentisini de içerir." : "");
  for (const mark of document.querySelectorAll(".selected-term")) mark.textContent = b.label;
}

function drawRates() {
  const buckets = state.snapshot.buckets;
  const all = buckets.flatMap((b) => [b.published, costOf(b), b.funding]);
  const low = Math.floor(Math.min(...all)), high = Math.ceil(Math.max(...all));
  const place = (element, value) => {
    element.style.left = ((value - low) / (high - low)) * 100 + "%";
    return element;
  };

  const step = Math.max(1, Math.round((high - low) / 4));
  const ticks = [];
  for (let value = low; value <= high; value += step) ticks.push(place(make("span", "", "%" + value), value));
  $("axis").replaceChildren(...ticks);

  $("rates").replaceChildren(...buckets.map((b) => {
    const cost = costOf(b), gap = gapOf(b), chosen = b.series_id === state.selected;
    const row = make("tr", chosen ? "selected" : "");

    const radio = make("input");
    Object.assign(radio, { type: "radio", name: "term", value: b.series_id, checked: chosen });
    radio.onchange = () => select(b.series_id);
    const label = make("label");
    label.append(radio, b.label);
    const term = make("td");
    term.append(label);
    row.onclick = (event) => {
      if (!label.contains(event.target)) radio.click();
    };

    const move = place(make("span", "move"), Math.min(cost, b.published));
    move.style.width = (Math.abs(b.published - cost) / (high - low)) * 100 + "%";
    const track = make("span", "track");
    track.setAttribute("aria-hidden", "true"); // the same numbers are in the cells
    track.append(move, place(make("span", "key ring"), b.published),
      place(make("span", "key tick"), b.funding), place(make("span", "key dot"), cost));
    const plot = make("td", "plot");
    plot.append(track);

    const result = make("td", "gap");
    if (isEven(gap)) result.textContent = "aynı";
    else result.append(make("b", "", num(Math.abs(gap))), make("span", "unit", " puan"), ` ${side(gap)}`);

    row.append(term, make("td", "", num(b.published)), make("td", "real", num(cost)),
      make("td", "", num(b.funding)), plot, result);
    return row;
  }));
}

function drawMore() {
  const columns = [
    ["Basit faiz", (b) => b.simple],
    ["TLREF’e göre fark", (b) => b.spread_tlref],
    ["Politika faizine göre fark", (b) => b.spread_policy],
    ["Reel, geçmiş enflasyon", (b) => b.real_past],
    ["Reel, beklenen enflasyon", (b) => b.real_expected],
  ];
  const head = make("tr");
  head.append(...["Vade", ...columns.map(([name]) => name)].map((name) => make("th", "", name)));
  $("more").replaceChildren(head, ...state.snapshot.buckets.map((b) => {
    const row = make("tr");
    row.append(make("td", "", b.label),
      ...columns.map(([, value]) => make("td", "", value(b) === null ? "yok" : num(value(b)))));
    return row;
  }));
}

function drawSignals() {
  const { signals, naive_sign_errors: errors } = state.snapshot;
  const items = signals.length ? signals.map((s) => s.text) : ["Bu hafta eşikleri aşan bir hareket yok."];
  $("naive").textContent = `3 aya kadar vadede bu çeviri yapılmasa, 2019’dan beri ${errors.total} haftanın ` +
    `${errors.wrong} tanesinde ucuz ve pahalı yer değiştirirdi.`;
  $("signals").replaceChildren(...items.map((text) => make("li", "", text)));
}

// The note was written by a language model, so the page always says who wrote it and what was checked.
function drawNote(note) {
  const table = (head, rows) => {
    const headRow = make("tr");
    headRow.append(...head.map((text) => make("th", "", text)));
    $("note-table").replaceChildren(headRow, ...rows.map((cells) => {
      const row = make("tr");
      row.append(...cells.map((text) => make("td", "", text)));
      return row;
    }));
  };
  const summary = $("note-details").querySelector("summary");
  $("note-details").hidden = note.status === "missing";

  if (note.status === "published") {
    $("note-body").replaceChildren(make("p", "lead", note.headline), make("p", "", note.sentences.join(" ")));
    $("note-status").textContent =
      `${note.model} yazdı. Otomatik doğrulayıcı, nottaki ${note.checked.length} sayının tamamını veriyle eşleştirdi.`;
    summary.textContent = "Sayılar nereden geldi?";
    table(["Notta", "Veride"], note.checked.map((c) => [c.text, c.description]));
    return;
  }
  const text = {
    missing: "Bu hafta için not yazılmadı. Yazdırmak için: python -m deposit_monitor note",
    rejected: `${note.model} ${note.attempts} kez denedi, hiçbiri doğrulamadan geçmedi. Not yayımlanmadı.`,
    outdated: "Not yazıldıktan sonra veri veya kurallar değişti. Artık doğrulamadan geçmediği için yayından kaldırıldı.",
  }[note.status];
  $("note-body").replaceChildren();
  $("note-status").textContent = text;
  if (note.problems) {
    summary.textContent = "Doğrulayıcı ne buldu?";
    table(["Notta", "Sorun"], note.problems.map((p) => [p.text, p.detail]));
  }
}

function drawChart() {
  const rows = state.weeks ? state.history.slice(-state.weeks) : state.history;
  const ink = css("--ink"), quiet = css("--ink-2"), line = css("--rule");
  const series = [
    { name: "Mevduat", key: "deposit", color: css("--blue-pen") },
    { name: "TCMB fonlaması", key: "funding", color: css("--red-pen") },
    { name: "Politika faizi", key: "policy", color: quiet, dashed: true },
  ];
  const last = rows.at(-1);
  $("chart").setAttribute("aria-label",
    `Çizgi grafik, son hafta: mevduat ${percent(last.deposit)}, TCMB fonlaması ${percent(last.funding)}, ` +
    `politika faizi ${percent(last.policy)}.`);

  chart ??= echarts.init($("chart"), null, { renderer: "svg" });
  chart.setOption({
    animation: false,
    textStyle: { fontFamily: "Barlow, Segoe UI, sans-serif", color: ink },
    grid: { left: 40, right: 8, top: 40, bottom: 28 },
    legend: { top: 0, left: 0, itemGap: 22, itemWidth: 22, itemHeight: 2, textStyle: { color: ink, fontSize: 14 } },
    xAxis: {
      type: "time",
      axisLine: { lineStyle: { color: ink } },
      axisTick: { show: false },
      axisLabel: { color: quiet, fontSize: 13, hideOverlap: true, formatter: { year: "{yyyy}", month: "{MM}.{yyyy}" } },
    },
    yAxis: {
      type: "value", scale: true,
      axisLabel: { color: quiet, fontSize: 13, formatter: "%{value}" },
      splitLine: { lineStyle: { color: line } },
    },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "line", lineStyle: { color: ink, width: 1, type: "solid" } },
      backgroundColor: "#fff", borderColor: ink, borderRadius: 2, textStyle: { color: ink, fontSize: 14 },
      extraCssText: "box-shadow:none",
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
    key.style.cssText = `display:inline-block;width:14px;height:3px;margin-right:8px;vertical-align:middle;background:${s.color}`;
    entry.append(key, make("b", "", percent(row[s.key])), ` ${s.name}`);
    box.append(entry);
  }
  box.append(make("div", "", isEven(row.spread)
    ? "Mevduat ve fonlama aynı"
    : `Mevduat ${num(Math.abs(row.spread))} puan ${side(row.spread)}`));
  return box;
}

// Calculator fields hold Turkish numbers: 1.000.000 and 37,75. A typed 37.75 works too.
function readField(input) {
  const text = input.value.trim();
  const plain = input.dataset.digits && !text.includes(",") ? text : text.replace(/\./g, "").replace(",", ".");
  const value = /^\d+(\.\d+)?$/.test(plain) ? Number(plain) : NaN;
  const valid = value >= Number(input.dataset.min) && value <= Number(input.dataset.max) &&
    (input.dataset.digits || Number.isInteger(value));
  input.setAttribute("aria-invalid", !valid);
  return valid ? value : null;
}

function writeField(input, value) {
  input.value = input.dataset.digits ? decimals.format(value) : whole.format(value);
}

// Demo only: the same formulas as rates.py and analytics.scenario(). Every constant comes from
// Python through a file, and tests/test_export.py compares the results with the Python version.
let demoInputs = null;
async function demoScenario(query) {
  demoInputs ??= await get("scenario_inputs");
  return computeScenario(demoInputs, ...["days", "rate", "amount", "funding_rate"].map((k) => Number(query.get(k))));
}

function computeScenario(inputs, days, rate, amount, aofm) {
  const year = 365;
  const bucket = inputs.buckets.find((b) => days <= b.max_days);
  const locked = bucket.reserve_ratio / 100;
  const reserveYield = aofm * inputs.reserve_yield_share;
  const funding = (((1 + aofm / 100 / year) ** days - 1) * year / days) * 100;
  const cost = (rate - locked * reserveYield) / (1 - locked);
  const net = rate * (1 - bucket.withholding_tax / 100);
  const netCompound = (1 + (net / 100) * days / year) ** (year / days);
  return {
    reserve_ratio: bucket.reserve_ratio,
    usable_cost: cost,
    margin: funding - cost,
    margin_lira: ((funding - cost) / 100) * amount * (1 - locked) * days / year,
    break_even: (1 - locked) * funding + locked * reserveYield,
    market_rate: (((1 + bucket.published / 100) ** (days / year) - 1) * year / days) * 100,
    customer_net: net,
    customer_real: (netCompound / (1 + inputs.expected_inflation / 100) - 1) * 100,
  };
}

let scenarioRequest = 0;
async function drawScenario() {
  const [days, rate, funding, amount] = ["days", "rate", "funding", "amount"].map((id) => readField($(id)));
  // While typing, several requests can be open. Only the answer to the newest one is shown.
  const request = ++scenarioRequest;
  const missing = [
    [days, "Vade 1 ile 365 gün arasında olmalı."],
    [rate, "Müşteri faizi 0 ile 150 arasında olmalı."],
    [funding, "Fonlama faizi 0 ile 150 arasında olmalı."],
    [amount, "Tutar sıfırdan büyük bir tam sayı olmalı."],
  ].find(([value]) => value === null);
  if (missing) {
    $("verdict").textContent = missing[1];
    $("result").replaceChildren();
    return;
  }

  let s;
  try {
    s = await get("scenario?" + new URLSearchParams({ days, rate, amount, funding_rate: funding }));
  } catch (error) {
    if (request === scenarioRequest) $("verdict").textContent = `Hesaplanamadı: ${error.message}`;
    return;
  }
  if (request !== scenarioRequest) return;

  $("verdict").textContent = isEven(s.margin)
    ? "Başabaş. TCMB’den borçlanmakla aynı maliyet."
    : `TCMB’den borçlanmaktan ${num(Math.abs(s.margin))} puan ${side(-s.margin)}. ${days} günde ` +
      `${whole.format(Math.abs(s.margin_lira))} TL ${s.margin > 0 ? "daha az" : "daha fazla"} maliyet.`;
  fillList($("result"), [
    ["Başabaş faiz", percent(s.break_even)],
    ["Sektörün bu vadede ödediği", percent(s.market_rate)],
    [`Gerçek maliyet, %${whole.format(s.reserve_ratio)} karşılıkla`, percent(s.usable_cost)],
    ["Müşteriye kalan, stopaj sonrası", percent(s.customer_net)],
    ["Müşterinin reel getirisi (beklenen)", percent(s.customer_real)],
  ]);
}

async function select(seriesId) {
  state.selected = seriesId;
  const hadFocus = document.activeElement?.name === "term";
  drawConclusion();
  drawRates();
  if (hadFocus) document.querySelector('input[name="term"]:checked').focus();
  const b = selectedBucket();
  writeField($("days"), b.days);
  writeField($("rate"), b.simple);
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

function listen() {
  $("scenario").addEventListener("input", drawScenario);
  $("scenario").addEventListener("submit", (event) => event.preventDefault());
  $("scenario").addEventListener("change", (event) => {
    const value = readField(event.target);
    if (value !== null) writeField(event.target, value);
  });
  // Arrow keys change a field by one step, as in a normal number box.
  $("scenario").addEventListener("keydown", (event) => {
    const direction = { ArrowUp: 1, ArrowDown: -1 }[event.key];
    const value = direction && readField(event.target);
    if (!direction || value === null) return;
    event.preventDefault();
    const { step, min, max } = event.target.dataset;
    writeField(event.target, Math.min(Number(max), Math.max(Number(min), value + direction * Number(step))));
    drawScenario();
  });
  const ranges = document.querySelectorAll(".ranges button");
  for (const button of ranges) {
    button.onclick = () => {
      state.weeks = Number(button.dataset.weeks);
      for (const other of ranges) other.setAttribute("aria-pressed", other === button);
      drawChart();
    };
  }
  addEventListener("resize", () => chart?.resize());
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
  $("rules").textContent = `Zorunlu karşılık ve stopaj oranları ${longDate(checked)} tarihinde kontrol edildi.`;
  const age = Math.floor((Date.now() - new Date(week.day)) / 86400000);
  if (demo) $("demo").hidden = false;
  else if (age > 21) showNotice(`Veri ${age} gün önceye ait. Güncellemek için: python -m deposit_monitor update`);

  $("content").hidden = false;
  writeField($("funding"), week.funding_cost);
  writeField($("amount"), 1000000);
  drawMarket();
  drawMore();
  drawSignals();
  listen();
  get("note").then(drawNote).catch((error) => {
    drawNote({ status: "missing" });
    $("note-status").textContent = `Not yüklenemedi: ${error.message}`;
  });
  await select(state.selected);
}

start();
