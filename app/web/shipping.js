const $ = (id) => document.getElementById(id);
const store = "olist.shipping.companyRun.v2";
const savedRuns = JSON.parse(localStorage.getItem(store + ".runs") || "{}");
const state = {
  run: null,
  company: null,
  tab: "new",
  offset: 0,
  count: 0,
  busy: false,
  selected: null,
  clock: null,
};
const date = (value) => (value ? value.replace("T", " ").slice(0, 10) : "—");
const percent = (value) => (100 * value).toFixed(1) + "%";
const events = {
  OrderPlaced: "تم الشراء",
  OrderApproved: "تم الاعتماد",
  CarrierHandoff: "تسليم لشركة الشحن",
  OrderDelivered: "تسليم للعميل",
  ReviewSubmitted: "تسجيل تقييم",
};
async function api(path, method = "GET", body) {
  const response = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) throw new Error((await response.json()).detail || "تعذر الاتصال");
  return response.json();
}
function controls() {
  const active = !!state.run && state.company === $("company").value;
  $("start").disabled = state.busy || !$("company").value || active;
  $("advance").disabled = state.busy || !active || date(state.clock) === "2018-10-30";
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
      "تعذّر تنفيذ الطلب. " + e.message;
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
  if (row.delivered_at)
    return row.is_late === null
      ? "تم التسليم"
      : row.is_late
        ? "تم التسليم متأخرًا"
        : "تم التسليم في الموعد";
  return { closed: "مغلقة", acknowledged: "قيد المتابعة" }[row.status] || "للمراجعة";
}
function clearView() {
  $("rows").replaceChildren();
  $("empty").hidden = false;
  $("empty").textContent = "افتح قائمة الشركة لعرض طلباتها.";
  for (const key of ["new", "following", "history"]) $("n-" + key).textContent = "—";
  $("page").textContent = "";
  $("clock").textContent = "—";
}
async function refresh() {
  const limit = Number($("size").value);
  const data = await api(
    "/runs/" +
      state.run +
      "/shipping/workspace?tab=" +
      state.tab +
      "&offset=" +
      state.offset +
      "&limit=" +
      limit,
  );
  if (data.seller_id !== state.company) throw new Error("اختيار الشركة غير متطابق.");
  state.clock = data.clock;
  state.count = data.counts[state.tab];
  if (state.offset > 0 && !data.orders.length) {
    state.offset = Math.max(0, state.offset - limit);
    return refresh();
  }
  $("clock").textContent = date(data.clock);
  $("rows").replaceChildren();
  for (const [key, n] of Object.entries(data.counts)) $("n-" + key).textContent = n;
  document
    .querySelectorAll("[data-tab]")
    .forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tab === state.tab)));
  for (const order of data.orders) {
    const row = $("rows").insertRow();
    cell(row, order.position, "number");
    cell(row, order.order_id.slice(0, 10), "number");
    cell(row, date(order.promised_date));
    cell(row, percent(order.probability), "risk");
    cell(row, status(order));
    const button = document.createElement("button");
    button.textContent = "تفاصيل";
    button.onclick = () => act(() => details(order));
    cell(row, "").append(button);
  }
  $("empty").hidden = !!data.orders.length;
  $("empty").textContent = "لا توجد طلبات في هذه القائمة عند التوقيت الحالي.";
  $("page").textContent = data.orders.length
    ? state.offset + 1 + "–" + (state.offset + data.orders.length) + " من " + state.count
    : "";
}
function fact(name, val) {
  let dt = document.createElement("dt"),
    dd = document.createElement("dd");
  dt.textContent = name;
  dd.textContent = val;
  $("facts").append(dt, dd);
}
async function details(order) {
  const result = await api("/runs/" + state.run + "/orders/" + order.order_id);
  state.selected = order;
  $("order-id").textContent = order.order_id;
  $("facts").replaceChildren();
  fact("درجة الخطر", percent(order.probability));
  fact("ولاية العميل", order.customer_state || "—");
  fact("موعد التسليم الموعود", date(order.promised_date));
  fact("المدة الموعودة", order.promised_days == null ? "—" : order.promised_days + " يوم");
  fact(
    "متوسط التوصيل السابق لمسار أول بائع",
    order.lane_mean_days == null
      ? "سجل غير كافٍ"
      : Number(order.lane_mean_days).toFixed(1) + " يوم",
  );
  fact("الحالة", status(order));
  $("events").replaceChildren();
  for (const e of result.events) {
    const li = document.createElement("li");
    li.textContent =
      (events[e.event_type] || e.event_type) + " · " + e.event_time.replace("T", " ");
    $("events").append(li);
  }
  $("note").value = order.note || "";
  const done = !!order.delivered_at || order.status === "closed";
  $("note").readOnly = done;
  document.querySelector(".actions").hidden = done;
  if (!$("detail").open) $("detail").showModal();
}
async function save(status) {
  await api("/runs/" + state.run + "/cases/shipping/" + state.selected.order_id, "PUT", {
    status,
    note: $("note").value,
  });
  $("detail").close();
  state.tab = status === "closed" ? "history" : "following";
  state.offset = 0;
  await refresh();
  $("message").textContent = "تم حفظ إجراء فريق الشحن.";
}
$("follow").onclick = () => act(() => save("acknowledged"));
$("close-case").onclick = () => act(() => save("closed"));
$("company").onchange = () =>
  act(async () => {
    state.company = $("company").value;
    state.run = savedRuns[state.company] || null;
    state.offset = 0;
    state.tab = "new";
    if (state.run) {
      localStorage.setItem(store, JSON.stringify({ run: state.run, company: state.company }));
      await refresh();
    } else clearView();
  });
$("start").onclick = () =>
  act(async () => {
    const company = $("company").value;
    const run = await api("/runs", "POST", { seller_id: company });
    state.run = run.run_id;
    state.company = company;
    state.tab = "new";
    state.offset = 0;
    state.clock = run.clock;
    savedRuns[company] = state.run;
    localStorage.setItem(store + ".runs", JSON.stringify(savedRuns));
    localStorage.setItem(store, JSON.stringify({ run: state.run, company }));
    await api("/runs/" + state.run + "/advance", "POST", { until: "2018-06-08T00:00:00" });
    await refresh();
  });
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
act(async () => {
  const companies = await api("/shipping/companies");
  for (const c of companies)
    $("company").add(
      new Option(c.city + " · " + c.state + " · " + c.seller_id.slice(0, 8), c.seller_id),
    );
  const old = JSON.parse(localStorage.getItem(store) || "null");
  if (old && companies.some((c) => c.seller_id === old.company)) {
    $("company").value = old.company;
    state.run = old.run;
    state.company = old.company;
    try {
      await refresh();
      savedRuns[old.company] = old.run;
    } catch (e) {
      localStorage.removeItem(store);
      delete savedRuns[old.company];
      localStorage.setItem(store + ".runs", JSON.stringify(savedRuns));
      state.run = null;
      clearView();
      throw e;
    }
  } else clearView();
});
