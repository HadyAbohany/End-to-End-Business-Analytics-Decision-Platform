(() => {
  const api=companyRun.api, id=name=>document.getElementById(name);
  const roles={viewer:"Viewer",analyst:"Analyst",operator:"Operator",team_lead:"Team lead",admin:"Workspace admin"};
  const teams={shipping:"Shipping",cx:"Customer service",planning:"Weekly planning"};
  function element(tag,text){
    const node=document.createElement(tag);if(text!==undefined)node.textContent=text;return node;
  }
  function nextPage(){
    const value=new URLSearchParams(location.search).get("next");
    if(!value)return "/";
    const url=new URL(value,location.origin);
    return url.origin===location.origin && ["/","/product-intelligence","/customer-retention","/payments-installments","/seller-scorecards","/market-explorer","/planning","/shipping","/models","/executive","/members","/customer-service"].includes(url.pathname)
      ? url.pathname+url.search+url.hash : "/";
  }
  async function run(button,action){
    if(button)button.disabled=true;
    id("feedback").textContent="";
    try{await action();}catch(error){id("feedback").textContent=error.message;}
    finally{if(button)button.disabled=false;}
  }
  function action(label,fn){
    const b=element("button",label);b.type="button";b.onclick=()=>run(b,fn);return b;
  }
  function select(label,options,value){
    const control=element("select");control.setAttribute("aria-label",label);
    for(const [key,text] of Object.entries(options))control.add(new Option(text,key));
    control.value=value;return control;
  }
  function grantControls(parent,role="viewer",department="shipping",name="Invitation"){
    const group=element("div");group.className="grant-controls";
    const roleInput=select("Role for "+name,roles,role);
    const teamInput=select("Department for "+name,teams,department||"shipping");
    const roleLabel=element("label","Role"),teamLabel=element("label","Department");
    roleLabel.append(roleInput);teamLabel.append(teamInput);
    roleInput.onchange=()=>{teamLabel.hidden=!["operator","team_lead"].includes(roleInput.value);};
    roleInput.onchange();group.append(roleLabel,teamLabel);parent.append(group);
    return ()=>({role:roleInput.value,department:teamLabel.hidden?null:teamInput.value});
  }
  async function showSpaces(){
    const data=await api("/access/me");
    id("spaces").replaceChildren();
    for(const w of data.workspaces){
      const card=element("article");card.className="panel";
      card.append(element("h2",w.name),element("p",roles[w.role]+(w.department?" · "+teams[w.department]:"")),
        action("Open workspace",async()=>{await api("/access/workspaces/"+w.id+"/select","POST");location.replace(nextPage());}));
      id("spaces").append(card);
    }
    if(!data.workspaces.length)id("spaces").textContent="You have no active membership. Ask an administrator for an invitation.";
    const form=id("create-space");form.hidden=data.employee_demo || document.body.dataset.role!=="admin";
    form.onsubmit=event=>{event.preventDefault();run(form.querySelector("button"),async()=>{
      const w=await api("/access/workspaces","POST",{name:form.elements.name.value.trim()});
      await api("/access/workspaces/"+w.id+"/select","POST");location.replace("/members");
    });};
  }
  async function showMembers(){
    const data=await api("/access/members");id("members").replaceChildren();id("pending").replaceChildren();
    for(const user of data.members){
      const row=id("members").insertRow();row.insertCell().textContent=user.email;
      const value=grantControls(row.insertCell(),user.role,user.department,user.email);
      const actions=element("div");actions.className="member-actions";row.insertCell().append(actions);
      actions.append(action("Save",async()=>{
        await api("/access/members/"+user.id,"PUT",value());
        location.reload();
      }),action("Remove",async()=>{
        if(!confirm("Remove "+user.email+" from this workspace?"))return;
        await api("/access/members/"+user.id,"DELETE");location.reload();
      }));
    }
    for(const invitation of data.invitations){
      const row=element("div");row.append(element("strong",invitation.email),
        element("span",roles[invitation.role]+(invitation.department?" · "+teams[invitation.department]:"")),
        action("Revoke",async()=>{await api("/access/invitations/"+invitation.id,"DELETE");id("share").hidden=true;await showMembers();}));
      id("pending").append(row);
    }
    if(!data.invitations.length)id("pending").textContent="No pending invitations.";
  }
  if(id("spaces")){run(null,showSpaces);return;}
  const value=grantControls(id("invite-grant"));
  const form=id("invite");
  form.onsubmit=event=>{event.preventDefault();run(form.querySelector("button"),async()=>{
    id("share").hidden=true;
    const result=await api("/access/invitations","POST",{email:form.elements.email.value.trim(),...value()});
    id("invite-link").value=location.origin+"/accept-invitation#token="+result.token;
    id("share").hidden=false;id("invite-link").select();await showMembers();
  });};
  run(null,showMembers);
})();
