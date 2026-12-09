(async () => {
  const byId = id => document.getElementById(id);
  async function preview(clock) {
    const weekday = (new Date(clock.slice(0,10)+"T00:00:00Z").getUTCDay()+6)%7;
    const start = charts.shift(clock,-weekday-7);
    const data = await companyRun.api("/analytics/executive?start="+start);
    const days=Array.from({length:7},(_,i)=>charts.shift(start,i));
    byId("preview-range").textContent=charts.fmtDate(start)+" – "+charts.fmtDate(days[6]);
    charts.line(byId("preview"),["Mon","Tue","Wed","Thu","Fri","Sat","Sun"],[{label:"Orders",values:days.map(d=>data.daily_states.filter(r=>r.day===d).reduce((n,r)=>n+r.orders,0))}]);
  }
  async function department(team, key, path) {
    if(document.body.dataset.department && document.body.dataset.department!==team){
      byId(key+"-value").closest("article").hidden=true;
      if(team==="shipping") await preview("2018-06-08").catch(error=>{byId("preview").textContent=error.message;});
      return;
    }
    let day="2018-06-08";
    try {
      const run=await companyRun.marketplace(team);
      const data=await companyRun.api("/runs/"+run+path);
      day=data.clock;
      byId(key+"-value").textContent=charts.number.format(team==="planning"?data.increasing:data.counts.new);
      byId(key+"-date").textContent="Simulation · "+charts.fmtDate(day);
    } catch(error) {byId(key+"-date").textContent=error.message;}
    if(team==="shipping") {
      try {await preview(day);} catch(error) {byId("preview").textContent=error.message;}
    }
  }
  await Promise.all([department("shipping","shipping","/shipping/workspace?scope=assigned&limit=1"),
    department("cx","customer-service","/customer-service/workspace?limit=1"),
    department("planning","planning","/planning/sellers?limit=1")]);
})();
