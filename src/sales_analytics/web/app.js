"use strict";

const $ = (id) => document.getElementById(id);
const data = JSON.parse($("data").textContent);
for (const name of ["monthly", "timing", "styleMonthly", "largeLines"]) {
  const { columns, rows } = data[name];
  data[name] = rows.map((row) => Object.fromEntries(columns.map((column, i) => [column, row[i]])));
}

const LAST = data.months.length - 1;
const STEPS = [500, 750, 1000, 1500, 2000, 3000, 4000, 5000, 7500, 10000, 15000, 20000, 30000, 50000, 100000];
const FEW_STYLES = 12;
const state = { from: 0, to: LAST, market: -1, apart: false, threshold: 5000, allStyles: false, sort: "credit", down: true };

/* Numbers. Amounts are whole thousandths of a pound, so adding them never loses anything. */
const whole = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 0 });
const pounds = (amount) => (amount < 0 ? "-£" : "£") + whole.format(Math.abs(amount) / 1000);
const share = (part, total, digits = 2) => (total ? ((100 * part) / total).toFixed(digits) + "%" : "–");
const add = (rows, name) => rows.reduce((sum, row) => sum + row[name], 0);
const inScope = (row) => row.month >= state.from && row.month <= state.to && (state.market < 0 || row.market === state.market);

function totals(rows) {
  const gross = add(rows, "gross");
  const credit = add(rows, "credit");
  const correctedGross = add(rows, "correctedGross");
  const correctedCredit = add(rows, "correctedCredit");
  return {
    gross: state.apart ? gross - correctedGross : gross,
    credit: state.apart ? credit - correctedCredit : credit,
    net: state.apart ? gross - correctedGross - (credit - correctedCredit) : gross - credit,
    booked: { gross, credit },
    kept: { gross: gross - correctedGross, credit: credit - correctedCredit },
    correctedGross,
    correctedCredit,
  };
}

/* Building elements. Names from the data only ever become text. */
function build(namespace, tag, attributes = {}, ...children) {
  const node = namespace ? document.createElementNS(namespace, tag) : document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children.filter((child) => child !== null));
  return node;
}
const h = (...parts) => build(null, ...parts);
const s = (...parts) => build("http://www.w3.org/2000/svg", ...parts);

function show(id, value, text) {
  $(id).value = text;
  $(id).dataset.value = value;
}

function monthName(month) {
  const { label } = data.months[month];
  return month === LAST && data.lastMonthIsPartial ? `${label} (to ${dayName(data.lastDay)})` : label;
}
const dayName = (day) =>
  new Date(day + "T00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

/* Key figures */
function drawFigures() {
  const rows = data.monthly.filter(inScope);
  const now = totals(rows);
  const orders = add(rows, state.apart ? "ordersKept" : "orders");
  const period = state.from === state.to ? monthName(state.from) : `${data.months[state.from].label} to ${monthName(state.to)}`;
  $("scope").textContent = `${period}, ${state.market < 0 ? "all markets" : data.markets[state.market]}`;
  show("net", now.net, pounds(now.net));
  show("credit", now.credit, pounds(now.credit));
  show("rate", now.gross ? now.credit / now.gross : "", share(now.credit, now.gross));
  show("orders", orders, whole.format(orders));
  $("net-note").textContent = `Gross ${pounds(now.gross)}`;
  $("credit-note").textContent = `${state.apart ? "Leaves out" : "Includes"} ${pounds(now.correctedCredit)} of invoice corrections`;
  $("rate-note").textContent = state.apart
    ? `${share(now.booked.credit, now.booked.gross)} as booked`
    : `${share(now.kept.credit, now.kept.gross)} without invoice corrections`;
  $("orders-note").textContent = orders ? `${pounds(now.gross / orders)} gross per order` : "No orders in this selection";
}

/* Axes */
function ticks(low, high, count) {
  const rough = (high - low) / count || 1;
  const size = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].find((factor) => factor * size >= rough) * size;
  const marks = [];
  for (let mark = Math.ceil(low / step) * step; mark <= high + step / 1e6; mark += step) marks.push(mark);
  return marks;
}

