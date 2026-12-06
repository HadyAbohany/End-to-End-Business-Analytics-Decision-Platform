const $ = (id) => document.getElementById(id);
const api = companyRun.api;
const firstMonday = "2018-06-04T00:00:00";
const lastClose = "2018-08-27T00:00:00";
const number = new Intl.NumberFormat("ar-EG", { maximumFractionDigits: 1 });
const signed = new Intl.NumberFormat("ar-EG", { maximumFractionDigits: 1, signDisplay: "exceptZero" });
const day = new Intl.DateTimeFormat("ar-EG", { day: "numeric", month: "short", timeZone: "UTC" });
let runId = null;
let plan = null;
let busy = true;

function controls() {
  $("company").disabled = busy || !$("company").options.length;
  $("start").disabled = busy || !$("company").value || !!runId;
  $("advance").disabled = busy || !plan || plan.clock >= lastClose;
  $("advance").textContent = plan && plan.clock < firstMonday ? "تقديم الساعة لأول توقع" : "إغلاق الأسبوع وعرض الفعلي";
}

function label(method) {
  return method === "shared_ridge" ? "انحدار Ridge المشترك" : "عدد طلبات الأسبوع السابق";
}

function range(week) {
  const sunday = new Date(week.week_end + "Z");
  sunday.setUTCDate(sunday.getUTCDate() - 1);
  return day.format(new Date(week.origin + "Z")) + " – " + day.format(sunday);
}

function render() {
  const weeks = plan?.weeks || [];
  $("clock").textContent = plan ? plan.clock.slice(0, 10) : "—";
  $("summary").hidden = weeks.length === 0;
  $("empty").hidden = weeks.length > 0;
  $("empty").textContent = plan ? "أول توقع يصدر الاثنين ٤ يونيو." : "اختار الشركة وافتح خطتها لعرض التوقعات.";
  $("weeks").replaceChildren();
  if (!weeks.length) return;

  const current = weeks[0];
  $("week-label").textContent = current.actual === null ? "توقع الأسبوع الحالي" : "آخر أسبوع مكتمل";
  $("week-range").textContent = range(current);
  $("method").textContent = label(current.method);
  $("forecast").textContent = number.format(current.forecast);
  $("actual").textContent = current.actual === null ? "—" : number.format(current.actual);
  $("difference").textContent = current.difference === null ? "—" : signed.format(current.difference);
  for (const week of weeks) {
    const row = $("weeks").insertRow();
    const values = [range(week), label(week.method), number.format(week.forecast),
      week.actual === null ? "—" : number.format(week.actual),
      week.difference === null ? "—" : signed.format(week.difference),
      week.actual === null ? "مفتوح" : "مكتمل"];
    for (const value of values) row.insertCell().textContent = value;
  }
}

async function refresh() {
  plan = await api("/runs/" + runId + "/planning/weekly");
  if (plan.seller_id !== $("company").value) throw new Error("اختيار الشركة غير متطابق.");
  render();
}

async function act(action) {
  if (busy) return;
  busy = true;
  controls();
  $("message").textContent = "";
  try {
    await action();
  } catch (error) {
    if (error.status === 404 && runId) {
      companyRun.forget($("company").value);
      runId = null;
      plan = null;
      render();
    }
    $("message").textContent = "تعذّر تنفيذ الطلب. " + error.message;
  } finally {
    busy = false;
    controls();
  }
}

async function selectCompany() {
  const company = $("company").value;
  runId = companyRun.forCompany(company);
  plan = null;
  render();
  if (runId) {
    await refresh();
    companyRun.remember(company, runId);
  }
}

$("company").onchange = () => act(selectCompany);
$("start").onclick = () => act(async () => {
  const company = $("company").value;
  const run = await api("/runs", "POST", { seller_id: company });
  runId = run.run_id;
  companyRun.remember(company, runId);
  await refresh();
  await api("/runs/" + runId + "/advance", "POST", { until: firstMonday });
  await refresh();
});
$("advance").onclick = () => act(async () => {
  const closing = plan.weeks[0];
  const until = closing ? closing.week_end : firstMonday;
  await api("/runs/" + runId + "/advance", "POST", { until });
  await refresh();
  if (closing) {
    const closed = plan.weeks.find((week) => week.origin === closing.origin);
    $("message").textContent = "أُغلق أسبوع " + range(closed) + ". الفعلي " +
      number.format(closed.actual) + " طلب، والفرق " + signed.format(closed.difference) + ".";
  }
});

busy = false;
act(async () => {
  const companies = await api("/planning/companies");
  const groups = [document.createElement("optgroup"), document.createElement("optgroup")];
  groups[0].label = "شركات لها سجل منتظم · موديل Ridge";
  groups[1].label = "شركات أخرى · توقع الأسبوع السابق";
  for (const c of companies) {
    groups[c.regular ? 0 : 1].append(new Option(c.city + " · " + c.state + " · " + c.seller_id.slice(0, 8), c.seller_id));
  }
  $("company").replaceChildren(...groups);
  const saved = companyRun.active();
  if (saved && companies.some((c) => c.seller_id === saved.company)) $("company").value = saved.company;
  await selectCompany();
});
window.addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });
