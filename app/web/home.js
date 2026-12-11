(() => {
  const byId = id => document.getElementById(id);
  const departments = [
    ["shipping", "shipping", "/shipping/workspace?scope=assigned&limit=1"],
    ["planning", "planning", "/planning/sellers?limit=1"],
    ["cx", "customer-service", "/customer-service/workspace?limit=1"],
  ];
  const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  async function preview(clock) {
    const weekday = (new Date(clock.slice(0, 10) + "T00:00:00Z").getUTCDay() + 6) % 7;
    const start = charts.shift(clock, -weekday - 7);
    const data = await companyRun.api("/analytics/executive?start=" + start);
    const days = weekdays.map((_, i) => charts.shift(start, i));
    const current = data.daily_states.filter(row => row.day >= start);
    const previous = data.daily_states.filter(row => row.day < start);
    const total = (rows, field) => rows.reduce((sum, row) => sum + Number(row[field]), 0);
    const orders = total(current, "orders"), priorOrders = total(previous, "orders");
    const delivered = total(current, "delivered");
    byId("preview-range").textContent = charts.fmtDate(start) + " – " + charts.fmtDate(days[6]) + " · Last completed replay week";
    byId("week-orders").textContent = charts.number.format(orders);
    byId("week-change").textContent = priorOrders
      ? new Intl.NumberFormat("en-US", {style:"percent", signDisplay:"exceptZero", maximumFractionDigits:1}).format(orders / priorOrders - 1) + " vs. previous week"
      : "No prior-week orders for comparison";
    byId("week-sales").textContent = charts.money.format(total(current, "sales"));
    byId("week-reliability").textContent = delivered ? ((delivered - total(current, "late")) / delivered * 100).toFixed(1) + "%" : "—";
    const values = days.map(day => total(current.filter(row => row.day === day), "orders"));
    charts.line(byId("preview"), weekdays, [{label:"Orders", values}]);
    byId("executive-link").href = "/executive?start=" + start;
  }

  async function department([team, key, path]) {
    const value = byId(key + "-value"), stamp = byId(key + "-date");
    try {
      const run = await companyRun.marketplace(team);
      const data = await companyRun.api("/runs/" + run + path);
      value.textContent = charts.number.format(team === "planning" ? data.increasing : data.counts.new);
      stamp.textContent = "Simulation · " + charts.fmtDate(data.clock);
      return data.clock;
    } catch {
      value.textContent = "—";
      stamp.textContent = "Unavailable. Use Refresh overview to retry.";
    }
  }

  async function load() {
    const refresh = byId("refresh-home");
    refresh.disabled = true;
    refresh.textContent = "Refreshing…";
    const [shipping, ...others] = departments.map(department);
    try {
      const clock = await shipping;
      if (!clock) throw new Error("No shipping clock");
      await preview(clock);
    } catch {
      byId("preview-range").textContent = "Weekly summary unavailable. Use Refresh overview to retry.";
      for (const id of ["week-orders", "week-sales", "week-reliability"]) byId(id).textContent = "—";
      byId("week-change").textContent = "";
      byId("preview").replaceChildren();
      byId("executive-link").href = "/executive";
    } finally {
      await Promise.all(others);
      refresh.disabled = false;
      refresh.textContent = "Refresh overview";
    }
  }
  byId("refresh-home").onclick = load;
  load();
})();
