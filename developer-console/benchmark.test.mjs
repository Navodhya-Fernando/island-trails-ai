import { test } from "node:test";
import assert from "node:assert/strict";
import { parseCsv, buildPlan, assess, questions } from "./benchmark.mjs";
test("CSV handles quoted commas and escaped quotes",()=>assert.deepEqual(parseCsv('a,b\n1,"x,y ""z"""\n'),[{a:"1",b:'x,y "z"'}]));
test("follow-up includes parent",async()=>{const q=await questions();assert.deepEqual(buildPlan(q,["Q18"]).map(x=>x.qid),["Q08","Q18"])});
test("citation-only and partial multi-hop fail",()=>{const q={expected_place_ids:"CEN-05|NCP-01",type:"multi_hop"};assert.equal(assess(q,{answer:"[1]",sources:[{n:1,chunk_id:"CEN-05-wiki-1"}]}).check,"fail");assert.equal(assess(q,{answer:"Sigiriya [1].",sources:[{n:1,chunk_id:"CEN-05-wiki-1"}]}).check,"fail")});
test("expected refusal and fallback are distinguished",()=>{assert.equal(assess({type:"unanswerable"},{refused:true,sources:[]}).check,"pass");assert.equal(assess({type:"normal",expected_place_ids:"CEN-05"},{answer:"Sigiriya [1].",sources:[{n:1,chunk_id:"CEN-05-wiki-1"}],tool_calls:[{name:"extractive_backup"}]}).fallback,true)});
