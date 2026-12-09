const workspace = (() => {
  const pages = [
    ["home", "/", "Overview"], ["executive", "/executive", "Executive dashboard"],
    ["shipping", "/shipping", "Shipping"], ["planning", "/planning", "Weekly planning"],
    ["customer-service", "/customer-service", "Customer service"], ["models", "/models", "Models"],
  ];
  const paths = {
    brand: "M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5",
    home: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    executive: "M3 3v18h19 M7 16v-4m5 4V6m5 10V9",
    shipping: "M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M7 4l10 5v4",
    planning: "M3 5h18v16H3z M3 10h18 M8 3v5m8-5v5 M7 17l3-3 3 2 4-4",
    "customer-service": "M21 12a8 8 0 0 1-8 7H9l-6 3 1.5-6A8 8 0 0 1 11 3h2a8 8 0 0 1 8 9Z M8 9h8m-8 4h5",
    models: "M2 12h4l3-8 5 16 3-8h5",
    docs: "M8 7l-5 5 5 5 M16 7l5 5-5 5 M14 4l-4 16",
  };
  function icon(name) {
    return '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"><path d="' + paths[name] + '"/></svg>';
  }
  document.addEventListener("DOMContentLoaded", () => {
    const screen = document.body.dataset.screen;
    const department = document.body.dataset.department;
    const teams = {shipping:"shipping", planning:"planning", "customer-service":"cx"};
    const nav = pages.filter(([id])=>!department || !teams[id] || teams[id]===department).map(([id, url, title]) =>
      '<a href="'+url+'" '+(id === screen ? 'aria-current="page"' : '')+'>'+title+'</a>').join("");
    document.getElementById("workspace-header").innerHTML =
      '<a class="brand" href="/" aria-label="Olist overview">'+icon("brand")+'olist</a>'+
      '<button id="menu" aria-expanded="false" aria-controls="navigation">Menu</button>'+
      '<nav aria-label="Workspace" id="navigation">'+nav+
      '<div class="account-nav"><button id="account-toggle" aria-expanded="false" aria-controls="account-menu">Workspace</button>'+
      '<div id="account-menu" hidden><strong id="workspace-label"></strong><a href="/workspaces">Workspaces</a>'+
      (document.body.dataset.role==="admin"?'<a href="/members">Members &amp; invitations</a>':'')+
      '<a href="/docs">API guide</a><button id="logout">Sign out</button></div></div></nav>';
    const account = document.getElementById("account-toggle");
    const panel = document.getElementById("account-menu");
    account.textContent = (document.body.dataset.workspaceName || "Account")+" ▾";
    document.getElementById("workspace-label").textContent = (document.body.dataset.role || "Account").replace("_"," ");
    function setAccount(open) { panel.hidden=!open; account.setAttribute("aria-expanded",String(open)); }
    account.onclick=()=>setAccount(panel.hidden);
    document.addEventListener("click",event=>{if(!event.target.closest(".account-nav"))setAccount(false);});
    document.addEventListener("keydown",event=>{if(event.key==="Escape" && !panel.hidden){setAccount(false);account.focus();}});
    document.getElementById("logout").onclick=async()=>{
      try {await companyRun.api("/access/logout","POST");location.replace("/sign-in");}
      catch(error){document.getElementById("workspace-label").textContent=error.message;}
    };
    const menu = document.getElementById("menu");
    menu.onclick = () => menu.setAttribute("aria-expanded", String(menu.getAttribute("aria-expanded") !== "true"));
    document.addEventListener("keydown", e => {
      if (e.key === "Escape" && menu.getAttribute("aria-expanded") === "true") { menu.click(); menu.focus(); }
    });
    document.querySelectorAll("[data-icon]").forEach(el => el.innerHTML = icon(el.dataset.icon));
  });
  return {icon};
})();

window.addEventListener("pageshow",event=>{if(event.persisted)location.reload();});
