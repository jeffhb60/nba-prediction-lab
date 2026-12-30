import { test } from "node:test";
import assert from "node:assert/strict";
import { predictionDay,predictionMetrics } from "./predictionSummary.ts";

function entry({id,date="2026-12-29",model="candidate / champion",timing="schedule_only",result="correct",home_score=110,away_score=100,probability=.7,margin=6}){
  return {timing,result,record:{game_id:id,date,model_version:model,home:{abbreviation:"H"},away:{abbreviation:"A"},home_score,away_score,forecast:{home_win_probability:probability,home_margin:margin}}};
}
test("range defaults to latest scored date, fixed date never substitutes another day",()=>{
  const records=[entry({id:"1"}),entry({id:"2",date:"2026-12-30",timing:"pending",result:null}),entry({id:"3",date:"2026-12-31"})];
  assert.equal(predictionDay(records,"next14","2026-12-30").date,"2026-12-29");
  assert.equal(predictionDay(records,"all","2026-12-30").date,"2026-12-29");
  assert.equal(predictionDay(records,"2026-12-30","2026-12-30").date,"2026-12-30");
  assert.equal(predictionDay(records,"2026-12-31","2026-12-30").records.length,0);
  assert.equal(predictionDay([],"next14","2026-12-30").date,"2026-12-30");
  assert.equal(predictionDay([records[1]],"next14","2026-12-30").date,"2026-12-30");
});
test("daily results keep models and timing evidence separate and exclude unscored predictions",()=>{
  const records=[entry({id:"1"}),entry({id:"2",result:"incorrect",probability:.2,margin:12}),
    entry({id:"3",timing:"actual_verified",margin:10}),
    entry({id:"4",timing:"pending",result:null}),
    entry({id:"5",timing:"excluded",result:null}),
    entry({id:"6",model:"candidate / challenger",margin:99})];
  const d=predictionDay(records,"next14","2026-12-30");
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
