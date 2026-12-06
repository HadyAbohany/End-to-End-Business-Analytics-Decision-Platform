// Both departments resume the same local replay for a company.
const companyRun = (() => {
  const key = "olist.shipping.companyRun.v2";
  const runs = () => JSON.parse(localStorage.getItem(key + ".runs") || "{}");
  const active = () => JSON.parse(localStorage.getItem(key) || "null");

  function remember(company, run) {
    localStorage.setItem(key + ".runs", JSON.stringify({ ...runs(), [company]: run }));
    localStorage.setItem(key, JSON.stringify({ company, run }));
  }

  function forCompany(company) {
    return runs()[company] || (active()?.company === company ? active().run : null);
  }

  function forget(company) {
    const saved = runs();
    delete saved[company];
    localStorage.setItem(key + ".runs", JSON.stringify(saved));
    if (active()?.company === company) localStorage.removeItem(key);
  }

  async function api(path, method = "GET", body) {
    const response = await fetch(path, {
      method, headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await response.json();
    if (!response.ok) {
      const error = new Error(data.detail || "تعذّر الاتصال");
      error.status = response.status;
      throw error;
    }
    return data;
  }
  return { active, remember, forCompany, forget, api };
})();
