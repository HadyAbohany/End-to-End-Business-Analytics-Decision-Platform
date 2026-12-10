const $ = (id) => document.getElementById(id);
const api = companyRun.api;
const isCustomerService = document.body.dataset.screen === "customer-service";
const team = isCustomerService ? "cx" : "shipping";
const department = isCustomerService ? "customer-service" : "shipping";
const sellerLabels = new Map();
const state = {
  run: null,
  tab: "new",
  offset: 0,
  count: 0,
  busy: false,
  selected: null,
  clock: null,
  caseRevision: 0,
};
const date = (value) => (value ? value.replace("T", " ").slice(0, 10) : "—");
const percent = (value) => (100 * value).toFixed(1) + "%";
const events = {
  OrderPlaced: "Order placed",
  OrderApproved: "Order approved",
  CarrierHandoff: "Carrier handoff",
  OrderDelivered: "Delivered",
  ReviewSubmitted: "Review submitted",
};
function controls() {
  const active = !!state.run && !!state.clock;
  $("start").hidden = state.busy || active;
  $("start").disabled = state.busy || active;
  $("advance").disabled = !companyRun.canEdit() || state.busy || !active || !state.clock || date(state.clock) === "2018-10-30";
  $("company").disabled = state.busy;
  $("prev").disabled = state.busy || !active || state.offset === 0;
  $("next").disabled =
    state.busy || !active || state.offset + Number($("size").value) >= state.count;
  document.querySelectorAll("[data-tab]").forEach((b) => (b.disabled = state.busy || !active));
  $("size").disabled = state.busy || !active;
  for (const id of ["follow", "close-case"]) $(id).disabled = state.busy;
}
async function act(fn) {
  if (state.busy) return;
  state.busy = true;
  controls();
  $("message").textContent = "";
  $("detail-error").textContent = "";
  try {
    await fn();
  } catch (e) {
    ($("detail").open ? $("detail-error") : $("message")).textContent =
      "Unable to complete the request. " + e.message;
  } finally {
    state.busy = false;
    controls();
  }
}
function cell(row, value, cls) {
  const td = row.insertCell();
  td.textContent = value;
  if (cls) td.className = cls;
  return td;
}
function status(row) {
  if (isCustomerService) {
    if (row.review_score != null) return "Observed review " + row.review_score + " / 5";
    return { closed: "Closed", acknowledged: "Following" }[row.status] || "Awaiting review";
  }
  if (row.delivered_at)
    return row.is_late === null
      ? "Delivered"
      : row.is_late
        ? "Delivered late"
        : "Delivered on time";
  return { closed: "Closed", acknowledged: "Following" }[row.status] || "To review";
}
function clearView() {
  state.clock = null;
  state.count = 0;
  state.selected = null;
  document.querySelectorAll("[data-tab]").forEach((button) =>
    button.setAttribute("aria-pressed", String(button.dataset.tab === state.tab)),
  );
  $("rows").replaceChildren();
  $("empty").hidden = false;
  $("empty").textContent = "Loading queue…";
  for (const key of ["new", "following", "history"]) $("n-" + key).textContent = "—";
  $("page").textContent = "";
  $("clock").textContent = "—";
  if (isCustomerService) $("coverage").hidden = true;
}
async function refresh() {
  const limit = Number($("size").value);
  const sellerFilter = $("company").value ? "&seller_id=" + encodeURIComponent($("company").value) : "";
  const data = await api(
    "/runs/" +
      state.run +
      "/" + department + "/workspace?tab=" +
      state.tab +
      "&offset=" +
      state.offset +
      "&limit=" +
      limit + (isCustomerService ? "&ranking=waiting" : "&scope=assigned") + sellerFilter,
  );
  if (data.seller_id !== null) throw new Error("Unexpected marketplace scope.");
  if ((data.filter_seller_id ?? "") !== $("company").value)
    throw new Error("Unexpected seller scope.");
  state.clock = data.clock;
  state.count = data.counts[state.tab];
  if (state.offset > 0 && !data.orders.length) {
    state.offset = Math.max(0, state.offset - limit);
    return refresh();
  }
  $("clock").textContent = charts.fmtDate(data.clock);
  $("advance").textContent = date(data.clock) === "2018-10-30" ? "End of replay" : "Advance to " + charts.fmtDate(charts.shift(data.clock, 1));
  document.dispatchEvent(new CustomEvent("workspace-data", {detail:data}));
  if (isCustomerService) {
    $("coverage").hidden = false;
    $("scored").textContent = data.total_scored;
    $("answered").textContent = data.answered;
    $("response-rate").textContent = data.total_scored ? percent(data.answered / data.total_scored) : "—";
  }
  if ($("detail").open) $("detail").close();
  $("rows").replaceChildren();
  for (const [key, n] of Object.entries(data.counts)) $("n-" + key).textContent = n;
  document
    .querySelectorAll("[data-tab]")
    .forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tab === state.tab)));
  for (const order of data.orders) {
    const row = $("rows").insertRow();
    cell(row, isCustomerService ? state.offset + row.sectionRowIndex + 1 : order.position, "number");
    cell(row, order.order_id.slice(0, 10));
    const when = isCustomerService ? order.delivered_at : order.promised_date;
    cell(row, when ? charts.fmtDate(when) : "—");
    cell(row, percent(order.priority_probability ?? order.probability), "risk");
    cell(row, status(order));
    const button = document.createElement("button");
    button.textContent = "Details";
    button.setAttribute("aria-label", "Details for order " + order.order_id.slice(0, 10));
    button.className = "row-link";
    button.onclick = () => act(async () => {
      await details(order);
      for (const other of $("rows").rows) other.classList.toggle("selected", other === row);
    });
    cell(row, "").append(button);
  }
  $("empty").hidden = !!data.orders.length;
  $("empty").textContent = "No orders in this queue at the simulation date.";
  $("page").textContent = data.orders.length
    ? state.offset + 1 + "–" + (state.offset + data.orders.length) + " of " + state.count
    : "";
}
function fact(name, val) {
  let dt = document.createElement("dt"),
    dd = document.createElement("dd");
  dt.textContent = name;
  dd.textContent = val;
  $("facts").append(dt, dd);
}
const wideQueue = matchMedia("(min-width: 1100px)");
wideQueue.addEventListener("change", () => { if ($("detail").open) $("detail").close(); });
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && $("detail").open && !$("detail").matches(":modal")) $("detail").close();
});
$("detail").addEventListener("close", () => {
  const row = $("rows").querySelector(".selected");
  row?.classList.remove("selected");
  if (document.activeElement === document.body) row?.querySelector("button")?.focus();
});
const noteDrafts = new Map();
$("note").addEventListener("input", () => {
  if (state.selected && !$("note").readOnly) noteDrafts.set(state.selected.order_id, {revision: state.caseRevision, note: $("note").value});
});
function drawActivity(history) {
  $("history-empty").hidden = history.length > 0;
  $("activity-list").replaceChildren();
  for (const [index, event] of history.entries()) {
    const before = history[index + 1];
    const changes = [];
    if (!event.actor_email) changes.push("Previously saved case");
    else {
      if (event.status !== before?.status) changes.push(event.status === "closed" ? "Case closed" : "Follow-up started");
      if (event.assignee_id !== (before?.assignee_id ?? null)) {
        changes.push(event.assignee_id ? "Assigned to " + event.assignee_email : "Assignment removed");
      }
      if (event.note !== (before?.note ?? "")) changes.push(event.note ? "Note updated" : "Note cleared");
    }
    const item = document.createElement("li");
    const title = document.createElement("strong");
    title.textContent = changes.join(" · ");
    item.append(title);
    if (event.actor_email) {
      const byline = document.createElement("small");
      const time = new Date(event.recorded_at).toLocaleString("en-GB", {timeZone: "UTC", hour12: false});
      byline.textContent = event.actor_email + " · " + time + " UTC";
      item.append(byline);
    }
    const replay = document.createElement("small");
    replay.textContent = "Simulation · " + event.replay_at.replace("T", " ");
    item.append(replay);
    if (event.note && event.note !== before?.note) {
      const note = document.createElement("p");
      note.textContent = event.note;
      item.append(note);
    }
    $("activity-list").append(item);
  }
}
async function details(order) {
  const runPath = "/runs/" + state.run;
  const [record, timeline] = await Promise.all([
    api(runPath + "/cases/" + team + "/" + order.order_id),
    isCustomerService ? null : api(runPath + "/orders/" + order.order_id),
  ]);
  const latest = record.activity[0];
  state.caseRevision = latest?.revision || 0;
  state.selected = order;
  $("order-id").textContent = order.order_id;
  $("facts").replaceChildren();
  fact("Sellers on order", order.seller_ids.map(id => sellerLabels.get(id) || id).join(", ") || "—");
  if (isCustomerService) {
    if (order.priority_probability != null) fact("Waiting-adjusted risk", percent(order.priority_probability));
    fact("Low-review risk at delivery", percent(order.probability));
    fact("Delivered", date(order.delivered_at));
    fact("Delivery against promise", order.delay_days == null ? "—" : order.delay_days === 0 ? "On the promised day" :
      Math.abs(order.delay_days) + (order.delay_days > 0 ? " days after promise" : " days before promise"));
    fact("Time awaiting review", order.waiting_days + " days");
    fact("Scored", date(order.scored_at));
    fact("Observed review", order.review_score == null ? "Awaiting review" : order.review_score + " / 5");
    if (order.answered_at) fact("Reviewed", date(order.answered_at));
  } else {
    shippingFacts(order,timeline);
  }
  const done = order.section === "history" || latest?.status === "closed" || !companyRun.canEdit();
  const owner = $("assignee");
  owner.replaceChildren(new Option("Unassigned", ""));
  for (const member of record.assignees) owner.add(new Option(member.email, member.id));
  if (latest?.assignee_id && !record.assignees.some(member => member.id === latest.assignee_id)) {
    owner.add(new Option(latest.assignee_email, latest.assignee_id));
  }
  owner.value = latest?.assignee_id || "";
  owner.disabled = done;
  drawActivity(record.activity);
  const draft = noteDrafts.get(order.order_id);
  $("note").value = !done && draft?.revision === state.caseRevision ? draft.note : (latest?.note || "");
  $("note").readOnly = done;
  document.querySelector(".actions").hidden = done;
  if (!$("detail").open) {
    if (!isCustomerService && wideQueue.matches) $("detail").show();
    else $("detail").showModal();
  }
}
function shippingFacts(order, result) {
  $("detail-risk").textContent = percent(order.probability);
  fact("Customer state", order.customer_state || "—");
  fact("Promised delivery", date(order.promised_date));
  fact("Promised lead time", order.promised_days == null ? "—" : order.promised_days + " days");
  fact(
    "First seller’s historical route average",
    order.lane_mean_days == null
      ? "Insufficient history"
      : Number(order.lane_mean_days).toFixed(1) + " days",
  );
  fact("Status", status(order));
  $("events").replaceChildren();
  for (const e of result.events) {
    const li = document.createElement("li");
    li.textContent =
      (events[e.event_type] || e.event_type) + " · " + e.event_time.replace("T", " ");
    $("events").append(li);
  }
}
async function save(status) {
  await api("/runs/" + state.run + "/cases/" + team + "/" + state.selected.order_id, "PUT", {
    status,
    note: $("note").value,
    assignee_id: $("assignee").value || null,
    expected_revision: state.caseRevision,
  });
  noteDrafts.delete(state.selected.order_id);
  $("detail").close();
  state.tab = status === "closed" ? "history" : "following";
  state.offset = 0;
  await refresh();
  $("message").textContent = isCustomerService ? "Customer service action saved." : "Shipping action saved.";
}
$("follow").onclick = () => act(() => save("acknowledged"));
$("close-case").onclick = () => act(() => save("closed"));
async function openMarketplace() {
  state.run = await companyRun.marketplace(isCustomerService ? "cx" : "shipping");
  await refresh();
}
$("company").onchange = () => act(async () => {
  state.offset = 0;
  clearView();
  await openMarketplace();
});
$("start").onclick = () => act(initializeWorkspace);
$("advance").onclick = () =>
  act(async () => {
    const d = new Date(state.clock + "Z");
    d.setUTCDate(d.getUTCDate() + 1);
    await api("/runs/" + state.run + "/advance", "POST", { until: d.toISOString().slice(0, 19) });
    state.offset = 0;
    await refresh();
  });
document.querySelectorAll("[data-tab]").forEach(
  (b) =>
    (b.onclick = () =>
      act(async () => {
        state.tab = b.dataset.tab;
        state.offset = 0;
        await refresh();
      })),
);
$("size").onchange = () =>
  act(async () => {
    state.offset = 0;
    await refresh();
  });
$("prev").onclick = () =>
  act(async () => {
    state.offset = Math.max(0, state.offset - Number($("size").value));
    await refresh();
  });
$("next").onclick = () =>
  act(async () => {
    state.offset += Number($("size").value);
    await refresh();
  });
async function initializeWorkspace() {
  if (!sellerLabels.size) {
    const companies = await api(isCustomerService ? "/companies" : "/shipping/companies");
    for (const c of companies) {
      const label = c.city + " · " + c.state + " · " + c.seller_id.slice(0, 8);
      sellerLabels.set(c.seller_id, label);
      $("company").add(new Option(label, c.seller_id));
    }
  }
  await openMarketplace();
}
act(initializeWorkspace);

window.addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });
