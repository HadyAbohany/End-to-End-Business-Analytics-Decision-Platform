const freightAnalytics = (() => {
  const el = id => document.getElementById("freight-" + id);
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const groups = ["Same-state", "Interstate"];
  const colors = ["#80cabb", "#bcf36a"];
  const currency = new Intl.NumberFormat("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const money = reais => "R$ " + currency.format(reais);
  const percent = amount => amount.toFixed(1) + "%";
  const metrics = {
    average: {label: "Average freight per order", read: row => row.orders ? row.freight_cents / 100 / row.orders : null, format: money},
    share: {label: "Freight as a share of product value", read: row => row.product_cents ? 100 * row.freight_cents / row.product_cents : null, format: percent},
  };
  const formatted = (value, metric) => value === null ? "—" : metric.format(value);
  const empty = () => ({orders: 0, freight_cents: 0, product_cents: 0});
  const blankYear = () => months.map(() => [empty(), empty()]);
  let report, loading = false, series, mode = "average";

  function sum(rows) {
    const total = empty();
    for (const row of rows) {
      total.orders += row.orders;
      total.freight_cents += row.freight_cents;
      total.product_cents += row.product_cents;
    }
    return total;
  }

  function drawTrend() {
    const chart = el("chart");
    if (!series || !chart.clientWidth) return;
    const metric = metrics[mode];
    const values = series.map(pair => pair.map(metric.read));
    const peak = Math.max(1, ...values.flat().filter(value => value !== null));
    const power = 10 ** Math.floor(Math.log10(peak / 4));
    const unit = power * [1, 2, 2.5, 5, 10].find(step => step * power >= peak / 4);
    const width = Math.max(280, chart.clientWidth), left = 47, right = width - 20;
    const x = index => left + (right - left) * index / 11;
    const y = value => 151 - 133 * value / (4 * unit);
    chart.setAttribute("viewBox", `0 0 ${width} 185`);
    const shapes = [];
    for (let index = 0; index <= 4; index++) {
      const tick = index * unit;
      const label = mode === "share" ? tick + "%" : "R$ " + tick;
      shapes.push(`<path stroke="#29413b" stroke-dasharray="3 4" d="M${left} ${y(tick)}H${right}"/>
        <text x="${left - 6}" y="${y(tick) + 4}" text-anchor="end">${label}</text>`);
    }
    for (let g = 0; g < groups.length; g++) {
      const path = [], dots = [];
      values.forEach((pair, month) => {
        if (pair[g] === null) return;
        const command = month && values[month - 1][g] !== null ? "L" : "M";
        path.push(`${command}${x(month)} ${y(pair[g])}`);
        dots.push(`<circle cx="${x(month)}" cy="${y(pair[g])}" r="3" fill="${colors[g]}"/>`);
      });
      shapes.push(`<path fill="none" stroke="${colors[g]}" stroke-width="2.5"
        stroke-dasharray="${g === 0 ? '6 4' : 'none'}" d="${path.join(" ")}"/>`, ...dots);
    }
    const step = (right - left) / 11;
    values.forEach((pair, month) => {
      if (width > 400 || month % 2 === 0 || month === 11) {
        shapes.push(`<text x="${x(month)}" y="174" text-anchor="middle">${months[month]}</text>`);
      }
      const labels = groups.map((group, i) => group + " · " + formatted(pair[i], metric));
      shapes.push(`<rect x="${x(month) - step / 2}" y="3" width="${step}" height="158" data-month="${month}"
        fill="transparent" tabindex="0" aria-label="${months[month]} 2017, ${labels.join(", ")}"/>`);
    });
    chart.innerHTML = shapes.join("");
    const tip = el("tip");
    tip.hidden = true;
    for (const area of chart.querySelectorAll("[data-month]")) {
      const month = Number(area.dataset.month);
      const showTip = () => {
        tip.innerHTML = `<b>${months[month]} 2017</b>` + groups.map((g, i) =>
          g + " · " + formatted(values[month][i], metric)).join("<br>");
        tip.hidden = false;
        tip.style.left = Math.max(0, Math.min(x(month) - 35, chart.clientWidth - tip.offsetWidth)) + "px";
      };
      area.onfocus = area.onpointerenter = showTip;
      area.onblur = area.onpointerleave = () => { tip.hidden = true; };
    }
  }

  function draw(rows) {
    series = blankYear();
    for (const row of rows) series[row.month - 1][Number(row.interstate)] = row;
    const totals = groups.map((_, index) => sum(series.map(pair => pair[index])));
    const all = sum(totals);
    const kpis = [
      ["Average freight / order", formatted(metrics.average.read(all), metrics.average), "Shipping charges per delivered order"],
      ["Freight / product value", formatted(metrics.share.read(all), metrics.share), "Share of merchandise value"],
      ["Total freight", money(all.freight_cents / 100), "Recorded on selected items"],
      ["Delivered orders", all.orders.toLocaleString("en-US"), "Distinct orders in selection"],
    ];
    el("kpis").innerHTML = kpis.map(([label, value, note]) => `<div class="kpi"><span>${label}</span>
      <strong>${value}</strong><small>${note}</small></div>`).join("");
    el("bars").innerHTML = Object.values(metrics).map(metric => {
      const values = totals.map(metric.read);
      const max = Math.max(0, ...values);
      return `<div class="freight-pair"><h3>${metric.label}</h3>` + groups.map((group, i) =>
        `<div class="freight-bar"><span>${group}</span><i style="--color:${colors[i]};--width:${max ? 100 * values[i] / max : 0}%"></i>
        <b>${formatted(values[i], metric)}</b></div>`).join("") + "</div>";
    }).join("");
    const [same, interstate] = totals.map(metrics.average.read);
    let insight = "A comparison requires orders in both groups.";
    if (same !== null && interstate !== null) {
      const diff = interstate - same;
      insight = Math.abs(diff) < 0.005 ? "Average freight is equal in both groups."
        : `Interstate freight averages ${money(Math.abs(diff))} ${diff > 0 ? "more" : "less"} per order.`;
    }
    el("insight").textContent = insight;
    el("rows").innerHTML = [...totals, all].map((row, i) => {
      const label = i < 2 ? `<i class="freight-dot" style="background:${colors[i]}"></i>${groups[i]}` : "All orders";
      return `<tr><td>${label}</td><td>${row.orders.toLocaleString("en-US")}</td><td>${money(row.product_cents / 100)}</td>
        <td>${money(row.freight_cents / 100)}</td><td>${formatted(metrics.average.read(row), metrics.average)}</td>
        <td>${formatted(metrics.share.read(row), metrics.share)}</td></tr>`;
    }).join("");
    drawTrend();
  }

  async function show() {
    if (loading) return;
    if (!report) {
      loading = true;
      el("status").textContent = "Loading freight data…";
      el("retry").hidden = true;
      try {
        report = await companyRun.api("/analytics/market-explorer?view=freight");
      } catch (error) {
        el("status").textContent = "Could not load freight data. " + error.message;
        el("retry").hidden = false;
        return;
      } finally {
        loading = false;
      }
    }
    if (el("panel").hidden) return;
    const rows = report[document.getElementById("category").value];
    el("content").hidden = !rows?.length;
    el("status").textContent = rows?.length ? "" : "No freight data for this category.";
    if (rows?.length) draw(rows);
  }

  el("retry").addEventListener("click", show);
  const buttons = el("panel").querySelectorAll("[data-metric]");
  for (const button of buttons) button.onclick = () => {
    mode = button.dataset.metric;
    for (const option of buttons) option.setAttribute("aria-pressed", String(option === button));
    drawTrend();
  };
  let lastWidth;
  new ResizeObserver(([entry]) => {
    const width = Math.round(entry.contentRect.width);
    if (width !== lastWidth) { lastWidth = width; drawTrend(); }
  }).observe(el("chart").parentElement);
  return {show};
})();
