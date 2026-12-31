import { test } from "node:test";
import assert from "node:assert/strict";
import { predictionSelection,predictionMetrics } from "./predictionSummary.ts";

function entry({id,date="2026-12-29",model="candidate / champion",timing="schedule_only",result="correct",home_score=110,away_score=100,probability=.7,margin=6}){
  return {timing,result,record:{game_id:id,date,model_version:model,home:{abbreviation:"H"},away:{abbreviation:"A"},home_score,away_score,forecast:{home_win_probability:probability,home_margin:margin}}};
}
test("selected range uses exact filtered game identities, never substitutes latest date",()=>{
  const records=[entry({id:"1"}),entry({id:"2",date:"2026-12-30",timing:"pending",result:null}),entry({id:"3",date:"2026-12-31"})];
  assert.equal(predictionSelection(records,["1","2"]).records.length,2);
  assert.deepEqual(predictionSelection(records,["2"]).records,[records[1]]);
  assert.equal(predictionSelection(records,[]).records.length,0);
});
test("daily results keep models and timing evidence separate and exclude unscored predictions",()=>{
  const records=[entry({id:"1"}),entry({id:"2",result:"incorrect",probability:.2,margin:12}),
    entry({id:"3",timing:"actual_verified",margin:10}),
    entry({id:"4",timing:"pending",result:null}),
    entry({id:"5",timing:"excluded",result:null}),
    entry({id:"6",model:"candidate / challenger",margin:99})];
  const d=predictionSelection(records,records.map(e=>e.record.game_id));
  assert.equal(d.defaultModel,"candidate / champion");
  const m=predictionMetrics(d.records,d.defaultModel);
  assert.equal(m.recorded,5);assert.equal(m.unscored,2);assert.equal(m.rows.length,2);
  const schedule=m.rows.find(r=>r.group==="schedule_only");
  assert.equal(schedule.classified,2);assert.equal(schedule.correct,1);assert.equal(schedule.incorrect,1);
  assert.equal(schedule.accuracy,.5);assert.equal(schedule.mae,3);
  assert.equal(m.rows.find(r=>r.group==="actual_verified").mae,0);
  assert.equal(predictionMetrics(d.records,"candidate / challenger").rows[0].mae,89);
  assert.deepEqual(predictionMetrics([records[3]],d.defaultModel).rows,[]);
});
