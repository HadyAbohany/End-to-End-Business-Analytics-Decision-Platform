const form = document.getElementById("auth-form");
const invite = location.pathname==="/accept-invitation";
const localDemo = document.body.dataset.localDemo === "1";
const button = document.getElementById("submit");
const statusText = document.getElementById("feedback");
const token = new URLSearchParams(location.hash.slice(1)).get("token");
let next = "/";
const destination = new URLSearchParams(location.search).get("next");
if(destination) {
  const url = new URL(destination,location.origin);
  if(url.origin===location.origin && ["/","/executive","/product-intelligence","/customer-retention","/payments-installments","/seller-scorecards","/market-explorer","/shipping","/customer-service","/planning","/models","/members","/workspaces"].includes(url.pathname))
    next=url.pathname+url.search+url.hash;
}
if(localDemo) {
  document.getElementById("title").textContent = "Sign in to the local demo";
  document.getElementById("intro").textContent = "Choose a demo email and enter any password to open its workspace.";
  form.elements.email.setAttribute("list", "demo-emails");
  if(new URLSearchParams(location.search).get("mode") !== "member") form.elements.email.value = "admin@olist.example";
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
} else if(location.pathname==="/access-denied"){
  form.hidden=true;document.getElementById("help").hidden=true;
  document.getElementById("title").textContent="Access denied";
  document.getElementById("intro").textContent="Your role does not include this page.";
  const link=document.getElementById("return");link.hidden=false;link.href="/workspaces";link.textContent="Choose workspace";
}
form.onsubmit=async event=>{
  event.preventDefault();button.disabled=true;statusText.textContent="";
  try{
    const password=form.elements.password.value;
    let result;
    const email = form.elements.email.value.trim().toLowerCase();
    const demoEmail = localDemo && Array.from(document.getElementById("demo-emails").options).some(option => option.value === email);
    if(demoEmail) result = await companyRun.api("/access/local-demo", "POST", {email});
    else if(invite) result = await companyRun.api("/access/invitations/accept","POST",{token,password});
    else result = await companyRun.api("/access/login","POST",{email:form.elements.email.value,password});
    if(result.department && ![result.home, "/workspaces"].includes(new URL(next,location.origin).pathname)) next = result.home;
    location.replace(result.choose_workspace?"/workspaces?next="+encodeURIComponent(next):(next==="/" && result.home ? result.home : next));
  }catch(error){statusText.textContent=error.message;button.disabled=false;}
};
