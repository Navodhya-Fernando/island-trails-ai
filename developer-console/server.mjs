import http from "node:http";
import { readFile } from "node:fs/promises";
import { timingSafeEqual } from "node:crypto";

const password = process.env.DEV_CONSOLE_PASSWORD;
if (!password) throw new Error("Set DEV_CONSOLE_PASSWORD before starting.");
const expected = Buffer.from("admin:" + password);
const html = await readFile(new URL("./index.html", import.meta.url));
const script = await readFile(new URL("./console.js", import.meta.url));
const css = await readFile(new URL("./style.css", import.meta.url));
const queries = {
  health: 'up{job="island-trails"}',
  ready: "island_search_ready",
  requests: "sum(island_http_requests_total)",
  outcomes: "sum by(outcome)(island_answer_outcomes_total)",
  failures: "sum by(reason)(island_failures_total)",
  quota: "island_groq_quota",
  quotaAge: "island_groq_quota_updated_seconds",
  tokens: "sum by(operation,kind)(island_llm_tokens_total)",
  llm: "sum by(operation,outcome)(island_llm_calls_total)",
  stages: "histogram_quantile(0.95,sum by(le,stage)(rate(island_stage_duration_seconds_bucket[5m])))",
};
async function getJson(url) {
  const res = await fetch(url, { signal: AbortSignal.timeout(4000) });
  if (!res.ok) throw new Error("Telemetry service unavailable");
  return res.json();
}
async function metrics() {
  const entries = await Promise.all(Object.entries(queries).map(async ([key, query]) => {
    try {
      const data = await getJson("http://127.0.0.1:9090/api/v1/query?query=" + encodeURIComponent(query));
      return [key, data.data.result];
    } catch { return [key, null]; }
  }));
  return Object.fromEntries(entries);
}
async function events(id) {
  if (id && !/^[0-9a-f]{32}$/.test(id)) throw new Error("Invalid request ID");
  const query = '{job="island-trails"} | json' + (id ? ' | request_id="' + id + '"' : "");
  const p = new URLSearchParams({ query, limit: "200", direction: "backward",
    start: String(BigInt(Date.now() - 86400000) * 1000000n) });
  const body = await getJson("http://127.0.0.1:3100/loki/api/v1/query_range?" + p);
  return body.data.result.flatMap(s => s.values).sort((a,b) => a[0] < b[0] ? 1 : -1)
    .map(v => { try { return JSON.parse(v[1]); } catch { return null; } }).filter(Boolean);
}
function send(res, status, type, body) {
  res.writeHead(status, {"Content-Type":type, "Cache-Control":"no-store",
    "X-Content-Type-Options":"nosniff", "Content-Security-Policy":"default-src 'self'; frame-ancestors 'none'"});
  res.end(body);
}
http.createServer(async (req,res) => {
  const header = req.headers.authorization || "";
  const actual = Buffer.from(header.startsWith("Basic ") ? header.slice(6) : "", "base64");
  if (actual.length !== expected.length || !timingSafeEqual(actual, expected)) {
    res.writeHead(401, {"WWW-Authenticate":'Basic realm="Island Trails Developers"', "Cache-Control":"no-store"});
    return res.end("Authentication required");
  }
  if (req.method !== "GET") return send(res,405,"text/plain","Method not allowed");
  const url = new URL(req.url,"http://127.0.0.1");
  try {
    if (url.pathname === "/") return send(res,200,"text/html; charset=utf-8",html);
    if (url.pathname === "/console.js") return send(res,200,"text/javascript",script);
    if (url.pathname === "/style.css") return send(res,200,"text/css",css);
    if (url.pathname === "/api/metrics") return send(res,200,"application/json",JSON.stringify(await metrics()));
    if (url.pathname === "/api/events") return send(res,200,"application/json",JSON.stringify(await events(url.searchParams.get("id"))));
    return send(res,404,"text/plain","Not found");
  } catch { return send(res,503,"application/json",JSON.stringify({error:"Telemetry unavailable"})); }
}).listen(3001,"127.0.0.1",()=>console.log("Developer console: http://127.0.0.1:3001"));
