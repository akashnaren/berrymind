"use strict";(()=>{
// BerryMind public Status pill (from PR #143 web/src/ui/status.ts). Standalone; does not touch mesh.js or rack.js.
const $=(id)=>document.getElementById(id);
const el=(t,c,x)=>{const n=document.createElement(t);if(c)n.className=c;if(x!=null)n.textContent=x;return n;};
const layer=$("statusLayer"),btn=$("statusLink"),body=$("statusBody");
if(!layer||!btn||!body)return;
let lastFocus=null,req=0;
const isOpen=()=>layer.classList.contains("open");
function open(){lastFocus=document.activeElement instanceof HTMLElement?document.activeElement:btn;layer.hidden=false;layer.classList.add("open");layer.setAttribute("aria-hidden","false");btn.setAttribute("aria-expanded","true");$("statusClose")?.focus();load();}
function close(){layer.classList.remove("open");layer.hidden=true;layer.setAttribute("aria-hidden","true");btn.setAttribute("aria-expanded","false");(lastFocus&&document.contains(lastFocus)?lastFocus:btn).focus();}
const na=()=>body.replaceChildren(el("p","status-note","Status is not available right now."));
function load(){const mine=++req;body.replaceChildren(el("p","status-note","Checking status\u2026"));
  fetch("/status.json",{method:"GET",cache:"no-store"}).then(r=>{if(!r.ok)throw new Error("status");return r.json();})
  .then(d=>{if(mine===req&&isOpen())paint(d);}).catch(()=>{if(mine===req&&isOpen())na();});}
function when(iso){if(!iso)return"not recorded";const d=new Date(iso);if(Number.isNaN(d.getTime()))return"not recorded";
  return new Intl.DateTimeFormat("en-US",{timeZone:"America/Los_Angeles",month:"short",day:"numeric",hour:"numeric",minute:"2-digit",timeZoneName:"short"}).format(d);}
const flag=(v,y,n)=>v===true?y:v===false?n:"Unknown";
const cls=(v)=>v===true?"up":v===false?"down":"unknown";
const num=(v)=>typeof v==="number"&&Number.isFinite(v);
function block(k,v){const b=el("div");b.append(el("span","status-k",k),el("p","status-v",v));return b;}
function paint(d){if(!d||typeof d!=="object")return na();
  const out=[];
  const r=d.rest&&typeof d.rest==="object"?d.rest:{};
  const s=typeof r.start==="string"?r.start:"",e=typeof r.end==="string"?r.end:"";
  out.push(block("Latest rest",r.source!=="recorded"||!s?"No rest has been recorded yet.":e?"Started "+when(s)+". Ended "+when(e)+".":"Started "+when(s)+". Wake time is not recorded yet."));
  const ul=el("ul","status-boards");
  (Array.isArray(d.boards)?d.boards:[]).forEach(b=>{if(!b||typeof b!=="object"||typeof b.name!=="string"||!b.name)return;
    const li=el("li","status-board"),line=el("p","status-line");
    line.append(el("span","status-state "+cls(b.up),flag(b.up,"Up","Down")),document.createTextNode(" \u00b7 "),el("span","status-state "+cls(b.services_ok),"Services "+flag(b.services_ok,"up","down")));
    li.append(el("h3",null,b.name),line,el("p","status-facts",(num(b.temp_c)?b.temp_c.toFixed(1)+"\u00b0C":"Temperature unavailable")+" \u00b7 "+(num(b.disk_pct)?"Disk "+Math.round(b.disk_pct)+"%":"Disk unavailable")));
    if(typeof b.updated_at==="string"&&b.updated_at)li.append(el("p","status-when","Updated "+when(b.updated_at)));
    ul.append(li);});
  out.push(ul.childElementCount?ul:el("p","status-note","No board report yet."));
  if(typeof d.updated_at==="string"&&d.updated_at)out.push(el("p","status-foot","Last update "+when(d.updated_at)));
  body.replaceChildren(...out);}
btn.addEventListener("click",()=>isOpen()?close():open());
$("statusClose")?.addEventListener("click",close);
layer.addEventListener("click",ev=>{if(ev.target===ev.currentTarget)close();});
document.addEventListener("keydown",ev=>{if(ev.key==="Escape"&&isOpen()){ev.preventDefault();ev.stopImmediatePropagation();close();}},true);
layer.addEventListener("keydown",ev=>{if(ev.key!=="Tab")return;
  const f=[...layer.querySelectorAll("button, [href], input, select, textarea")].filter(n=>!n.hasAttribute("disabled")&&n.tabIndex!==-1);
  if(!f.length)return;const a=document.activeElement,first=f[0],last=f[f.length-1];
  if(ev.shiftKey&&(a===first||!layer.contains(a))){ev.preventDefault();last.focus();}else if(!ev.shiftKey&&a===last){ev.preventDefault();first.focus();}});
})();
