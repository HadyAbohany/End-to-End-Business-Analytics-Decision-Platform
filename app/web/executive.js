(() => {
  const $ = id => document.getElementById(id);
  const fmt = n => charts.number.format(n);
  const categoryNames = {health_beauty:"Health & beauty", watches_gifts:"Watches & gifts",
    bed_bath_table:"Bed, bath & table", computers_accessories:"Computers & accessories"};
  const categoryName = value => categoryNames[value] || (value[0].toUpperCase()+value.slice(1)).replaceAll("_"," ");
  const money = n => charts.money.format(n);
  const sum = (rows,key) => rows.reduce((n,r)=>n+Number(r[key]),0);
  const rate = (n,d) => d ? (100*n/d).toFixed(1)+"%" : "—";
  let states, result, revision=0;
  function choose(state) { $("state").value=state; load(); }
  function draw() {
    const start=result.start, filter=$("state").value;
    const days=Array.from({length:7},(_,i)=>charts.shift(start,i));
    const filtered=result.daily_states.filter(r=>!filter||r.state===filter);
    const current=filtered.filter(r=>r.day>=start), prior=filtered.filter(r=>r.day<start);
    const change=key=>{
      const prev=sum(prior,key);
      if(!prev) return "No prior-week baseline";
      const pct=100*(sum(current,key)/prev-1);
      return (pct>=0?"+":"")+pct.toFixed(1)+"% vs previous week";
    };
    const priced=sum(current,"priced"), delivered=sum(current,"delivered");
    metricCards($("metrics"),[["Orders placed",fmt(sum(current,"orders")),change("orders")],["Item sales",money(sum(current,"sales")),change("sales")],
      ["Average order value",priced?money(sum(current,"sales")/priced):"—",fmt(priced)+" orders with items"],
      ["On-time delivery",rate(delivered-sum(current,"late"),delivered),fmt(delivered)+" valid deliveries"]]);
    const key=$("measure").value;
    charts.line($("trend"),days.map(d=>new Date(d+"T00:00:00Z").toLocaleDateString("en-US",{weekday:"short",timeZone:"UTC"})),[0,-7].map((delta,i)=>({
      label:(i?"Prior week":"Selected week")+" · "+charts.fmtDate(charts.shift(start,delta)),
      values:days.map(d=>sum(filtered.filter(r=>r.day===charts.shift(d,delta)),key))})));
    charts.bars($("categories"),result.categories.map(r=>categoryName(r.category)),result.categories.map(r=>Number(r.sales)),money);
    if(!result.categories.length) $("categories").textContent="No item sales in this selection.";
    const volumes=Object.keys(states).map(code=>{
      const rows=result.daily_states.filter(r=>r.state===code && r.day>=start);
      return {code,orders:sum(rows,"orders"),delivered:sum(rows,"delivered"),late:sum(rows,"late")};
    }).sort((a,b)=>b.orders-a.orders);
    $("map").replaceChildren();
    for(const r of volumes){
      const svg=document.createElementNS("http://www.w3.org/2000/svg","path");
      svg.setAttribute("d",states[r.code].path);
      svg.setAttribute("fill",["#152c27","#365748","#527e58","#80af68","#bcf36a"][[1,10,50,150].filter(n=>r.orders>=n).length]);
      if(filter===r.code)svg.classList.add("active");
      const select = () => { choose(filter===r.code?"":r.code); $("state").focus(); };
      svg.setAttribute("tabindex","0"); svg.setAttribute("role","button");
      svg.setAttribute("aria-label",states[r.code].name+" · "+r.orders+" orders");
      svg.setAttribute("aria-pressed",String(filter===r.code));
      svg.addEventListener("click",select);
      svg.addEventListener("keydown",event=>{
        if(event.key==="Enter" || event.key===" "){event.preventDefault();select();}
      });
      const title=document.createElementNS(svg.namespaceURI,"title");title.textContent=states[r.code].name+" · "+r.orders+" orders";svg.append(title);
      $("map").append(svg);
    }
    const leading=filter?volumes.filter(r=>r.code===filter):volumes.filter(r=>r.orders).slice(0,6);
    charts.table($("destinations"),["Destination","Orders","Delivered","Late","On time"],leading.map(r=>{
      const link=charts.el("button",r.code+" · "+states[r.code].name,"row-link");link.onclick=()=>choose(r.code);
      return [link,fmt(r.orders),fmt(r.delivered),fmt(r.late),rate(r.delivered-r.late,r.delivered)];
    }));
  }
  const initial = new URLSearchParams(location.search);
  if (initial.get("start")) $("period").value=initial.get("start");
  if (initial.get("measure")==="sales") $("measure").value="sales";
  let initialState=/^[A-Z]{2}$/.test(initial.get("state") || "") ? initial.get("state") : "";
  function updateUrl(){
    const url=new URL(location.href);
    for (const [key,value] of [["start",$("period").value],["state",$("state").value],["measure",$("measure").value]]) {
      if (value) url.searchParams.set(key,value);
      else url.searchParams.delete(key);
    }
    history.replaceState(null,"",url);
  }
  async function load(){
    const serial=++revision;
    $("report").hidden=true; $("retry").hidden=true;
    if(!$("period").value) { $("message").textContent="Choose a week beginning date.";return; }
    $("message").textContent="Loading historical records…";
    try {
      const q=new URLSearchParams({start:$("period").value});
      const filter = $("state").value || initialState;
      if(filter)q.set("state",filter);
      const [map, data]=await Promise.all([states || companyRun.api("/assets/brazil-states.json"),companyRun.api("/analytics/executive?"+q)]);
      if(serial!==revision)return;
      if(!states) for(const [k,s] of Object.entries(map).sort()) $("state").add(new Option(k+" · "+s.name,k));
      if(initialState){$("state").value=initialState;initialState="";if(!$("state").value) return load();}
      updateUrl();
      states=map;result=data;$("report").hidden=false;draw();$("message").textContent="";
    } catch(error){if(serial===revision){$("report").hidden=true;$("message").textContent=error.message;$("retry").hidden=false;}}
  }
  $("retry").onclick=load;
  $("period").onchange=$("state").onchange=load;
  $("measure").onchange=()=>{if(result){updateUrl();draw();}};
  load();
})();
