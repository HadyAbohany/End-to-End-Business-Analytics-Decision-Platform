const companyRun = (() => {
  async function api(path, method = "GET", body) {
    const headers = {"X-Olist-Request":"1"};
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (document.body.dataset.workspace) headers["X-Olist-Workspace"] = document.body.dataset.workspace;
    const response = await fetch(path, {method,headers,credentials:"same-origin",cache:"no-store",
      body: body !== undefined ? JSON.stringify(body) : undefined});
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      const detail = Array.isArray(data.detail) ? data.detail.map(item=>item.msg).join(" · ") : data.detail;
      const error = new Error(detail || "Request failed ("+response.status+").");
      error.status = response.status;
      if(response.status===401 && document.body.dataset.screen) {
        location.replace("/sign-in?next="+encodeURIComponent(location.pathname+location.search+location.hash));
      }
      throw error;
    }
    return response.status===204 ? null : response.json();
  }
  async function marketplace(team) {
    return (await api("/workspace/boards/"+team,"POST")).run_id;
  }
  const pages = new Set(["/", "/workspaces", "/members", "/executive", "/models", "/shipping",
    "/planning", "/customer-service", "/market-explorer", "/seller-scorecards",
    "/payments-installments", "/customer-retention", "/product-intelligence"]);
  function savedPage() {
    const saved = new URLSearchParams(location.search).get("next");
    if (!saved) return "/";
    try {
      const url = new URL(saved, location.origin);
      if (url.origin === location.origin && pages.has(url.pathname)) return url.pathname + url.search + url.hash;
    } catch { /* An invalid saved link opens the role's default page. */ }
    return "/";
  }
  function memberDestination(next, member) {
    const section = {shipping:"/shipping", cx:"/customer-service", planning:"/planning"}[member.department];
    const home = section || {viewer:"/executive", analyst:"/models"}[member.role] || "/";
    const path = new URL(next, location.origin).pathname;
    if (path === "/members" && member.role !== "admin") return home;
    if (section && path !== section && path !== "/workspaces") return home;
    return next === "/" ? home : next;
  }
  const canEdit = () => ["admin","operator","team_lead"].includes(document.body.dataset.role);
  return {api, marketplace, canEdit, savedPage, memberDestination};
})();
