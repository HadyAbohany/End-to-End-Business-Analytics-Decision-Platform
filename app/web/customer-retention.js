(() => {
  const el = id => document.getElementById(id);
  const number = new Intl.NumberFormat("en-US");
  const monthName = month => new Date(2017, month - 1, 1).toLocaleString("en-US", {month: "short"});
  const percent = (count, base) => base ? count * 100 / base : 0;
  const rate = (count, base) => percent(count, base).toFixed(2) + "%";
  const days = value => value == null ? "—" : value.toFixed(1);
  const checkpoints = [30, 90, 180];
  let report;

  function drawMetrics(cohort) {
    const repeat = cohort.curve[180];
    const metrics = [
      ["Repeat purchase rate", rate(repeat, cohort.n), "Second order within 180 days"],
      ["First-time customers", number.format(cohort.n), "First observed delivered purchase"],
      ["Repeat buyers", number.format(repeat), "Distinct returning customers"],
      ["Median time to return", days(cohort.median) + " days", "Among buyers who returned within 180 days"],
    ];
    el("metrics").innerHTML = metrics.map(([label, value, note]) =>
      `<div class="stat"><span>${label}</span><b>${value}</b><small>${note}</small></div>`).join("");
  }

  function drawCurve(cohort) {
    const {curve, n} = cohort;
    const left = 43, right = 689, top = 23, bottom = 173;
    const max = Math.max(1, Math.ceil(percent(curve[180], n)));
    const x = day => left + day * (right - left) / 180;
    const y = count => bottom - (bottom - top) * percent(count, n) / max;
    const line = curve.map((count, day) => day === 0
      ? `M${left},${y(count)}` : `H${x(day)}V${y(count)}`).join(" ");
    const label = (px, py, value, anchor = "middle", color = "#adc4b8", size = 12) =>
      `<text x="${px}" y="${py}" text-anchor="${anchor}" fill="${color}" font-size="${size}">${value}</text>`;
    const chart = [`<defs><linearGradient id="wash" x1="0" y1="0" x2="0" y2="1">
      <stop stop-color="#a7dc58" stop-opacity=".24"/><stop offset="1" stop-color="#a7dc58" stop-opacity=".015"/>
      </linearGradient></defs>`];
    for (let tick = 0; tick <= max; tick++) {
      const yy = bottom - tick * (bottom - top) / max;
      chart.push(`<path d="M${left} ${yy}H${right}" stroke="#2a433b" stroke-dasharray="2 5"/>`,
        label(left - 10, yy + 4, tick + "%", "end"));
    }
    chart.push(`<path d="${line}V${bottom}H${left}Z" fill="url(#wash)"/>
      <path d="${line}" fill="none" stroke="#bcf36a" stroke-width="2.6" stroke-linejoin="round"/>`);
    for (let day = 0; day <= 180; day += 30) chart.push(label(x(day), 193, day));
    for (const day of checkpoints) {
      chart.push(`<circle cx="${x(day)}" cy="${y(curve[day])}" r="4" fill="#bcf36a" stroke="#14251a" stroke-width="1.5">
        <title>Day ${day} · ${rate(curve[day], n)}</title></circle>`);
    }
    chart.push(label(right + 12, y(curve[180]) + 4, rate(curve[180], n), "start", "#bcf36a", 14),
      label((left + right) / 2, 213, "Days since first purchase"));
    el("curve").innerHTML = chart.join("");
  }

  function drawDistribution(cohort) {
    const repeat = cohort.curve[180];
    const labels = ["0–7 days", ">7–30 days", ">30–60 days", ">60–90 days", ">90–180 days"];
    el("distnote").textContent = `Distribution of the ${number.format(repeat)} buyers who returned within 180 days.`;
    el("bins").innerHTML = cohort.bins.map((count, i) => {
      const share = percent(count, repeat);
      return `<div class="bin"><span>${labels[i]}</span><div class="track"><i style="width:${share}%"></i></div>
        <strong title="${number.format(count)} buyers">${share.toFixed(1)}%</strong></div>`;
    }).join("");
    el("median").textContent = days(cohort.median) + " days";
  }

  function selectCohort(value) {
    const cohort = value === "all" ? report.all : report.months.find(group => group.month === Number(value));
    el("cohort").value = value;
    drawMetrics(cohort);
    drawCurve(cohort);
    drawDistribution(cohort);
    for (const row of el("rows").rows) {
      const selected = row.dataset.month === value;
      row.classList.toggle("sel", selected);
      row.querySelector("button").setAttribute("aria-pressed", String(selected));
    }
  }

  function drawTable() {
    const select = el("cohort");
    select.replaceChildren(new Option("All 2017 cohorts", "all"));
    el("rows").replaceChildren();
    for (const cohort of report.months) {
      const name = monthName(cohort.month);
      select.add(new Option(name + " 2017", String(cohort.month)));
      const row = el("rows").insertRow();
      row.dataset.month = String(cohort.month);
      row.insertCell().innerHTML = `<button type="button">${name}<span class="yr">2017</span></button>`;
      row.insertCell().textContent = number.format(cohort.n);
      row.insertCell().textContent = number.format(cohort.curve[180]);
      for (const day of checkpoints) {
        const share = percent(cohort.curve[day], cohort.n);
        const opacity = 0.035 + 0.28 * Math.min(1, share / 5);
        row.insertCell().innerHTML = `<span class="heat" style="background:rgba(154,209,103,${opacity})">${share.toFixed(2)}%</span>`;
      }
      row.insertCell().textContent = days(cohort.median);
    }
  }

  el("rows").addEventListener("click", event => {
    const row = event.target.closest("tr[data-month]");
    if (row) selectCohort(row.dataset.month);
  });
  el("cohort").addEventListener("change", event => selectCohort(event.target.value));

  async function load() {
    el("retry").hidden = true;
    el("message").textContent = "Loading first-purchase cohorts…";
    try {
      report = await companyRun.api("/analytics/customer-retention");
      if (!report.all.n) {
        el("message").textContent = "No delivered first purchases during this period.";
        return;
      }
      drawTable();
      selectCohort("all");
      el("message").textContent = "";
      el("report").hidden = false;
    } catch (error) {
      el("message").textContent = error.message;
      el("retry").hidden = false;
    }
  }
  el("retry").addEventListener("click", load);
  load();
})();