function axisPounds(amount, highest) {
  if (!amount) return "£0";
  const value = amount / 1000;
  if (highest >= 1e9) return `£${+(value / 1e6).toFixed(1)}M`;
  if (highest >= 1e7) return `£${+(value / 1e3).toFixed(1)}K`;
  return `£${whole.format(value)}`;
}

function monthTicks(width) {
  const count = state.to - state.from + 1;
  const step = [1, 3, 6, 12].find((months) => (width / count) * months >= 58) ?? 12;
  const marks = [];
  for (let month = state.from; month <= state.to; month++) {
    const [year, number] = data.months[month].key.split("-").map(Number);
    if (step > 1 && (number - 1) % step) continue;
    const name = data.months[month].label.split(" ")[0];
    marks.push([month, number === 1 || !marks.length ? `${name} ${year}` : name]);
  }
  return marks;
}

function column(x, from, to, width, style) {
  const height = Math.abs(from - to);
  if (height < 0.5) return null;
  const round = Math.min(4, height, width / 2);
  const up = to < from ? 1 : -1;
  return s("path", {
    class: style,
    d: `M${x},${from} V${to + up * round} Q${x},${to} ${x + round},${to} H${x + width - round} Q${x + width},${to} ${x + width},${to + up * round} V${from} Z`,
  });
}

