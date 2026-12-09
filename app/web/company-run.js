const companyRun = (() => {
  async function api(path, method = "GET", body) {
    const response = await fetch(path, {method, headers: body ? {"Content-Type":"application/json"} : {},
      body: body ? JSON.stringify(body) : undefined});
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      const error = new Error(typeof data.detail === "string" ? data.detail : "Request failed ("+response.status+").");
      error.status = response.status;
      throw error;
    }
    return response.json();
  }
  async function marketplace(team) {
    const key = "olist."+team+".marketplace.run.v1";
    async function resume() {
      const id = localStorage.getItem(key);
      let run;
      if (id) {
        try { run = await api("/runs/"+id); }
        catch (error) { if (error.status !== 404) throw error; }
      }
      if (!run || run.seller_id !== null) {
        run = await api("/runs", "POST", {seller_id:null});
        localStorage.setItem(key, run.run_id);
      }
      const initial = team === "planning" ? "2018-06-04T00:00:00" : "2018-06-08T00:00:00";
      if (run.clock < initial) await api("/runs/"+run.run_id+"/advance","POST",{until:initial});
      return run.run_id;
    }
    return navigator.locks ? navigator.locks.request(key,resume) : resume();
  }
  return {api, marketplace};
})();
