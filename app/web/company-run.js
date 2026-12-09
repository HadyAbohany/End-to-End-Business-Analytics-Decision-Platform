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
  const canEdit = () => ["admin","operator","team_lead"].includes(document.body.dataset.role);
  return {api, marketplace, canEdit};
})();
