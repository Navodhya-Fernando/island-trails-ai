import { readFile, mkdir, writeFile, rename, readdir } from "node:fs/promises";
import { randomUUID } from "node:crypto";

const root = new URL("../logs/benchmarks/", import.meta.url);
const suite = new URL("../eval/questions.csv", import.meta.url);
const parents = { Q18:"Q08", Q19:"Q14", Q21:"Q20" };
export function parseCsv(text) {
  const rows=[]; let row=[], field="", quoted=false;
  for(let i=0;i<text.length;i++){
    const c=text[i];
    if(c==='"'){if(quoted&&text[i+1]==='"'){field+='"';i++}else quoted=!quoted}
    else if(c===","&&!quoted){row.push(field);field=""}
    else if(c==="\n"&&!quoted){row.push(field.replace(/\r$/,""));rows.push(row);row=[];field=""}
    else field+=c;
  }
  if(quoted)throw Error("Invalid CSV");
  if(field||row.length){row.push(field.replace(/\r$/,""));rows.push(row)}
  const keys=rows.shift();
  return rows.filter(r=>r.length===keys.length).map(r=>Object.fromEntries(keys.map((k,i)=>[k,r[i]])));
}
export async function questions(){return parseCsv(await readFile(suite,"utf8"))}
export function buildPlan(all, ids){
  const selected=new Set(ids), byId=new Map(all.map(q=>[q.qid,q]));
  if(!ids.length||ids.some(id=>!byId.has(id)))throw Error("Invalid question selection");
  for(const id of ids)if(parents[id])selected.add(parents[id]);
  return all.filter(q=>selected.has(q.qid));
}
export function assess(q,body){
  const sources=Array.isArray(body.sources)?body.sources:[];
  const expected=(q.expected_place_ids||"").split("|").filter(Boolean);
  const urls=(q.expected_source_urls||"").split("|").filter(Boolean);
  const cited=[...String(body.answer||"").matchAll(/\[(\d+)\]/g)].map(m=>Number(m[1]));
  const valid=Boolean(cited.length)&&cited.every(n=>sources.some(s=>s.n===n));
  const hasText=/\p{L}/u.test(String(body.answer||"").replace(/\[\d+\]/g,""));
  const coverage=expected.length?expected.filter(id=>sources.some(s=>s.chunk_id?.startsWith(id+"-"))).length/expected.length:null;
  const urlMatches=urls.filter(url=>sources.some(s=>s.source_url===url)).length;
  const fallback=body.tool_calls?.some(t=>t.name==="extractive_backup")||false;
  const pass=q.type==="unanswerable"?body.refused===true&&sources.length===0:
    !body.refused&&valid&&hasText&&(coverage===null||coverage===1);
  return {check:pass?"pass":"fail",coverage,urlMatches,citationsValid:valid,fallback,refused:!!body.refused};
}
let active=null;
async function save(run){
  await mkdir(root,{recursive:true,mode:0o700});
  const file=new URL(run.id+".json",root),tmp=new URL(run.id+".tmp",root);
  await writeFile(tmp,JSON.stringify(run,null,2),{mode:0o600});await rename(tmp,file);
}
export async function listRuns(){
  try{const names=(await readdir(root)).filter(n=>/^[a-f0-9-]{36}\.json$/.test(n));const runs=await Promise.all(names.map(async n=>JSON.parse(await readFile(new URL(n,root),"utf8"))));return runs.sort((a,b)=>b.started.localeCompare(a.started)).slice(0,30).map(r=>({...r,results:undefined,completed:r.results.length}));}catch(e){if(e.code==="ENOENT")return [];throw e}
}
export async function getRun(id){if(!/^[a-f0-9-]{36}$/.test(id))throw Error("Invalid run ID");if(active?.id===id)return active;const r=JSON.parse(await readFile(new URL(id+".json",root),"utf8"));if(r.status==="running")r.status="interrupted";return r}
export function stopRun(id){if(active?.id!==id)return false;active.stopRequested=true;return true}
export async function startRun(ids,stopOnFallback=true){
  if(active)throw Error("Benchmark already running");
  const plan=buildPlan(await questions(),ids);
  if(active)throw Error("Benchmark already running");
  const run={id:randomUUID(),started:new Date().toISOString(),status:"running",total:plan.length,ids:plan.map(q=>q.qid),results:[],stopRequested:false,stopOnFallback};
  active=run;
  try{await save(run)}catch(e){active=null;throw e}
  void execute(run,plan).catch(async()=>{run.status="error";run.finished=new Date().toISOString();try{await save(run)}catch{}finally{active=null}});
  return run;
}
async function execute(run,plan){
  const histories=new Map();
  for(const q of plan){
    if(run.stopRequested){run.status="stopped";break}
    const history=parents[q.qid]?histories.get(parents[q.qid]):[];
    if(!history){run.results.push({qid:q.qid,question:q.question,check:"skipped",error:"Parent answer unavailable"});await save(run);continue}
    let item={qid:q.qid,question:q.question,province:q.province,type:q.type,expected:q.expected_place_ids};
    const started=performance.now();
    try{
      const res=await fetch("http://127.0.0.1:8010/ask",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({question:q.question,province:q.province,history}),signal:AbortSignal.timeout(120000)});
      item.requestId=res.headers.get("x-request-id");item.httpStatus=res.status;
      if(!res.ok)throw Error("API HTTP "+res.status);
      const body=await res.json();
      Object.assign(item,assess(q,body),{answer:body.answer,sources:body.sources,latencyMs:body.latency_ms});
      if(!body.refused)histories.set(q.qid,[...history,{role:"user",content:q.question},{role:"assistant",content:body.answer}]);
    }catch(e){item.check="error";item.error=e.name==="TimeoutError"?"API timeout":"API request failed"}
    item.wallMs=Math.round(performance.now()-started);
    run.results.push(item);await save(run);
    if(item.check==="error"||(run.stopOnFallback&&item.fallback)){run.status="stopped";break}
    if(run.stopRequested){run.status="stopped";break}
    if(run.results.length<plan.length)await new Promise(resolve=>setTimeout(resolve,1500));
  }
  if(run.status==="running")run.status=run.stopRequested?"stopped":"completed";
  run.finished=new Date().toISOString();await save(run);active=null;
}
