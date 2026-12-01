"use strict";
const $ = (s, root=document) => root.querySelector(s);
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function ref(label,url) {
  const a=el("a",label,"article-link");
  a.href=url; a.target="_blank"; a.rel="noopener noreferrer";
  return a;
}
async function api(url,options) {
  const response=await fetch(url,options);
  if (!response.ok) throw Error(response.status===404 ? "This story has expired." : "Request failed ("+response.status+").");
  return response.json();
}
const localTime=new Intl.DateTimeFormat("en-IN",{timeZone:"Asia/Kolkata",day:"numeric",month:"short",year:"numeric",hour:"numeric",minute:"2-digit",second:"2-digit",hour12:true});
function clock(iso) { return localTime.format(new Date(iso))+" IST"; }
const smallScreen=window.matchMedia("(max-width:760px)");
const filtersPanel=$("#filter-panel");
filtersPanel.open=!smallScreen.matches;
smallScreen.addEventListener("change",event=>{filtersPanel.open=!event.matches;});
const expandMenu=$(".mobile-menu");
expandMenu.onclick=()=>{
  const open=$("#site-nav").classList.toggle("expanded");
  expandMenu.setAttribute("aria-expanded",String(open));
};
const list=$("#stories"), feedback=$("#feed-feedback"), more=$("#more");
let revision=0, lastData="", pageSize=25, busy=false, searchTimer, backgroundTimer;
$("#filters").onsubmit=e=>{e.preventDefault();refresh(true);};
const navs={all:"Market news",India:"Indian news",Global:"Global impact"};
function region(){
  const route=location.hash.slice(1);
  return Object.hasOwn(navs,route)?route:"all";
}
function button(label,handler) {
  const b=el("button",label,"button"); b.type="button"; b.onclick=handler; return b;
}
async function showAssistant(card,item,b) {
  const box=$(".reader",card);
  if (!box.hidden) {box.hidden=true;b.setAttribute("aria-expanded","false");return;}
  box.hidden=false;b.setAttribute("aria-expanded","true");
  if (box.dataset.loaded) {box.querySelector("input")?.focus();return;}
  box.dataset.loaded="true";
  box.append(el("h3","Ask about this story"));
  const messages=el("div",undefined,"messages");
  messages.setAttribute("aria-live","polite");
  const form=el("form"), input=el("input"), submit=el("button","Ask","button primary");
  input.placeholder="Ask about the reported figures or decision"; input.maxLength=400;
  input.required=true;input.setAttribute("aria-label","Question about this story");
  form.append(input,submit); box.append(messages,form);
  async function ask(question) {
    input.disabled=submit.disabled=true;
    const exchange=el("div",undefined,"exchange");
    const label=el("strong",question),pending=el("p","Reading the cited release…","muted");
    exchange.append(label,pending); messages.append(exchange);
    try {
      const result=await api("/api/news/"+item.id+"/ask",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({question})});
      pending.textContent=result.mode;
      if(result.message) exchange.append(el("p",result.message));
      for (const part of result.parts) {
        const p=el("p",part.text+" ");p.append(ref(part.publisher,part.url));exchange.append(p);
      }
    } catch(error) {pending.textContent=error.message;}
    finally {input.disabled=submit.disabled=false;}
  }
  form.onsubmit=e=>{e.preventDefault();const q=input.value.trim();if(q){input.value="";ask(q);}};
  await ask("Summarize what changed.");
}
function cardFor(item) {
  const card=el("article",undefined,"story-card");
  card.dataset.id=item.id;
  const meta=el("div",undefined,"story-meta");
  meta.append(el("span",item.publisher),el("time",clock(item.published_at)));
  $("time",meta).dateTime=item.published_at;
  $("time",meta).title="Publisher timestamp: "+item.publisher_time;
  const h=el("h2",item.title);
  if(item.priority) {
    const star=el("span","★","star");star.title=item.reason;star.setAttribute("aria-label","Priority");
    h.prepend(star);
  }
  card.append(meta,h,el("p",item.summary));
  if(item.impact) {
    const p=el("p",undefined,"impact");p.append(el("strong","Possible Indian-market impact. "),document.createTextNode(item.impact));card.append(p);
  }
  if(item.reason) {
    const p=el("p",undefined,"priority-note");
    p.append(item.rank_url ? ref(item.reason,item.rank_url) : document.createTextNode(item.reason));card.append(p);
  }
  const actions=el("div",undefined,"actions"),reader=el("div",undefined,"reader");
  reader.hidden=true;
  const askButton=button("Summarize / ask",()=>showAssistant(card,item,askButton));askButton.setAttribute("aria-expanded","false");
  const details=el("details",undefined,"source-details"),summary=el("summary","Sources");
  details.append(summary);
  details.ontoggle=async()=>{
    if(!details.open || details.dataset.ready)return;
    details.dataset.ready="1";
    const ul=el("ul");details.append(ul);
    try {
      const result=await api("/api/news/"+item.id+"/sources");
      for(const src of result.items){
        const li=el("li");li.append(ref(src.publisher,src.url),document.createTextNode(" · "+(src.role==="primary"?"Primary publication":"Related reporting")+" · "+clock(src.published_at)));ul.append(li);
      }
    } catch(error){ul.remove();details.dataset.ready="";summary.textContent="Sources · "+error.message;}
  };
  actions.append(ref("Read original ↗",item.url),askButton);
  card.append(actions,details,reader);return card;
}
function query() {
  const params=new URLSearchParams({region:region(),index:$("#index").value,window:$("#window").value,
    q:$("#search").value.trim(),priority:$("#priority").checked,limit:Math.min(80,pageSize)});
  if($("#date").value)params.set("day",$("#date").value);
  return params;
}
async function refresh(reset=false) {
  if (reset){pageSize=25;lastData="";list.replaceChildren();more.hidden=true;}
  const seq=++revision, params=query(), filterKey=params.toString();busy=true;
  $("#refresh").disabled=true;
  if(reset)feedback.textContent="Loading stories…";
  try {
    let result=await api("/api/news?"+params), items=result.items;
    while(result.more && items.length<pageSize) {
      params.set("offset",items.length);params.set("limit",Math.min(80,pageSize-items.length));
      result=await api("/api/news?"+params);items=items.concat(result.items);
    }
    if(seq!==revision)return;
    const key=filterKey+JSON.stringify(items);
    if(key!==lastData){
      const old=new Map([...list.children].map(n=>[n.dataset.id,n]));
      const cards=items.map(item=>{
        const tag=JSON.stringify(item),existing=old.get(item.id);
        if(existing?.dataset.version===tag)return existing;
        const n=cardFor(item);n.dataset.version=tag;return n;
      });
      list.replaceChildren(...cards);lastData=key;
    }
    more.hidden=!result.more;
    feedback.textContent=items.length ? items.length+" "+(items.length===1?"story":"stories")+" shown" :
      "No primary-source stories match this view. Check collection status or change the filters.";
  } catch(error) {
    if(seq!==revision)return;feedback.textContent="Feed unavailable. "+error.message;
  } finally {if(seq===revision){busy=false;$("#refresh").disabled=false;}}
}
async function status(){
  try{
    const s=await api("/api/status");
    const activity=s.weekend?"Weekend · Friday’s releases retained":({waiting:"Waiting for collector",running:"Collector running",delayed:"Collector delayed"}[s.worker]);
    $("#worker").textContent=activity;
    $("#checked").textContent=s.last_check?"Last source check "+clock(s.last_check*1000):"Awaiting the first source check";
    $("#coverage").textContent=s.books+" workbooks · "+s.registered_links.toLocaleString("en-IN")+" unique links · "+s.sources+" collection targets";
    $("#reach").textContent=s.reached+" targets reached since setup · "+s.errors+" currently reporting errors";
    const issues=$("#issues");issues.replaceChildren();
    for(const src of s.issues){
      const row=el("li");row.append(ref(src.label,src.url),document.createTextNode(" · "+src.status));
      issues.append(row);
    }
  }catch{$("#worker").textContent="Collection status unavailable";}
}
function navigate(){
  const key=region();
  $("#heading").textContent=navs[key];
  $("#intro").textContent={all:"Indian market releases and global developments with an Indian-market impact.",India:"Original Indian releases, regulatory decisions and exchange filings.",Global:"International releases with an identifiable effect on Indian markets."}[key];
  for(const a of $("#site-nav").querySelectorAll("a")) {
    if(a.hash==="#"+key)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");
  }
  $("#site-nav").classList.remove("expanded");expandMenu.setAttribute("aria-expanded","false");refresh(true);
}
for(const id of ["index","window","priority","date"])$("#"+id).onchange=()=>refresh(true);
$("#search").oninput=()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>refresh(true),220);};
$("#clear").onclick=()=>{$("#filters").reset();refresh(true);};
$("#refresh").onclick=()=>{refresh();status();};
more.onclick=()=>{pageSize+=25;refresh();};
window.addEventListener("hashchange",navigate);
function schedule(){clearInterval(backgroundTimer);if(!document.hidden)backgroundTimer=setInterval(()=>{if(!busy){refresh();status();}},60000);}
document.addEventListener("visibilitychange",()=>{schedule();if(!document.hidden){refresh();status();}});
navigate();status();schedule();

