const $ = id => document.getElementById(id);
function node(tag,text,cls){const n=document.createElement(tag);n.textContent=text;if(cls)n.className=cls;return n}
async function get(path){const r=await fetch(path);if(!r.ok)throw Error("Unavailable");return r.json()}
function number(v){return v===undefined||v===null||!Number.isFinite(Number(v))?"Unknown":Number(v).toLocaleString(undefined,{maximumFractionDigits:2})}
function value(rows,kind){return rows?.find(r=>!kind||r.metric.kind===kind)?.value?.[1]}
function metric(name,val,detail=""){const div=node("div","","metric");div.append(node("small",name),node("strong",val),node("small",detail));return div}
function rows(id,data){const el=$(id);el.replaceChildren();if(!data?.length){el.append(node("p","No observations yet"));return}for(const r of data){const label=Object.entries(r.metric).filter(([k])=>!["__name__","job","instance"].includes(k)).map(([,v])=>v).join(" / ");const line=node("div","","row");line.append(node("span",label||"Total"),node("strong",number(r.value[1])));el.append(line)}}
let busy=false;
async function refresh(){if(busy)return;busy=true;try{
 const m=await get("/api/metrics");const updated=Number(value(m.quotaAge,"requests_remaining"));const health=value(m.health);$("status").textContent=health===undefined?"No scrape data yet":Number(health)===1?"API exporter reachable":"API exporter unavailable";
 const age=updated>0?Math.max(0,Math.floor(Date.now()/1000-updated))+"s since last provider response":"No quota observation";
 $("cards").replaceChildren(metric("API exporter",health===undefined?"Unknown":Number(health)===1?"Online":"Offline"),metric("Search readiness",value(m.ready)===undefined?"Unknown":Number(value(m.ready))===1?"Ready":"Not ready"),metric("HTTP requests",number(value(m.requests)),"Since process start"),metric("Daily requests remaining",number(value(m.quota,"requests_remaining")),age),metric("Minute tokens remaining",number(value(m.quota,"tokens_remaining")),"Last provider-reported value"),metric("Token reset (seconds)",number(value(m.quota,"token_reset_seconds")),"At last observation"));
 for(const id of ["outcomes","failures","stages","llm","tokens"])rows(id,m[id]);
 }catch{$("status").textContent="Telemetry service unavailable"}finally{busy=false}}
let eventBusy=false;
async function loadEvents(){if(eventBusy)return;eventBusy=true;try{const id=$("requestId").value.trim();const events=await get("/api/events?id="+encodeURIComponent(id));const el=$("events");el.replaceChildren();if(!events.length)el.append(node("p","No matching events in the last 24 hours"));for(const e of events){const d=document.createElement("details");d.append(node("summary",[e.time,e.event,e.stage,e.reason,e.request_id?.slice(0,8)].filter(Boolean).join(" · ")),node("pre",JSON.stringify(e,null,2)));if(e.request_id){const b=node("button","Inspect this request");b.addEventListener("click",()=>{$("requestId").value=e.request_id;loadEvents()});d.append(b)}el.append(d)}}catch{$("events").replaceChildren(node("p","Logs unavailable or invalid request ID","error"))}finally{eventBusy=false}}
$("filter").addEventListener("submit",e=>{e.preventDefault();loadEvents()});$("clear").addEventListener("click",()=>{$("requestId").value="";loadEvents()});refresh();loadEvents();setInterval(refresh,5000);
