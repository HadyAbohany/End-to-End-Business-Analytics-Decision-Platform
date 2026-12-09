const charts = (() => {
  const number = new Intl.NumberFormat("en-US", {maximumFractionDigits: 1});
  const money = new Intl.NumberFormat("en-US", {style:"currency", currency:"BRL", currencyDisplay:"narrowSymbol"});
  const fmtDate = value => new Date(value.slice(0,10)+"T00:00:00Z").toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric",timeZone:"UTC"});
  function shift(day, days) {
    const d = new Date(day.slice(0,10)+"T00:00:00Z");
    d.setUTCDate(d.getUTCDate()+days);
    return d.toISOString().slice(0,10);
  }
  function el(tag, text, cls) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }
  function bars(host, labels, values, format = n => number.format(n)) {
    host.replaceChildren();
    const max = Math.max(...values,1);
    for (const [i,label] of labels.entries()) {
      const item = el("div",null,"bar-item");
      const caption = el("div");
      caption.append(el("span",label),el("strong",format(values[i])));
      const track = el("div",null,"track");
      const fill = el("i");
      fill.style.width = (100*values[i]/max)+"%";
      track.append(fill); item.append(caption,track); host.append(item);
    }
  }
  function line(host, labels, series) {
    host.replaceChildren();
    const legend = el("div",null,"legend");
    for (const [index,s] of series.entries()) legend.append(el("span",s.label,"series-"+index));
    const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 620 188");
    svg.setAttribute("role","img"); svg.setAttribute("aria-label",series.map(s=>s.label).join(" and ")+" by period");
    function shape(tag,attrs,content) {
      const node=document.createElementNS(svg.namespaceURI,tag);
      for (const [k,v] of Object.entries(attrs)) node.setAttribute(k,v);
      if (content != null) node.textContent=content;
      svg.append(node); return node;
    }
    const max=Math.max(1,...series.flatMap(s=>s.values.filter(v=>v!=null)));
    const x=i=>labels.length===1?320:52+i*540/(labels.length-1), y=v=>150-v*124/max;
    for(let i=0;i<=3;i++){
      const v=max*i/3;
      shape("line",{x1:50,x2:597,y1:y(v),y2:y(v),class:"gridline"});
      shape("text",{x:43,y:y(v)+4,"text-anchor":"end"},number.format(Math.round(v)));
    }
    labels.forEach((l,i)=>shape("text",{x:x(i),y:177,"text-anchor":"middle"},l));
    series.forEach((s,j)=>{
      const points=s.values.flatMap((v,i)=>v==null?[]:[[x(i),y(v),i,v]]);
      if (!points.length) return;
      const path=points.map(([a,b],i)=>(i?"L":"M")+a+" "+b).join(" ");
      if (!j) shape("path",{d:path+" L"+points.at(-1)[0]+" 150 H"+points[0][0]+" Z",class:"area"});
      shape("path",{d:path,class:"plot series-"+j});
      points.forEach(([a,b,i,v])=>{
        const p=shape("circle",{cx:a,cy:b,r:3.8,class:"point series-"+j});
        const title=document.createElementNS(svg.namespaceURI,"title");title.textContent=labels[i]+" · "+s.label+" · "+number.format(v);p.append(title);
      });
    });
    const details=el("details");details.append(el("summary","Chart data"));
    const list=el("ul");
    labels.forEach((label,i)=>list.append(el("li",label+" · "+series.map(s=>s.label+" "+(s.values[i]==null?"pending":number.format(s.values[i]))).join(" · "))));
    details.append(list);host.append(legend,svg,details);
  }
  function table(host, headings, rows) {
    const table=el("table"), head=table.createTHead().insertRow(), body=table.createTBody();
    headings.forEach(h=>head.append(el("th",h)));
    rows.forEach(values=>{const row=body.insertRow();values.forEach(value=>{
      const cell=row.insertCell();if(value instanceof Node) cell.append(value);else cell.textContent=value;
    });});
    host.replaceChildren(table);
  }
  return {number,money,fmtDate,shift,el,bars,line,table};
})();

function metricCards(host, entries) {
  host.replaceChildren(...entries.map(([label,value,note])=>{
    const card=charts.el("div",null,"metric");
    card.append(charts.el("span",label),charts.el("strong",value),charts.el("small",note));
    return card;
  }));
}
