(() => {
  const el = id => document.getElementById(id);
  const number = new Intl.NumberFormat("en-US");
  const amount = new Intl.NumberFormat("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const money = cents => "R$" + amount.format(cents / 100);
  const months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  const names = {
    bed_bath_table: "Bed, Bath & Table", health_beauty: "Health & Beauty",
    watches_gifts: "Watches & Gifts", sports_leisure: "Sports & Leisure",
    computers_accessories: "Computer Accessories", furniture_decor: "Furniture & Décor",
    auto: "Automotive", perfumery: "Perfumery",
  };
  const icons = [
    "M3 19V7m0 12h18M7 15l4-5 3 2 6-8",
    "M2 6h12v11H2z M14 10h4l3 4v3h-7 M7 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M20 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
    "M12 3l2.7 5.5 6 .9-4.4 4.2 1.1 6-5.4-2.8-5.4 2.8 1.1-6-4.4-4.2 6-.9z",
  ];
  const picker = el("picker");
  const toggle = picker.querySelector("summary");
  let sellers = [];

  function mean(values) {
    const known = values.filter(value => value != null);
    return known.length ? known.reduce((sum, value) => sum + value, 0) / known.length : null;
  }

  function metricCard(title, icon, value, baseline, orders, peerOrders, format, difference) {
    let delta = "Comparison unavailable";
    if (value != null && baseline != null) {
      const gap = value - baseline;
      delta = Math.abs(gap) < 1e-10 ? "At the category average"
        : difference(Math.abs(gap)) + (gap > 0 ? " above" : " below") + " average";
    }
    return `<article class="report-panel score-metric"><div class="metrichead"><h3>${title}</h3>
      <span class="mark"><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="${icon}"/></svg></span></div>
      <div class="values"><div><small>Selected seller</small><b>${value == null ? "—" : format(value)}</b><span class="count">${number.format(orders)} orders</span></div>
      <div><small>Category average</small><b>${baseline == null ? "—" : format(baseline)}</b><span class="count">${number.format(peerOrders)} peer orders</span></div></div>
      <div class="diff">${delta}</div></article>`;
  }

  function drawMetrics(seller, peers) {
    const sales = mean(peers.map(p => p.sales));
    const delivery = mean(peers.map(p => p.deliveryRate));
    const rating = mean(peers.map(p => p.rating));
    el("metrics").innerHTML = [
      metricCard("Item sales", icons[0], seller.sales, sales, seller.orders, seller.peer_orders, money, money),
      metricCard("On-time delivery", icons[1], seller.deliveryRate, delivery, seller.dated, seller.peer_dated,
        value => (100 * value).toFixed(1) + "%", value => (100 * value).toFixed(1) + " percentage points"),
      metricCard("Average rating", icons[2], seller.rating, rating, seller.rated, seller.peer_rated,
        value => value.toFixed(2) + " / 5", value => value.toFixed(2) + " points"),
    ].join("");
  }

  function drawTrend(seller, peers) {
    const values = seller.monthly.map(cents => cents / 100);
    const baseline = months.map((_, i) => mean(peers.map(peer => peer.monthly[i] / 100)) ?? 0);
    const peak = Math.max(...values, ...baseline, 1);
    const unit = 10 ** Math.floor(Math.log10(peak / 3));
    const step = Math.ceil(peak / (3 * unit)) * unit;
    const x = i => 57 + i * 61.9;
    const y = value => 166 - value / (3 * step) * 135;
    const line = series => series.map((v, i) => (i ? "L" : "M") + x(i) + " " + y(v)).join(" ");
    const label = (px, py, text, anchor = "middle") =>
      `<text x="${px}" y="${py}" text-anchor="${anchor}" fill="#abc0b7" font-size="12">${text}</text>`;
    const chart = [`<defs><linearGradient id="fill" x2="0" y2="1"><stop stop-color="#a1d05c" stop-opacity=".24"/>
      <stop offset="1" stop-color="#a1d05c" stop-opacity=".01"/></linearGradient></defs>`, label(6, 15, "BRL", "start")];
    for (let i = 0; i < 4; i++) {
      const tick = i * step, py = y(tick);
      chart.push(`<path d="M56 ${py}H739" stroke="#2b433c" stroke-dasharray="2 4"/>`,
        label(48, py + 4, number.format(tick), "end"));
    }
    const path = line(values);
    chart.push(`<path d="${path}V166H57Z" fill="url(#fill)"/>`);
    if (peers.length) chart.push(`<path d="${line(baseline)}" fill="none" stroke="#afa2cc" stroke-width="2" stroke-dasharray="5 4"/>`);
    chart.push(`<path d="${path}" fill="none" stroke="#bcf36a" stroke-width="2.6" stroke-linejoin="round"/>`);
    months.forEach((month, i) => chart.push(label(x(i), 190, month),
      `<circle cx="${x(i)}" cy="${y(values[i])}" r="3" fill="#bcf36a"><title>${month} · ${money(seller.monthly[i])}</title></circle>`));
    el("trend").innerHTML = chart.join("");
  }

  function show(seller) {
    const peers = sellers.filter(p => p.category === seller.category && p.id !== seller.id);
    el("seller").textContent = seller.id.slice(0, 8).toUpperCase();
    el("seller").title = seller.id;
    el("location").textContent = seller.cityLabel + " · " + seller.state;
    el("category").textContent = seller.categoryLabel;
    el("peers").textContent = number.format(peers.length) + " peer sellers";
    drawMetrics(seller, peers);
    drawTrend(seller, peers);
    el("reviewNote").textContent = "First review scores across " + number.format(seller.rated) + " rated orders.";
    el("reviews").innerHTML = [5, 4, 3, 2, 1].map(star => {
      const count = seller.stars[star - 1];
      const share = seller.rated ? count * 100 / seller.rated : 0;
      return `<div class="ratingrow"><span>${star} ${star === 1 ? "star" : "stars"}</span>
        <div class="track"><i style="width:${share}%"></i></div><b>${number.format(count)}</b></div>`;
    }).join("");
    el("outcomes").textContent = number.format(seller.on_time) + " on time · " + number.format(seller.dated - seller.on_time) + " late";
  }

  function options() {
    const query = el("query").value.trim().toLowerCase();
    const results = document.createDocumentFragment();
    for (const seller of sellers) {
      if (!seller.search.includes(query)) continue;
      const button = document.createElement("button");
      button.type = "button";
      button.title = seller.id;
      button.textContent = seller.id.slice(0, 8).toUpperCase() + " · " + seller.cityLabel + " · " + seller.categoryLabel;
      button.onclick = () => {
        show(seller);
        picker.open = false;
        toggle.focus();
      };
      results.append(button);
    }
    if (!results.childElementCount) results.append("No matching sellers.");
    el("results").replaceChildren(results);
  }
  toggle.onclick = () => {
    if (!picker.open) {
      el("query").value = "";
      options();
    }
  };
  picker.ontoggle = () => { if (picker.open) el("query").focus(); };
  el("query").oninput = options;
  document.addEventListener("click", event => { if (!picker.contains(event.target)) picker.open = false; });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && picker.open) {
      picker.open = false;
      toggle.focus();
    }
  });

  async function load() {
    el("retry").hidden = true;
    el("message").textContent = "Loading seller scorecards…";
    try {
      const report = await companyRun.api("/analytics/seller-scorecards");
      sellers = report.sellers;
      if (!sellers.length) {
        el("message").textContent = "No delivered seller orders in this period.";
        return;
      }
      const title = value => value.toLowerCase().replace(/\b\p{L}/gu, c => c.toUpperCase());
      for (const seller of sellers) {
        seller.cityLabel = title(seller.city || "Unknown");
        seller.categoryLabel = names[seller.category] || title(seller.category.replaceAll("_", " "));
        seller.search = [seller.id, seller.cityLabel, seller.state, seller.categoryLabel].join(" ").toLowerCase();
        seller.deliveryRate = seller.dated ? seller.on_time / seller.dated : null;
        seller.rating = seller.rated ? seller.stars.reduce((sum, n, i) => sum + n * (i + 1), 0) / seller.rated : null;
      }
      show(sellers.find(s => s.id === "218d46b86c1881d022bce9c68a7d4b15") || sellers[0]);
      el("message").textContent = "";
      el("report").hidden = false;
    } catch (error) {
      el("message").textContent = error.message;
      el("retry").hidden = false;
    }
  }
  el("retry").onclick = load;
  load();
})();
