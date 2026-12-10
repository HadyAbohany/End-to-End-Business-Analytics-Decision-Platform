(() => {
  const el = id => document.getElementById(id);
  const number = new Intl.NumberFormat("en-US");
  const share = (count, total) => total ? (100 * count / total).toFixed(1) + "%" : "—";
  const titles = {
    all: "All categories", furniture_decor: "Furniture & Décor", computers_accessories: "Computer Accessories",
    health_beauty: "Health & Beauty", watches_gifts: "Watches & Gifts", sports_leisure: "Sports & Leisure",
    bed_bath_table: "Bed, Bath & Table", fashio_female_clothing: "Women’s Clothing",
    costruction_tools_garden: "Garden Construction Tools", costruction_tools_tools: "Construction Tools",
    home_confort: "Home Comfort", arts_and_craftmanship: "Arts & Crafts", la_cuisine: "Kitchen Specialty",
    fashion_male_clothing: "Men’s Clothing", home_comfort_2: "Home Comfort II", home_appliances_2: "Home Appliances II",
  };
  const categoryTitle = key => titles[key] || key.replaceAll("_", " ").replace(/\b\w/g, letter => letter.toUpperCase());
  const modes = [
    {key: "buyers", title: "Buyer states", note: "Orders by customer destination.", metric: "Orders received"},
    {key: "sellers", title: "Seller states", note: "Orders by seller origin.", metric: "Orders supplied"},
  ];
  const scale = [
    ["0", "#20352e"], ["&lt;1%", "#375743"], ["1–&lt;5%", "#598263"],
    ["5–&lt;15%", "#8fb877"], ["15%+", "#bcf36a"],
  ];
  const labelledStates = new Set(["AM", "MG", "MT", "SP", "BA", "RS", "GO", "PA", "PR", "MS"]);
  let report, states;

  function svg(tag, attributes, text) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function buildMaps(codes) {
    const legend = scale.map(([label, color]) => `<span><i style="background:${color}"></i>${label}</span>`).join("");
    el("maps").innerHTML = modes.map(({key, title, note}) => `
      <section class="market-panel"><h2>${title}</h2><p>${note}</p>
        <div class="mapgrid">
          <svg class="map" id="map-${key}" viewBox="0 0 310 300" role="group" aria-label="${title} in Brazil"></svg>
          <div><small class="rankhead">Top states by orders</small><div class="ranks" id="rank-${key}"></div></div>
        </div><div class="key"><strong>Share of orders</strong>${legend}</div>
      </section>`).join("");
    for (const {key} of modes) {
      const map = el("map-" + key);
      for (const code of codes) {
        const path = svg("path", {d: states[code].path, tabindex: 0, role: "button", "data-state": code});
        path.append(svg("title", {}));
        map.append(path);
        if (labelledStates.has(code)) {
          const box = path.getBBox();
          const center = new DOMPoint(box.x + box.width / 2, box.y + box.height / 2);
          if (path.isPointInFill(center)) {
            map.append(svg("text", {x: center.x, y: center.y + 2, "text-anchor": "middle", "data-label": code,
              "aria-hidden": true}, code));
          }
        }
      }
    }
  }

  function drawMap(key, counts, total) {
    const map = el("map-" + key);
    for (const path of map.querySelectorAll("path")) {
      const code = path.dataset.state;
      const count = counts[code] || 0;
      const fraction = count / total;
      const level = count === 0 ? 0 : fraction < .01 ? 1 : fraction < .05 ? 2 : fraction < .15 ? 3 : 4;
      path.setAttribute("fill", scale[level][1]);
      const label = states[code].name + " · " + number.format(count) + " orders · " + share(count, total);
      path.setAttribute("aria-label", label);
      path.firstChild.textContent = label;
      const abbreviation = map.querySelector(`[data-label="${code}"]`);
      if (abbreviation) abbreviation.setAttribute("fill", level >= 3 ? "#162a1b" : "#d1e4d4");
    }
    const top = Object.entries(counts).sort(([a, n], [b, m]) => m - n || a.localeCompare(b)).slice(0, 5);
    el("rank-" + key).innerHTML = top.map(([code, count]) => `
      <button type="button" data-state="${code}"><span class="abbr">${code}</span>
        <span>${states[code].name}</span><strong>${number.format(count)}</strong>
        <i style="width:${100 * count / top[0][1]}%"></i></button>`).join("");
  }

  function selectState(code) {
    const category = report[el("category").value];
    el("state").value = code;
    el("stateName").textContent = states[code].name + " · " + code;
    el("statefig").innerHTML = modes.map(({key, metric}) => {
      const count = category[key][code] || 0;
      return `<div><small>${metric}</small><b>${number.format(count)}</b>
        <span>${share(count, category.orders)} of category orders</span></div>`;
    }).join("");
    for (const path of el("maps").querySelectorAll("path")) {
      const selected = path.dataset.state === code;
      path.classList.toggle("chosen", selected);
      path.setAttribute("aria-pressed", String(selected));
    }
  }

  function drawCategory() {
    const category = report[el("category").value];
    const {orders, interstate, routes} = category;
    const metrics = [
      ["Interstate order share", share(interstate, orders), number.format(interstate) + " orders from another state"],
      ["Delivered orders", number.format(orders), "Distinct orders in selection"],
      ["Buyer states", Object.keys(category.buyers).length, "States receiving orders"],
      ["Seller states", Object.keys(category.sellers).length, "States supplying orders"],
    ];
    el("kpis").innerHTML = metrics.map(([name, value, note]) =>
      `<div class="kpi"><span>${name}</span><strong>${value}</strong><small>${note}</small></div>`).join("");
    for (const {key} of modes) drawMap(key, category[key], orders);
    el("routes").innerHTML = routes.map(({seller, buyer, orders: count}) => `<tr>
      <td>${states[seller].name}<span class="flow">→</span>${states[buyer].name}</td>
      <td class="barcol"><div><i style="width:${100 * count / routes[0].orders}%"></i></div></td>
      <td>${number.format(count)}</td><td>${share(count, interstate)}</td></tr>`).join("")
      || '<tr><td colspan="4">No interstate orders in this selection.</td></tr>';
    selectState(el("state").value);
  }

  async function load() {
    el("retry").hidden = true;
    el("message").textContent = "Loading market data…";
    try {
      [report, states] = await Promise.all([
        companyRun.api("/analytics/market-explorer"), companyRun.api("/assets/brazil-states.json"),
      ]);
      if (!report.all?.orders) {
        el("message").textContent = "No delivered orders in this period.";
        return;
      }
      const categories = Object.keys(report).filter(key => key !== "all")
        .sort((a, b) => categoryTitle(a).localeCompare(categoryTitle(b), "en"));
      el("category").replaceChildren(...["all", ...categories].map(key => new Option(categoryTitle(key), key)));
      el("category").value = report.furniture_decor ? "furniture_decor" : "all";
      const codes = Object.keys(states).sort((a, b) => states[a].name.localeCompare(states[b].name, "en"));
      el("state").replaceChildren(...codes.map(code => new Option(states[code].name + " · " + code, code)));
      el("state").value = "SP";
      el("report").hidden = false;
      buildMaps(codes);
      el("market-tabs").hidden = false;
      el("category").disabled = false;
      displayTab();
      el("message").textContent = "";
    } catch (error) {
      el("report").hidden = true;
      el("category").disabled = true;
      el("message").textContent = "Could not load Market Explorer. " + error.message;
      el("retry").hidden = false;
    }
  }

  function displayTab() {
    if (el("category").disabled) return;
    const freight = new URL(location.href).searchParams.get("tab") === "freight";
    el("report").hidden = freight;
    el("freight-panel").hidden = !freight;
    for (const tab of el("market-tabs").querySelectorAll("[role=tab]")) {
      const selected = tab.id === (freight ? "tab-freight" : "tab-geography");
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
    }
    el("market-title").textContent = freight ? "Freight Analytics" : "Market Explorer";
    el("market-description").textContent = freight ? "Compare shipping charges within and across Brazilian state lines."
      : "Explore where customers buy and which states supply their orders.";
    document.title = freight ? "Freight Analytics · Market Explorer · Olist" : "Market Explorer · Olist";
    if (freight) freightAnalytics.show();
    else drawCategory();
  }

  el("market-tabs").addEventListener("click", event => {
    const tab = event.target.closest("[role=tab]");
    if (!tab || tab.getAttribute("aria-selected") === "true") return;
    const url = new URL(location.href);
    if (tab.id === "tab-freight") url.searchParams.set("tab", "freight");
    else url.searchParams.delete("tab");
    history.pushState(null, "", url);
    displayTab();
  });
  el("market-tabs").addEventListener("keydown", event => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const first = event.key === "Home" || (event.key !== "End" && event.target.id === "tab-freight");
    const target = el(first ? "tab-geography" : "tab-freight");
    target.focus();
    target.click();
  });
  window.addEventListener("popstate", displayTab);
  el("category").addEventListener("change", displayTab);
  el("state").addEventListener("change", event => selectState(event.target.value));
  el("maps").addEventListener("click", event => {
    const target = event.target.closest("[data-state]");
    if (target) selectState(target.dataset.state);
  });
  el("maps").addEventListener("keydown", event => {
    if (event.target.matches("path[data-state]") && ["Enter", " "].includes(event.key)) {
      event.preventDefault();
      selectState(event.target.dataset.state);
    }
  });
  el("retry").addEventListener("click", load);
  load();
})();
