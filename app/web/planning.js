const $ = (id) => document.getElementById(id);
const api = companyRun.api;
const pageSize = 25;
const number = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const signed = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const day = new Intl.DateTimeFormat("en-US", { day: "numeric", month: "short", timeZone: "UTC" });

let runId;
let board;
let busy = false;
let offset = 0;
let week = "";

function range(monday, shift = 0) {
  const start = new Date(monday + "T00:00:00Z");
  start.setUTCDate(start.getUTCDate() + shift);
  const end = new Date(start);
  end.setUTCDate(end.getUTCDate() + 6);
  return day.format(start) + " – " + day.format(end);
}

function controls() {
  for (const id of ["company", "sort", "week"]) $(id).disabled = busy || !board;
  $("advance").disabled = !companyRun.canEdit() || busy || !board || board.closed;
  $("prev").disabled = busy || !board || offset === 0;
  $("next").disabled = busy || !board || offset + pageSize >= board.total;
}

let selectedSeller;
let requestId = 0;

function render() {
  $("clock").textContent = charts.fmtDate(board.clock);
  $("week").replaceChildren(...board.available_weeks.slice().reverse().map(
    (monday) => new Option(range(monday), monday)));
  $("week").value = board.week_start;
  $("range").textContent = "Forecast week " + range(board.week_start) +
    " · Previous week " + range(board.week_start, -7);
  $("actual-heading").hidden = $("error-heading").hidden = !board.closed;
  $("sellers").replaceChildren();
  for (const seller of board.rows) {
    const row = $("sellers").insertRow();
    const identity = row.insertCell();
    const code = document.createElement("bdi");
    code.title = seller.seller_id;
    code.textContent = seller.seller_id.slice(0, 8);
    const choose = charts.el("button", null, "row-link");
    choose.append(code);
    choose.onclick = () => selectSeller(seller).catch(error => { $("message").textContent = error.message; });
    identity.append(choose);
    row.insertCell().textContent = seller.city.replace(/\b\w/g, c => c.toUpperCase()) + ", " + seller.state;
    row.insertCell().textContent = seller.method === "shared_ridge" ? "Shared Ridge" : "Previous week";
    row.dataset.seller = seller.seller_id;
    row.insertCell().textContent = number.format(seller.previous_orders);
    row.insertCell().textContent = number.format(seller.forecast);
    const delta = document.createElement("bdi");
    delta.dir = "ltr";
    delta.textContent = signed.format(seller.expected_change);
    row.insertCell().append(delta);
    if (board.closed) {
      row.insertCell().textContent = number.format(seller.actual);
      const error = document.createElement("bdi");
      error.dir = "ltr";
      error.textContent = signed.format(seller.actual - seller.forecast);
      row.insertCell().append(error);
    }
  }
  $("page-info").textContent = board.total
    ? number.format(offset + 1) + " – " + number.format(offset + board.rows.length) + " of " + number.format(board.total) + " sellers"
    : "No matching sellers";
  $("comparison").hidden = false;
}

async function refresh() {
  const query = new URLSearchParams({ sort: $("sort").value, offset, limit: pageSize });
  if ($("company").value) query.set("seller_id", $("company").value);
  if (week) query.set("week_start", week);
  board = await api("/runs/" + runId + "/planning/sellers?" + query);
  week = board.week_start;
  render();
  const current = board.rows.find(seller => seller.seller_id === selectedSeller) || board.rows[0];
  if (current) await selectSeller(current);
  else {
    requestId++;
    for (const id of ["seller-trend","target-bars","chart-seller","week-status"]) $(id).replaceChildren();
  }
}

async function selectSeller(seller) {
  const request = ++requestId;
  selectedSeller = seller.seller_id;
  document.querySelectorAll("#sellers tr").forEach(r => r.classList.toggle("selected",r.dataset.seller===selectedSeller));
  $("chart-seller").textContent = seller.seller_id.slice(0,8)+" · "+seller.city+", "+seller.state;
  $("week-status").textContent = board.closed ? "Closed week · "+range(board.week_start) : "Open week · Actual orders appear after close.";
  const labels = ["Previous week", "Forecast"];
  const values = [seller.previous_orders,seller.forecast];
  if (board.closed) {labels.push("Actual orders"); values.push(seller.actual);}
  charts.bars($("target-bars"),labels,values);
  $("variance").hidden = !board.closed;
  $("variance").querySelector("strong").textContent = board.closed
    ? signed.format(Number((seller.actual-seller.forecast).toFixed(1))) : "";
  $("seller-trend").textContent = "Loading seller history…";
  const history = await api("/runs/"+runId+"/planning/sellers/"+seller.seller_id+
    "/history?week_start="+board.week_start);
  if (request !== requestId) return;
  charts.line($("seller-trend"),history.map(r=>day.format(new Date(r.monday+"T00:00:00Z"))),[
    {label:"Actual",values:history.map(r=>r.actual)}, {label:"Forecast",missing:"not issued",values:history.map(r=>r.forecast)}]);
}

async function initialize() {
  const companies = await api("/planning/companies");
  const options = companies.map((c) => new Option(c.city + " · " + c.state + " · " + c.seller_id.slice(0, 8), c.seller_id));
  $("company").replaceChildren(new Option("All sellers", ""), ...options);
  runId = await companyRun.marketplace("planning");
  await refresh();
}

async function act(action) {
  if (busy) return;
  busy = true;
  controls();
  $("retry").hidden = true;
  $("message").textContent = "Loading forecasts…";
  try {
    await action();
    $("message").textContent = "";
  } catch (error) {
    board = null;
    $("comparison").hidden = true;
    $("message").textContent = "Unable to load forecasts. " + error.message;
    $("retry").hidden = false;
  } finally {
    busy = false;
    controls();
  }
}

function firstPage() {
  offset = 0;
  return refresh();
}
$("company").onchange = $("sort").onchange = () => act(firstPage);
$("week").onchange = () => act(() => {
  week = $("week").value;
  return firstPage();
});
$("prev").onclick = () => act(() => { offset -= pageSize; return refresh(); });
$("next").onclick = () => act(() => { offset += pageSize; return refresh(); });
$("advance").onclick = () => act(async () => {
  await api("/runs/" + runId + "/advance", "POST", { until: board.week_end + "T00:00:00" });
  week = board.week_start;
  await firstPage();
});
$("retry").onclick = () => act(() => { offset = 0; week = ""; return initialize(); });
act(initialize);
