(() => {
  const el = id => document.getElementById(id);
  const number = new Intl.NumberFormat("en-US");
  const decimals = new Intl.NumberFormat("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const money = cents => "R$" + decimals.format(cents / 100);
  const percent = (amount, total) => (100 * amount / total).toFixed(2) + "%";
  const names = {credit_card: "Credit card", boleto: "Boleto", voucher: "Voucher", debit_card: "Debit card"};
  const colors = ["#bcf36a", "#76c2aa", "#afa1cf", "#dbac78"];
  const methodName = key => names[key] || key.replaceAll("_", " ");
  let report;

  function drawSummary() {
    const {paid, orders, mixed, combos} = report;
    const metrics = [
      ["Total paid", "R$" + (paid / 1e8).toFixed(2) + "M", "Across all payment methods"],
      ["Paid orders", number.format(orders), "Delivered purchases"],
      ["Average order value", money(paid / orders), "Total paid per order"],
      ["Multi-method orders", percent(mixed, orders), number.format(mixed) + " orders using two or more methods"],
    ];
    el("kpis").innerHTML = metrics.map(([name, value, description]) =>
      `<div class="kpi"><span>${name}</span><strong>${value}</strong><small>${description}</small></div>`).join("");
    const mixedShare = percent(mixed, orders);
    el("mixbar").style.width = mixedShare;
    el("labels").innerHTML = `<span><i class="dot" style="background:var(--accent)"></i>Multiple methods <b>${mixedShare}</b></span>
      <span><i class="dot" style="background:#578973"></i>Single method <b>${percent(orders - mixed, orders)}</b></span>`;
    const combo = combos[0];
    el("combo").textContent = combo ? combo.types.map(methodName).join(" + ") : "None";
    el("comboStats").textContent = combo
      ? `${number.format(combo.orders)} orders · ${percent(combo.orders, mixed)} of multi-method orders.`
      : "All orders used one payment method.";
  }

  function selectMethod(index) {
    const method = report.methods[index];
    el("methodName").textContent = methodName(method.key);
    el("ringValue").textContent = percent(method.cents, report.paid);
    el("ringValue").style.color = colors[index % colors.length];
    el("methodDetail").innerHTML = `<div><small>Amount paid</small><b>${money(method.cents)}</b></div>
      <div><small>Orders using method</small><b>${number.format(method.orders)}</b></div>`;
    for (const button of el("legend").children) {
      const active = Number(button.dataset.method) === index;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    }
  }

  function drawMethods() {
    let position = 0;
    const stops = [];
    el("legend").replaceChildren();
    report.methods.forEach((method, index) => {
      const start = position;
      position += 100 * method.cents / report.paid;
      const color = colors[index % colors.length];
      stops.push(`${color} ${start}% ${position}%`);
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.method = index;
      const dot = document.createElement("i"), share = document.createElement("b");
      dot.className = "dot";
      dot.style.background = color;
      share.textContent = percent(method.cents, report.paid);
      button.append(dot, methodName(method.key), share);
      button.onclick = () => selectMethod(index);
      el("legend").append(button);
    });
    el("ring").style.setProperty("--ring", "conic-gradient(" + stops.join(",") + ")");
    selectMethod(0);
  }

  function selectPlan(tier) {
    for (const bar of el("bars").querySelectorAll("[data-plan]")) {
      const active = Number(bar.dataset.plan) === tier.plan;
      bar.setAttribute("aria-pressed", String(active));
      bar.querySelector("rect").setAttribute("fill", active ? "#bcf36a" : "#669d83");
    }
    const label = tier.plan === 1 ? "installment" : "installments";
    el("plan").innerHTML = `<h3>${tier.plan} ${label}</h3><span>Avg. order <b>${money(tier.cents / tier.orders)}</b></span>
      <span>Orders <b>${number.format(tier.orders)}</b></span>`;
  }

  function drawBars() {
    const first = Number(el("range").value);
    const last = first === 1 ? 10 : 24;
    const visible = report.tiers.filter(t => t.plan >= first && t.plan <= last);
    const bottom = 155, height = 133, column = 610 / (last - first + 1);
    const max = Math.max(1, ...visible.map(t => t.cents / (100 * t.orders)));
    const step = max > 400 ? 200 : 100;
    const ceiling = Math.ceil(max / step) * step;
    const label = (x, y, text, anchor = "middle") =>
      `<text x="${x}" y="${y}" text-anchor="${anchor}" fill="#abc0b7" font-size="12">${text}</text>`;
    const chart = [label(3, 12, "Avg. order (BRL)", "start")];
    for (let tick = 0; tick <= ceiling; tick += step) {
      const y = bottom - height * tick / ceiling;
      chart.push(`<path d="M43 ${y}H680" stroke="#2a443a" stroke-dasharray="2 4"/>`, label(35, y + 4, tick, "end"));
    }
    for (let plan = first; plan <= last; plan++) {
      const tier = visible.find(t => t.plan === plan);
      const x = 50 + (plan - first + 0.5) * column;
      chart.push(label(x, 174, plan));
      if (!tier) {
        chart.push(label(x, bottom - 3, "–"));
        continue;
      }
      const avg = tier.cents / tier.orders;
      const barHeight = height * avg / (100 * ceiling);
      const detail = money(avg) + " · " + number.format(tier.orders) + " orders";
      chart.push(`<g role="button" tabindex="0" data-plan="${plan}" aria-label="${plan} installments, ${detail}">
        <title>${detail}</title><rect x="${x - column * 0.28}" y="${bottom - barHeight}" width="${column * 0.56}" height="${barHeight}" rx="3"/></g>`);
    }
    el("bars").innerHTML = chart.join("") + label(358, 195, "Number of installments");
    if (visible.length) selectPlan(visible.find(t => t.plan === (first === 1 ? 10 : 12)) || visible[0]);
    else el("plan").textContent = "No eligible orders in this range.";
  }

  function chooseBar(event) {
    const bar = event.target.closest("[data-plan]");
    if (bar) selectPlan(report.tiers.find(t => t.plan === Number(bar.dataset.plan)));
  }
  el("bars").addEventListener("click", chooseBar);
  el("bars").addEventListener("keydown", event => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      chooseBar(event);
    }
  });
  el("range").addEventListener("change", drawBars);

  async function load() {
    el("retry").hidden = true;
    el("message").textContent = "Loading payment methods and installments…";
    try {
      report = await companyRun.api("/analytics/payments-installments");
      if (!report.orders) {
        el("message").textContent = "No paid delivered orders in this period.";
        return;
      }
      drawSummary();
      drawMethods();
      drawBars();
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
