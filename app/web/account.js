const form = document.getElementById("auth-form");
const invite = location.pathname==="/accept-invitation";
const denied = location.pathname === "/access-denied";
const localDemo = document.body.dataset.localDemo === "1";
const button = document.getElementById("submit");
const statusText = document.getElementById("feedback");
const token = new URLSearchParams(location.hash.slice(1)).get("token");
const next = companyRun.savedPage();
if(localDemo) {
  document.getElementById("title").textContent = "Demo workspace";
  document.getElementById("intro").textContent = "Choose a demo email and enter any nonempty password. Your role determines which workspace pages open.";
  const identity = document.getElementById("demo-identity");
  const aliases = [...document.getElementById("demo-emails").options].map(option => option.value);
  const names = {admin:"Demo administrator", owner:"Workspace owner", viewer:"Viewer", analyst:"Analyst",
    cx:"Customer service", shipping:"Shipping", planning:"Weekly planning"};
  identity.add(new Option("Choose your demo account", ""));
  for (const email of aliases) {
    const [name, level] = email.split("@")[0].split(".");
    const label = (names[name] || name) + (level === "lead" ? " team lead" : "");
    identity.add(new Option(label + " · " + email, email));
  }
  const chooseAccount = () => {
    form.elements.email.value = identity.value;
  };
  identity.value = new URLSearchParams(location.search).get("mode") === "member" ? "" : "admin@olist.example";
  chooseAccount();
  identity.required = true;
  identity.onchange = chooseAccount;
  // Only the local demo offers aliases. Real accounts use the separate account sign-in.
  document.getElementById("demo-picker").hidden = false;
  document.getElementById("email-field").hidden = true;
  form.elements.email.required = false;
  form.elements.password.autocomplete = "off";
  form.elements.password.removeAttribute("maxlength");
  document.getElementById("help").hidden = true;
  const link = document.getElementById("return");
  const memberUrl = new URL(location.href);
  memberUrl.searchParams.set("mode", "account");
  link.href = memberUrl.href;
  link.textContent = "Sign in with a workspace account";
  link.hidden = false;
} else if(invite) {
  document.getElementById("title").textContent = "Accept invitation";
  document.getElementById("intro").textContent = "New here? Choose a password of at least 12 characters. Existing members use their current password.";
  document.getElementById("email-field").hidden = true;
  form.elements.email.disabled = true;
  form.elements.password.autocomplete="new-password";
  button.textContent = "Join workspace";
  button.disabled=true;
  if(!token) statusText.textContent="Open the complete invitation link from your administrator.";
  else companyRun.api("/access/invitations/preview","POST",{token}).then(data=>{
    document.getElementById("title").textContent="Join "+data.workspace;
    document.getElementById("intro").textContent="Invitation for "+data.email+" · "+data.role.replace("_"," ")+
      (data.department?" · "+data.department:"")+". "+(data.existing_account?"Enter your current password.":"Choose a password with at least 12 characters.");
    form.elements.password.autocomplete=data.existing_account?"current-password":"new-password";
    form.elements.password.minLength=data.existing_account?1:12;button.disabled=false;
  }).catch(error=>{statusText.textContent=error.message;});
} else if(denied){
  document.getElementById("help").hidden=true;
  document.getElementById("title").textContent="Access denied";
  document.getElementById("intro").textContent="Your role does not include this page.";
  const link=document.getElementById("return");link.hidden=false;link.href="/workspaces";link.textContent="Choose workspace";
}
document.title = document.getElementById("title").textContent + " · Olist";
const passwordInput = form.elements.password;
const showPassword = document.getElementById("show-password");
showPassword.onclick = () => {
  const show = passwordInput.type === "password";
  passwordInput.type = show ? "text" : "password";
  showPassword.textContent = show ? "Hide" : "Show";
  showPassword.setAttribute("aria-label", show ? "Hide password" : "Show password");
};
form.addEventListener("input", () => {
  if (!button.disabled) statusText.textContent = "";
});
form.onsubmit=async event=>{
  event.preventDefault();
  if (button.disabled) return;
  const label = button.textContent;
  button.disabled = true;
  button.textContent = invite ? "Joining workspace…" : "Signing in…";
  form.setAttribute("aria-busy", "true");
  statusText.textContent = "";
  try{
    const password=form.elements.password.value;
    let result;
    const email = form.elements.email.value.trim().toLowerCase();
    const demoEmail = localDemo && Array.from(document.getElementById("demo-emails").options).some(option => option.value === email);
    if(demoEmail) result = await companyRun.api("/access/local-demo", "POST", {email});
    else if(invite) result = await companyRun.api("/access/invitations/accept","POST",{token,password});
    else result = await companyRun.api("/access/login","POST",{email:form.elements.email.value,password});
    const picker = "/workspaces?next=" + encodeURIComponent(next);
    if (result.choose_workspace) return location.replace(picker);
    if (!invite && next === "/") return location.replace(result.home || "/");
    // Verify the active membership before following an invitation or saved page.
    // If the lookup fails, the picker can retry without resubmitting the credentials.
    let target = picker;
    try {
      const session = await companyRun.api("/access/me");
      const member = session.workspaces.find(w => w.id === session.workspace_id);
      if (member) target = companyRun.memberDestination(next, member);
    } catch { /* Continue with the authenticated workspace picker. */ }
    location.replace(target);
  } catch (error) {
    statusText.textContent = error instanceof TypeError ? "Could not connect. Check your connection and try again." : error.message;
    button.disabled = false;
    button.textContent = label;
    form.removeAttribute("aria-busy");
    statusText.focus();
  }
};

if (!invite && !denied) button.disabled = false;
form.hidden = denied;
document.getElementById("entry-loading").hidden = true;
