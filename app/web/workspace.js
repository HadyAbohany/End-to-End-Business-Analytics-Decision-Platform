const workspace = (() => {
  const reports = [
    ["Sales & customers", [
      ["/product-intelligence", "Product Intelligence"],
      ["/customer-retention", "Customer Retention"],
      ["/payments-installments", "Payments &amp; Installments"],
    ]],
    ["Sellers & regions", [
      ["/seller-scorecards", "Seller Scorecards"],
      ["/market-explorer", "Market Explorer"],
    ]],
  ];
  const teams = [
    ["/shipping", "Shipping"], ["/planning", "Weekly Planning"], ["/customer-service", "Customer Service"],
  ];
  const paths = {
    brand: "M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5",
    home: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    executive: "M3 3v18h19 M7 16v-4m5 4V6m5 10V9",
    shipping: "M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M7 4l10 5v4",
    planning: "M3 5h18v16H3z M3 10h18 M8 3v5m8-5v5 M7 17l3-3 3 2 4-4",
    "customer-service": "M21 12a8 8 0 0 1-8 7H9l-6 3 1.5-6A8 8 0 0 1 11 3h2a8 8 0 0 1 8 9Z M8 9h8m-8 4h5",
    operations: "M3 6h18v14H3z M8 6V3h8v3 M3 11q9 5 18 0 M10 12h4",
    account: "M3 21v-4h18v4M5 14V5l7-3 7 3v9 M9 7h1m4 0h1m-6 4h1m4 0h1",
    menu: "M3 5h18M3 12h18M3 19h18",
    close: "M5 5l14 14M19 5L5 19",
    models: "M2 12h4l3-8 5 16 3-8h5",
    docs: "M8 7l-5 5 5 5 M16 7l5 5-5 5 M14 4l-4 16",
  };
  function icon(name) {
    return '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"><path d="' + paths[name] + '"/></svg>';
  }
  document.addEventListener("DOMContentLoaded", () => {
    const header = document.getElementById("workspace-header");
    const {workspace: workspaceId, workspaceName, role, departmentPage} = document.body.dataset;
    const path = location.pathname;
    const entryPaths = ["/", "/executive", "/models", ...teams.map(([url]) => url), "/workspaces"];
    if (workspaceName && entryPaths.includes(path)) {
      const context = document.createElement("div");
      context.className = "workspace-context";
      const space = document.createElement("a");
      space.href = "/workspaces";
      space.textContent = workspaceName;
      const access = document.createElement("span");
      const roles = {admin:"Workspace admin", viewer:"Viewer", analyst:"Analyst", operator:"Operator", team_lead:"Team lead"};
      access.textContent = roles[role] || "Member";
      context.append(space, access);
      document.querySelector("main").prepend(context);
    }
    function link([url, title], iconName) {
      const current = path === url ? ' aria-current="page"' : '';
      return iconName
        ? `<a class="rail-item" href="${url}" aria-label="${title}"${current}>${icon(iconName)}<span>${title}</span></a>`
        : `<a href="${url}"${current}>${title}</a>`;
    }
    function group(title, items) {
      return `<div class="nav-section"><h3>${title}</h3>${items.map(item => link(item)).join("")}</div>`;
    }
    function disclosure(id, title, iconName, content, current) {
      return `<div class="nav-group" id="${id}-group">
        <button type="button" id="${id}-toggle" class="nav-trigger${current ? ' current-section' : ''}"
          aria-controls="${id}-menu" aria-label="${title}" aria-expanded="false">${icon(iconName)}<span>${title}</span></button>
        <div id="${id}-menu" class="nav-panel" inert><div class="nav-clip"><div class="nav-items">${content}</div></div></div></div>`;
    }

    const reportGroups = reports.map(([title, items]) => group(title, items)).join("");
    let primary = "";
    if (departmentPage) {
      primary = teams.filter(([url]) => url === departmentPage).map(item => link(item, departmentPage.slice(1))).join("");
    } else if (workspaceId) {
      const executive = ["/executive", "Executive Dashboard"];
      const categories = reports.map(([title, items]) => {
        const active = items.some(([url]) => url === path);
        return `<details class="report-category" name="report-category"${active ? " open" : ""}>
          <summary>${title}</summary>${items.map(item => link(item)).join("")}</details>`;
      }).join("");
      const analytics = link(executive) + categories;
      const reportActive = path === executive[0] || reports.some(([, items]) => items.some(([url]) => url === path));
      primary = link(["/", "Overview"], "home") + disclosure("analytics", "Analytics", "executive", analytics, reportActive)
        + disclosure("operations", "Operations", "operations", teams.map(item => link(item)).join(""), teams.some(([url]) => url === path));
    }

    const accountLinks = [["/workspaces", "Workspaces"]];
    if (role === "admin") accountLinks.push(["/members", "Members &amp; invitations"]);
    const tools = workspaceId && !departmentPage
      ? group("Technical tools", [["/models", "Model Performance"], ["/docs", "API guide"]]) : "";
    const account = `<strong id="workspace-label"></strong>${accountLinks.map(item => link(item)).join("")}${tools}
      <button type="button" id="logout">Sign out</button>`;
    const home = departmentPage || (workspaceId ? "/" : "/workspaces");
    const brand = `<a class="brand" href="${home}" aria-label="Olist home">${icon("brand")}<span>olist</span></a>`;
    header.innerHTML = `<div class="mobile-bar">${brand}<button type="button" id="menu" aria-expanded="false"
      aria-controls="workspace-sidebar">${icon("menu")}Menu</button></div>
      <div class="nav-scrim" hidden></div>
      <div id="workspace-sidebar">
        <div class="sidebar-brand">${brand}<button id="close-navigation" aria-label="Close navigation">${icon("close")}</button></div>
        <nav id="navigation" aria-label="Workspace">${primary}
          ${disclosure("account", "Workspace", "account", account, ["/models", "/members", "/workspaces"].includes(path))}
        </nav>
      </div>`;
    document.querySelector("#account-toggle span").textContent = workspaceName || "Workspace";
    document.getElementById("account-toggle").setAttribute("aria-label", workspaceName || "Workspace");
    document.getElementById("workspace-label").textContent = (role || "Account").replace("_", " ");
    const directory = document.getElementById("report-directory");
    if (directory) directory.innerHTML = reportGroups;
    document.querySelectorAll("[data-icon]").forEach(el => { el.innerHTML = icon(el.dataset.icon); });

    const menu = document.getElementById("menu");
    const sidebar = document.getElementById("workspace-sidebar");
    const closeButton = document.getElementById("close-navigation");
    const scrim = header.querySelector(".nav-scrim");
    const mobile = window.matchMedia("(max-width: 760px)");
    const triggers = [...sidebar.querySelectorAll(".nav-trigger")];
    const main = document.querySelector("main");
    const skip = document.querySelector(".skip");
    let selectedGroup = sidebar.querySelector(".current-section");
    let expanded = false;
    let keyboard = false;

    function render() {
      header.classList.toggle("nav-open", expanded);
      menu.setAttribute("aria-expanded", String(expanded));
      sidebar.inert = mobile.matches && !expanded;
      scrim.hidden = !(mobile.matches && expanded);
      main.inert = !scrim.hidden;
      if (skip) skip.inert = main.inert;
      document.body.classList.toggle("drawer-open", main.inert);
      for (const trigger of triggers) {
        const show = expanded && trigger === selectedGroup;
        trigger.setAttribute("aria-expanded", String(show));
        const panel = document.getElementById(trigger.getAttribute("aria-controls"));
        panel.inert = !show;
      }
    }
    function setExpanded(show) {
      expanded = show;
      render();
    }
    function dismiss() {
      const trigger = sidebar.querySelector(".nav-group:focus-within .nav-trigger");
      if (mobile.matches) menu.focus();
      else if (trigger) trigger.focus();
      setExpanded(false);
    }
    menu.onclick = () => {
      setExpanded(true);
      closeButton.focus();
    };
    closeButton.onclick = scrim.onclick = dismiss;
    for (const trigger of triggers) {
      trigger.onclick = () => {
        selectedGroup = expanded && selectedGroup === trigger ? null : trigger;
        setExpanded(true);
      };
    }

    // A pointer may leave after clicking a category. Only keyboard focus holds the rail open.
    document.addEventListener("pointerdown", () => { keyboard = false; }, true);
    document.addEventListener("keydown", event => {
      keyboard = true;
      if (event.key === "Escape" && expanded) {
        event.preventDefault();
        dismiss();
      }
      if (mobile.matches && expanded && event.key === "Tab") {
        const controls = [...sidebar.querySelectorAll("button, a[href], summary")].filter(el => !el.closest("[inert]") && el.getClientRects().length);
        const first = controls[0], last = controls[controls.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    });
    sidebar.addEventListener("pointerenter", event => {
      if (!mobile.matches && event.pointerType === "mouse") setExpanded(true);
    });
    sidebar.addEventListener("pointerleave", event => {
      if (!mobile.matches && event.pointerType === "mouse" && !(keyboard && sidebar.contains(document.activeElement))) dismiss();
    });
    sidebar.addEventListener("focusin", () => {
      if (!mobile.matches && keyboard) setExpanded(true);
    });
    sidebar.addEventListener("focusout", event => {
      if (!mobile.matches && !sidebar.contains(event.relatedTarget) && !sidebar.matches(":hover")) setExpanded(false);
    });
    document.addEventListener("pointerdown", event => {
      if (!mobile.matches && !sidebar.contains(event.target)) setExpanded(false);
    });
    mobile.addEventListener("change", () => {
      const inside = sidebar.contains(document.activeElement);
      setExpanded(false);
      if (inside && mobile.matches) menu.focus();
    });
    render();
    document.getElementById("logout").onclick = async () => {
      try { await companyRun.api("/access/logout", "POST"); location.replace("/sign-in"); }
      catch (error) { document.getElementById("workspace-label").textContent = error.message; }
    };
  });
  return {icon};
})();

window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });
