(() => {
  const views=Array.from(document.querySelectorAll("[data-view]"));
  let active="queue", workspaceData, revision=0;
  const fmt=n=>charts.number.format(n);
  const rate=(n,d)=>d?(100*n/d).toFixed(1)+"%":"—";
  async function render() {
    const request=++revision;
    try {
      if(isCustomerService && workspaceData){
        charts.bars($("age-bars"),["0–2 days","3–7 days","8–14 days","15+ days"],workspaceData.waiting_buckets);
        charts.bars($("star-bars"),["1 star","2 stars","3 stars","4 stars","5 stars"],workspaceData.first_reviews);
      } else if(active==="capacity" && workspaceData){
        for(const id of ["shortlist","test-metrics","policy-table"]) $(id).replaceChildren();
        $("capacity-date").textContent="Loading daily policy simulation…";
        const q=new URLSearchParams({day:workspaceData.clock.slice(0,10),budget:$("budget").value,strategy:$("strategy").value});
        const data=await api("/analytics/review-capacity?"+q);
        if(request!==revision)return;
        const shortlist=data.shortlist;
        $("capacity-date").textContent=charts.fmtDate(data.day)+" · "+(shortlist?shortlist.orders.length+" selected from "+fmt(shortlist.eligible)+" eligible orders after prior daily selections.":"Outside the historical policy window.");
        const headings = ["Rank","Order","State","Promised delivery","Checkout risk"];
        const orders = (shortlist?.orders||[]).map((r,i)=>[i+1,r.order_id.slice(0,10),r.customer_state, r.promised_date?charts.fmtDate(r.promised_date):"—",rate(r.risk,1)]);
        const split = Math.ceil(orders.length/2);
        const groups = [orders.slice(0,split),orders.slice(split)].filter(group=>group.length);
        $("shortlist").replaceChildren();
        for (const group of groups) {
          const fragment = document.createDocumentFragment();
          charts.table(fragment, headings, group);
          $("shortlist").append(fragment);
        }
        const t=data.test[data.strategy];
        metricCards($("test-metrics"),[["Orders reviewed",fmt(t.reviewed),t.days+" daily decisions"],["Late orders found",fmt(t.late),fmt(t.total_late)+" late in cohort"],
          ["Precision",rate(t.late,t.known),fmt(t.known)+" known outcomes"],["Recall",rate(t.late,t.total_late),fmt(t.before_promise)+" found by promise"]]);
        charts.table($("policy-table"),["Policy","Reviewed","Late found","By promise","Unknown","Precision"],["risk","fifo"].map(k=>{
          const r=data.test[k];return [k==="risk"?"Highest checkout risk":"Oldest open order",fmt(r.reviewed),r.late,r.before_promise,r.reviewed-r.known,rate(r.late,r.known)];
        }));
      } else if(active==="performance"){
        for(const id of ["performance-metrics","delivery-trend","reliability","delivery-states"]) $(id).replaceChildren();
        if(!$("period").value){$("message").textContent="Choose a week beginning date.";return;}
        $("message").textContent="Loading delivery performance…";
        const start=$("period").value, rows=await api("/analytics/shipping-performance?start="+start);
        if(request!==revision)return;
        $("message").textContent="";
        const current=rows.filter(r=>r.day>=start), sum=(rs,key)=>rs.reduce((n,r)=>n+r[key],0);
        const delivered=sum(current,"delivered"), late=sum(current,"late");
        metricCards($("performance-metrics"),[["Valid deliveries",fmt(delivered),"By delivery date"],["On time",fmt(delivered-late),"Arrived by the promised day"],["Late deliveries",fmt(late),"Past the promised day"],["On-time rate",rate(delivered-late,delivered),"All sellers"]]);
        const days=Array.from({length:7},(_,i)=>charts.shift(start,i));
        charts.line($("delivery-trend"),days.map(d=>d.slice(5)),[0,-7].map((offset,i)=>({label:i?"Previous week":"Selected week",values:days.map(d=>sum(rows.filter(r=>r.day===charts.shift(d,offset)),"delivered"))})));
        $("reliability").replaceChildren();
        const ring=charts.el("div",rate(delivered-late,delivered),"donut");
        ring.style.setProperty("--ontime",delivered?((delivered-late)*100/delivered)+"%":"0%");
        $("reliability").append(ring,charts.el("p","On time · "+fmt(delivered-late)+"   /   Late · "+fmt(late)));
        const states=[...new Set(current.map(r=>r.state))].map(s=>{
          const rs=current.filter(r=>r.state===s);const d=sum(rs,"delivered"),l=sum(rs,"late");return [s,d,d-l,l,rate(d-l,d)];
        }).sort((a,b)=>b[1]-a[1]);
        charts.table($("delivery-states"),["State","Delivered","On time","Late","On-time rate"],states);
      }
    } catch(error){if(request===revision)$("message").textContent=error.message;}
  }
  function switchView() {
    const key=location.hash.slice(1);
    active=views.some(b=>b.dataset.view===key)?key:"queue";
    for(const b of views){const selected=b.dataset.view===active;b.setAttribute("aria-pressed",String(selected));$("view-"+b.dataset.view).hidden=!selected;}
    if(isCustomerService) $("view-insights").hidden=false;
    if($("detail").open) $("detail").close();
    $("queue-controls").hidden=active==="performance";
    document.querySelector(".stamp").hidden=active==="performance";
    if(!isCustomerService){
      document.querySelector("h1").textContent={queue:"Shipping work queue",capacity:"Review capacity",performance:"Shipping performance"}[active];
      document.querySelector(".heading p").textContent={
        queue:"Review open orders in descending order of checkout delay risk.",
        capacity:"Compare daily review policies across marketplace orders.",
        performance:"Completed deliveries across Brazil, grouped by delivery date."
      }[active];
    }
    $("company").parentElement.hidden=active==="capacity";
    $("message").textContent="";
    render();
  }
  views.forEach(b=>b.onclick=()=>{location.hash=b.dataset.view;});
  for(const id of ["budget","strategy","period"]) if($(id)) $(id).onchange=render;
  document.addEventListener("workspace-data",e=>{workspaceData=e.detail;render();});
  window.addEventListener("hashchange",switchView);
  switchView();
})();