/* Net sales and credits share one set of months, each with its own scale. */
function drawMonths() {
  const box = $("months-chart");
  const width = box.clientWidth;
  const months = [];
  for (let month = state.from; month <= state.to; month++) {
    months.push({ month, ...totals(data.monthly.filter((row) => inScope(row) && row.month === month)) });
  }
  const left = 50;
  const band = (width - left) / months.length;
  const bar = Math.max(2, Math.min(24, band - 2));
  const x = (i) => left + i * band + (band - bar) / 2;
  const picture = s("svg", { height: 392, "aria-hidden": "true" });
  const hover = s("rect", { class: "band", y: 0, height: 366, width: band, rx: 4, visibility: "hidden" });
  picture.append(hover);

  function panel(title, top, height, values, draw) {
    const high = Math.max(...values, 1000);
    const low = Math.min(...values, 0);
    const y = (amount) => top + ((high - amount) / (high - low)) * height;
    picture.append(s("text", { class: "title", x: 0, y: top - 14 }, title));
    for (const mark of ticks(low, high, 3)) {
      picture.append(
        s("line", { class: mark ? "grid" : "base", x1: left, x2: width, y1: y(mark), y2: y(mark) }),
        s("text", { x: left - 8, y: y(mark) + 4, "text-anchor": "end" }, axisPounds(mark, high)),
      );
    }
    months.forEach((row, i) => picture.append(...draw(row, i, y).filter(Boolean)));
    return y;
  }

  panel("Net product sales", 28, 124, months.map((row) => row.net), (row, i, y) => [column(x(i), y(0), y(row.net), bar, "b-net")]);

  const other = (row) => row.kept.credit;
  const y = panel("Cancelled or returned", 204, 158, months.map((row) => row.credit), (row, i, y) => {
    const corrected = state.apart ? 0 : row.correctedCredit;
    const middle = y(other(row));
    const gap = corrected && other(row) && y(0) - middle > 3 ? 2 : 0;
    return [
      other(row) && corrected ? s("rect", { class: "b-other", x: x(i), y: middle, width: bar, height: y(0) - middle }) : column(x(i), y(0), middle, bar, "b-other"),
      column(x(i), middle - gap, y(row.credit), bar, "b-corrected"),
    ];
  });
  const peak = months.reduce((best, row, i) => (row.credit > months[best].credit ? i : best), 0);
  if (months[peak].credit > 0) {
    const anchor = x(peak) > width - 90 ? "end" : "start";
    const at = anchor === "end" ? x(peak) - 6 : x(peak) + bar + 6;
    picture.append(s("text", { class: "value halo", x: at, y: y(months[peak].credit) + 11, "text-anchor": anchor }, pounds(months[peak].credit)));
  }
  for (const [month, name] of monthTicks(width - left)) {
    const at = left + (month - state.from + 0.5) * band;
    const anchor = at > width - 26 ? "end" : "middle";
    picture.append(s("text", { x: anchor === "end" ? width : at, y: 382, "text-anchor": anchor }, name));
  }

  const describe = (row) => [
    ["Net product sales", pounds(row.net)],
    ["Cancelled or returned", pounds(row.credit)],
    ["Invoice corrections", state.apart ? `${pounds(row.correctedCredit)}, set aside` : pounds(row.correctedCredit)],
    ["Share of gross sales", share(row.credit, row.gross)],
  ];
  const tip = tooltip(box, picture);
  let current = -1;
  const point = (i) => {
    current = i;
    hover.setAttribute("x", left + i * band);
    hover.setAttribute("visibility", "visible");
    tip.show(monthName(months[i].month), describe(months[i]), left + (i + 0.5) * band, 210);
  };
  const leave = () => {
    current = -1;
    hover.setAttribute("visibility", "hidden");
    tip.hide();
  };
  picture.onpointermove = (event) => {
    const i = Math.floor((event.clientX - picture.getBoundingClientRect().left - left) / band);
    if (i >= 0 && i < months.length) point(i);
    else leave();
  };
  picture.onpointerleave = leave;
  box.onblur = leave;
  box.onkeydown = (event) => {
    const next = { ArrowRight: current + 1, ArrowLeft: current < 0 ? months.length - 1 : current - 1, Home: 0, End: months.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    point(Math.max(0, Math.min(months.length - 1, next)));
    tip.speak();
  };

  $("partial").hidden = !(data.lastMonthIsPartial && state.to === LAST);
  $("partial").textContent = `The data ends on ${dayName(data.lastDay)}, so the last month is not complete.`;
  fill("months-table", ["Month", "Gross product sales", "Cancelled or returned", "Of these, invoice corrections", "Net product sales", "Share of gross"], months.map((row) => [
    monthName(row.month), pounds(row.booked.gross), pounds(row.booked.credit), pounds(row.correctedCredit), pounds(row.booked.gross - row.booked.credit), share(row.credit, row.gross),
  ]));
}

function tooltip(box, picture) {
  const tip = h("div", { class: "tip" });
  const voice = h("p", { class: "quiet", role: "status" });
  tip.hidden = true;
  box.replaceChildren(picture, tip, voice);
  let words = "";
  return {
    show(title, pairs, x, y) {
      tip.replaceChildren(h("strong", {}, title), h("dl", {}, ...pairs.flatMap(([name, value]) => [h("dt", {}, name), h("dd", {}, value)])));
      words = `${title}. ${pairs.map(([name, value]) => `${name} ${value}`).join(". ")}`;
      tip.hidden = false;
      const room = box.clientWidth - tip.offsetWidth;
      const beside = x + 18 > room ? x - tip.offsetWidth - 18 : x + 18;
      tip.style.left = `${Math.max(0, Math.min(room, beside))}px`;
      tip.style.top = `${Math.max(0, y - tip.offsetHeight / 2)}px`;
    },
    hide: () => (tip.hidden = true),
    speak: () => (voice.textContent = words),
  };
}

/* Confirmation threshold */
function drawHold() {
  const box = $("hold-chart");
  const lines = data.largeLines.filter(inScope);
  const limit = state.threshold * 1000;
  const held = lines.filter((line) => line.gross >= limit);
  const heldReversed = held.filter((line) => line.reversed);
  const reversed = add(data.monthly.filter(inScope), "reversedGross");

  show("threshold-value", limit, pounds(limit));
  show("held", held.length, whole.format(held.length));
  show("held-reversed", heldReversed.length, whole.format(heldReversed.length));
  show("held-reversed-share", add(heldReversed, "gross"), share(add(heldReversed, "gross"), reversed, 1));
  $("threshold").setAttribute("aria-valuetext", pounds(limit));

  const largest = [...held].sort((a, b) => b.gross - a.gross).slice(0, 10);
  const outcome = (line) => (line.reversed ? `Yes, after ${line.minutes === 1 ? "1 minute" : `${whole.format(line.minutes)} minutes`}` : "No");
  fill("hold-table", ["Date", "Product", "Order line", "Reversed within 24 hours"], largest.map((line) => [
    dayName(line.day), data.products[line.product], pounds(line.gross), outcome(line),
  ]), [1]);
  $("hold-more").textContent = held.length > 10 ? `The ten largest of ${whole.format(held.length)} lines.` : "";

  if (!lines.length) {
    box.replaceChildren(h("p", { class: "empty" }, "No order line of £500 or more in this selection."));
    return;
  }
  const width = box.clientWidth;
  const [left, right, top, bottom, height] = [62, 10, 12, 30, 340];
  const start = Date.parse(data.months[state.from].key + "-01");
  const [year, month] = data.months[state.to].key.split("-").map(Number);
  const end = Date.UTC(year, month, 1);
  const scale = [Math.log10(450), Math.log10(200000)];
  const x = (day) => left + ((Date.parse(day) - start) / (end - start)) * (width - left - right);
  const y = (amount) => top + ((scale[1] - Math.log10(amount / 1000)) / (scale[1] - scale[0])) * (height - top - bottom);
  const picture = s("svg", { height, "aria-hidden": "true" });
  for (const mark of [500, 1000, 5000, 10000, 50000, 100000]) {
    picture.append(
      s("line", { class: "grid", x1: left, x2: width, y1: y(mark * 1000), y2: y(mark * 1000) }),
      s("text", { x: left - 8, y: y(mark * 1000) + 4, "text-anchor": "end" }, `£${whole.format(mark)}`),
    );
  }
  for (const [mark, name] of monthTicks(width - left)) {
    const at = x(data.months[mark].key + "-01");
    picture.append(s("text", { x: at, y: height - 6, "text-anchor": at > width - 50 ? "end" : "start" }, name));
  }
  const dots = (rows, r) => rows.map((line) => `M${(x(line.day) - r).toFixed(1)},${y(line.gross).toFixed(1)}a${r},${r} 0 1,0 ${2 * r},0a${r},${r} 0 1,0 ${-2 * r},0`).join("");
  const plain = lines.filter((line) => !line.reversed);
  const near = s("circle", { class: "p-near", r: 8, visibility: "hidden" });
  picture.append(
    s("path", { class: "p-under", d: dots(plain.filter((line) => line.gross < limit), 2.5) }),
    s("path", { class: "p-plain", d: dots(plain.filter((line) => line.gross >= limit), 3.5) }),
    ...lines.filter((line) => line.reversed).map((line) => s("circle", { class: "p-corrected", cx: x(line.day), cy: y(line.gross), r: 5.5 })),
    s("line", { class: "limit", x1: left, x2: width, y1: y(limit), y2: y(limit) }),
    s("text", { class: "value halo", x: left + 6, y: y(limit) - 7 }, `Confirm from ${pounds(limit)}`),
    near,
  );
  const tip = tooltip(box, picture);
  picture.onpointermove = (event) => {
    const frame = picture.getBoundingClientRect();
    const [px, py] = [event.clientX - frame.left, event.clientY - frame.top];
    let best = null;
    let distance = 24 ** 2;
    for (const line of lines) {
      const away = (x(line.day) - px) ** 2 + (y(line.gross) - py) ** 2;
      if (away < distance) [best, distance] = [line, away];
    }
    near.setAttribute("visibility", best ? "visible" : "hidden");
    if (!best) return tip.hide();
    near.setAttribute("cx", x(best.day));
    near.setAttribute("cy", y(best.gross));
    tip.show(data.products[best.product], [["Order line", pounds(best.gross)], ["Date", dayName(best.day)], ["Reversed within 24 hours", outcome(best)]], x(best.day), y(best.gross));
  };
  picture.onpointerleave = () => {
    near.setAttribute("visibility", "hidden");
    tip.hide();
  };
}

/* Tables */
function fill(id, head, rows, textColumns = []) {
  const kind = (i) => (i === 0 || textColumns.includes(i) ? { class: "text" } : {});
  $(id).replaceChildren(
    h("thead", {}, h("tr", {}, ...head.map((name, i) => h("th", { scope: "col", ...kind(i) }, name)))),
    h("tbody", {}, ...rows.map((row) => h("tr", {}, ...row.map((cell, i) => h(i ? "td" : "th", i ? kind(i) : { scope: "row", ...kind(i) }, cell))))),
  );
}

function drawTiming() {
  const rows = data.timing.filter(inScope);
  const groups = data.timingLabels.map((label, bucket) => {
    const own = rows.filter((row) => row.bucket === bucket);
    return { label, credit: add(own, "credit"), lines: add(own, "lines"), corrected: bucket < 3 };
  });
  const total = add(groups, "credit");
  const longest = Math.max(...groups.map((group) => group.credit), 1);
  $("timing-table").replaceChildren(
    h("thead", {}, h("tr", {}, h("th", { scope: "col", class: "text" }, "Credit follows the sale"), h("td", { class: "bar" }),
      h("th", { scope: "col" }, "Amount"), h("th", { scope: "col", class: "wide" }, "Credit lines"), h("th", { scope: "col" }, "Share"))),
    h("tbody", {}, ...groups.map((group) => {
      const bar = h("span", group.corrected ? { class: "corrected" } : {});
      bar.style.width = `${(100 * group.credit) / longest}%`;
      return h("tr", {}, h("th", { scope: "row", class: "text" }, group.label, group.corrected ? h("small", {}, "Invoice correction") : null),
        h("td", { class: "bar", "aria-hidden": "true" }, group.credit ? bar : ""), h("td", {}, pounds(group.credit)),
        h("td", { class: "wide" }, whole.format(group.lines)), h("td", {}, share(group.credit, total, 1)));
    })),
    h("tfoot", {}, h("tr", {}, h("th", { scope: "row", class: "text" }, "All credits"), h("td", { class: "bar" }), h("td", {}, pounds(total)),
      h("td", { class: "wide" }, whole.format(add(groups, "lines"))), h("td", {}, share(total, total, 1)))),
  );
  $("timing-table").dataset.total = total;
}

const STYLE_COLUMNS = [
  ["name", "Style", "text"],
  ["gross", "Gross product sales", "wide"],
  ["credit", "Cancelled or returned", ""],
  ["rate", "Share of gross", ""],
  ["perHundred", "Credit lines per 100 sale lines", "wide"],
];

function drawStyles() {
  const rows = data.styleMonthly.filter(inScope);
  const styles = data.styles.map((style) => {
    const own = rows.filter((row) => row.style === style.code);
    const { gross, credit } = totals(own);
    const sales = add(own, "saleLines") - (state.apart ? add(own, "correctedSaleLines") : 0);
    const credits = add(own, "creditLines") - (state.apart ? add(own, "correctedCreditLines") : 0);
    return { ...style, gross, credit, rate: gross ? credit / gross : -1, perHundred: sales ? (100 * credits) / sales : -1 };
  });
  const order = state.down ? -1 : 1;
  styles.sort((a, b) => order * (state.sort === "name" ? a.name.localeCompare(b.name) : a[state.sort] - b[state.sort]) || a.code.localeCompare(b.code));
  const all = totals(data.monthly.filter(inScope));
  const listed = { gross: add(styles, "gross"), credit: add(styles, "credit") };
  const line = (tag, name, note, { gross, credit, perHundred }) =>
    h("tr", {}, h("th", { scope: "row", class: "text" }, name, note ? h("small", {}, note) : null), h("td", { class: "wide" }, pounds(gross)),
      h("td", {}, pounds(credit)), h("td", {}, share(credit, gross, 1)), h("td", { class: "wide" }, perHundred >= 0 ? perHundred.toFixed(1) : tag));

  $("styles-table").replaceChildren(
    h("thead", {}, h("tr", {}, ...STYLE_COLUMNS.map(([key, name, style]) => {
      const button = h("button", { type: "button", "data-sort": key }, name);
      return h("th", { scope: "col", class: style, ...(state.sort === key ? { "aria-sort": state.down ? "descending" : "ascending" } : {}) }, button);
    }))),
    h("tbody", {}, ...styles.slice(0, state.allStyles ? undefined : FEW_STYLES).map((style) =>
      line("–", style.name, style.pattern === "Persistent" ? "Persistent" : `Late burst, last sold ${dayName(style.lastSale)}`, style))),
    h("tfoot", {},
      line("", `The ${styles.length} listed styles`, "", listed),
      line("", "All other styles", "", { gross: all.gross - listed.gross, credit: all.credit - listed.credit }),
      line("", "All product sales", "", all)),
  );
  $("styles-table").dataset.listed = listed.credit;
  $("more-styles").hidden = styles.length <= FEW_STYLES;
  $("more-styles").textContent = state.allStyles ? `Show the first ${FEW_STYLES}` : `Show all ${styles.length} styles`;
  $("more-styles").setAttribute("aria-expanded", state.allStyles);
}

/* Controls */
function draw() {
  drawFigures();
  drawMonths();
  drawHold();
  drawTiming();
  drawStyles();
}

function readFilters(changed) {
  state.from = Number($("from").value);
  state.to = Number($("to").value);
  if (state.from > state.to) {
    if (changed === $("to")) $("from").value = state.from = state.to;
    else $("to").value = state.to = state.from;
  }
  state.market = Number($("market").value);
  state.apart = document.querySelector("[name=corrections]:checked").value === "apart";
  draw();
}

for (const [id, chosen] of [["from", 0], ["to", LAST]]) {
  $(id).append(...data.months.map((month, i) => h("option", { value: i, ...(i === chosen ? { selected: "" } : {}) }, month.label)));
}
$("market").append(h("option", { value: -1, selected: "" }, "All markets"), ...data.markets.map((name, i) => h("option", { value: i }, name)));
$("threshold").max = STEPS.length - 1;
$("threshold").value = STEPS.indexOf(state.threshold);

$("filters").addEventListener("change", (event) => readFilters(event.target));
$("filters").addEventListener("reset", () => setTimeout(readFilters));
$("filters").addEventListener("submit", (event) => event.preventDefault());
$("threshold").addEventListener("input", (event) => {
  state.threshold = STEPS[event.target.value];
  drawHold();
});
$("more-styles").addEventListener("click", () => {
  state.allStyles = !state.allStyles;
  drawStyles();
});
$("styles-table").addEventListener("click", (event) => {
  const key = event.target.dataset?.sort;
  if (!key) return;
  state.down = key === state.sort ? !state.down : key !== "name";
  state.sort = key;
  drawStyles();
  $("styles-table").querySelector(`[data-sort="${key}"]`).focus();
});

let drawnAt = 0;
new ResizeObserver(() => {
  const width = $("months-chart").clientWidth;
  if (width === drawnAt) return;
  drawnAt = width;
  draw();
}).observe($("months-chart"));
readFilters();
