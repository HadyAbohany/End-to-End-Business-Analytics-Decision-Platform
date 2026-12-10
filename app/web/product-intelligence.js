(() => {
  const el = id => document.getElementById(id);
  const number = new Intl.NumberFormat("en-US");
  const currency = value => "R$" + number.format(Math.round(value));
  const percent = value => (100 * value).toFixed(1) + "%";
  const rating = value => value == null ? "—" : value.toFixed(2);
  const names = {
    health_beauty: "Health & Beauty", watches_gifts: "Watches & Gifts",
    bed_bath_table: "Bed, Bath & Table", sports_leisure: "Sports & Leisure",
    computers_accessories: "Computer Accessories", furniture_decor: "Furniture & Décor",
    housewares: "Housewares", cool_stuff: "Cool Stuff", auto: "Automotive", toys: "Toys",
  };
  const months = Array.from({length: 12}, (_, i) =>
    new Date(2017, i, 1).toLocaleString("en-US", {month: "short"}));
  let report;

  function svg(tag, attrs, content) {
    const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [name, value] of Object.entries(attrs)) element.setAttribute(name, value);
    if (content !== undefined) element.textContent = content;
    return element;
  }

  function drawMetrics() {
    const topShare = report.top.reduce((sum, category) => sum + category.sales, 0) / report.sales;
    const metrics = [
      ["Item sales", "R$" + (report.sales / 1e6).toFixed(2) + "M", "Merchandise value, all categories"],
      ["Delivered orders", number.format(report.orders), "Purchased during the year"],
      ["Average order rating", rating(report.rating) + " / 5", number.format(report.reviews) + " rated orders"],
      ["Top 8 sales share", percent(topShare), "Of total merchandise value"],
    ];
    el("metrics").innerHTML = metrics.map(([label, value, note]) =>
      `<div class="stat"><span>${label}</span><b>${value}</b><small>${note}</small></div>`).join("");
  }

  function drawPlot() {
    const plot = el("plot");
    const label = (x, y, value, anchor = "middle", fill = "#a9bfb4") =>
      svg("text", {x, y, "text-anchor": anchor, fill, "font-size": 12}, value);
    const guide = (x1, y1, x2, y2, stroke = "#2b443c", dash = "2 4") =>
      svg("line", {x1, y1, x2, y2, stroke, "stroke-dasharray": dash});
    const rated = report.top.filter(category => category.rating != null);
    const scores = rated.map(category => category.rating);
    if (report.rating != null) scores.push(report.rating);
    const lowerTick = Math.floor((Math.min(...scores, 4) - 0.05) * 20 + 1e-8);
    const upperTick = Math.ceil(Math.max(...scores, 4.3) * 20 - 1e-8);
    const x = value => 82 + (value - (lowerTick / 20 - 0.01)) * 695 / ((upperTick - lowerTick) / 20 + 0.02);
    const salesStep = 50000;
    const minSales = Math.floor(Math.min(...report.top.map(c => c.sales)) / salesStep + 0.5) * salesStep;
    const maxSales = Math.ceil(Math.max(...report.top.map(c => c.sales)) / salesStep) * salesStep;
    const y = value => 209 - (value - minSales + 40000) / (maxSales - minSales + 60000) * 175;
    plot.replaceChildren(label(8, 22, "Item sales (BRL)", "start"));
    for (let tick = minSales; tick <= maxSales; tick += salesStep) {
      plot.append(guide(71, y(tick), 785, y(tick)), label(62, y(tick) + 4, tick / 1000 + "k", "end"));
    }
    for (let tick = lowerTick; tick <= upperTick; tick++) {
      plot.append(label(x(tick / 20), 227, (tick / 20).toFixed(2)));
    }
    plot.append(label(426, 251, "Average order rating (out of 5)"));
    if (report.rating != null) {
      const avgX = x(report.rating);
      plot.append(guide(avgX, 34, avgX, 211, "#7ba98f", "4 4"),
        label(avgX, 21, "Marketplace avg. " + rating(report.rating), "middle", "#85c6ab"));
    }
    const maxOrders = Math.max(...report.top.map(c => c.orders));
    report.top.forEach((category, index) => {
      if (category.rating == null) return;
      const cx = x(category.rating), cy = y(category.sales);
      const radius = 16 * Math.sqrt(category.orders / maxOrders);
      const summary = category.name + " · " + currency(category.sales) + " · " + rating(category.rating) + "/5";
      const point = svg("g", {role: "button", tabindex: 0, "data-index": index, "aria-label": summary});
      point.append(svg("title", {}, summary),
        svg("circle", {class: "halo", cx, cy, r: radius + 5, fill: "none", stroke: "var(--lime)", opacity: 0.65}),
        svg("circle", {class: "bubble", cx, cy, r: radius, "stroke-width": 1.3}),
        label(cx, cy + 4, index + 1));
      plot.append(point);
    });
  }

  function drawTable() {
    el("rows").replaceChildren();
    report.top.forEach((category, index) => {
      const row = el("rows").insertRow();
      row.dataset.index = index;
      const cell = row.insertCell();
      const rank = document.createElement("span"), button = document.createElement("button");
      rank.className = "rank";
      rank.textContent = String(index + 1).padStart(2, "0");
      button.type = "button";
      button.className = "cat";
      button.textContent = category.name;
      cell.append(rank, button);
      for (const value of [currency(category.sales), percent(category.sales / report.sales), number.format(category.orders)]) {
        row.insertCell().textContent = value;
      }
      row.insertCell().innerHTML = '<span class="star" aria-hidden="true">★</span>' + rating(category.rating);
      const spark = svg("svg", {class: "spark", viewBox: "0 0 97 22", "aria-hidden": true});
      const max = Math.max(1, ...category.monthly);
      const points = category.monthly.map((v, i) => [2 + i * 8.4, 20 - v / max * 17].join(","));
      spark.append(svg("polyline", {points: points.join(" "), fill: "none", stroke: "#85c6ab",
        "stroke-width": 1.6, "stroke-linejoin": "round"}));
      row.insertCell().append(spark);
    });
  }

  function selectCategory(index) {
    const category = report.top[index];
    el("sel").textContent = category.name;
    const diff = category.rating - report.rating;
    const comparison = category.rating == null || report.rating == null ? "No rating comparison available."
      : "Rated " + Math.abs(diff).toFixed(2) + " points " + (diff >= 0 ? "above" : "below") + " the marketplace average.";
    el("insight").textContent = "Ranked #" + (index + 1) + " in sales. " + comparison;
    el("details").innerHTML = `<div><small>Item sales</small><strong class="lime">${currency(category.sales)}</strong></div>
      <div><small>Avg. rating</small><strong>${rating(category.rating)} / 5</strong></div>`;
    const max = Math.max(1, ...category.monthly);
    el("monthly").replaceChildren(...category.monthly.map((value, month) => {
      const height = 55 * value / max;
      const bar = svg("rect", {x: month * 30 + 2, y: 67 - height, width: 22, height, rx: 2,
        fill: value === max ? "var(--lime)" : "#57856a"});
      bar.append(svg("title", {}, months[month] + " · " + currency(value)));
      return bar;
    }));
    for (const point of el("plot").querySelectorAll("[data-index]")) {
      point.setAttribute("aria-pressed", String(Number(point.dataset.index) === index));
    }
    for (const row of el("rows").rows) {
      const active = Number(row.dataset.index) === index;
      row.classList.toggle("selected", active);
      row.querySelector("button").setAttribute("aria-pressed", String(active));
    }
  }

  function handleSelection(event) {
    const item = event.target.closest("[data-index]");
    if (item) selectCategory(Number(item.dataset.index));
  }
  el("rows").addEventListener("click", handleSelection);
  el("plot").addEventListener("click", handleSelection);
  el("plot").addEventListener("keydown", event => {
    if ([" ", "Enter"].includes(event.key)) {
      event.preventDefault();
      handleSelection(event);
    }
  });

  async function load() {
    el("retry").hidden = true;
    el("message").textContent = "Loading category performance…";
    try {
      report = await companyRun.api("/analytics/product-intelligence");
      if (!report.top.length) {
        el("message").textContent = "No category sales for this period.";
        return;
      }
      for (const category of report.top) {
        category.name = names[category.category] || category.category.replaceAll("_", " ");
      }
      drawMetrics();
      drawPlot();
      drawTable();
      selectCategory(0);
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
