import { test } from "node:test";
import assert from "node:assert/strict";
import { dailyRows, winnerResult, marginError, accuracyTrend } from "./daily.ts";
test("daily accuracy, MOV means, absolute deviation and signed bias use matched denominators",()=>{
  const r={date:"2026-12-28",group:"candidate / schedule",home:"H",away:"A",home_score:110,away_score:100};
  const rows=dailyRows([
    {...r,id:"1",probability:.7,margin:4},
    {...r,id:"2",probability:.3,margin:14},
    {...r,id:"3",probability:null,margin:null},
    {...r,id:"4",home_score:90,away_score:100,probability:.5,margin:null},
    {...r,id:"5",group:"candidate / actual",probability:.8,margin:10},
    {...r,id:"6",date:"2026-12-27",probability:null,margin:null},
  ]);
  const a=rows.find(x=>x.group==="candidate / schedule"&&x.date===r.date);
  assert.equal(a.classified,3);assert.equal(a.correct,1);assert.equal(a.incorrect,2);
  assert.equal(a.accuracy,1/3); assert.equal(a.wrong,2/3);
  assert.equal(a.margins,2); assert.equal(a.predicted,9);assert.equal(a.actual,10);
  assert.equal(a.mae,5);assert.equal(a.bias,-1);
  assert.equal(rows.length,3);assert.equal(rows.find(x=>x.date==="2026-12-27").accuracy,null);
  assert.equal(winnerResult({...r,probability:.5,home_score:100,away_score:100}),null);
  assert.equal(marginError({...r,margin:Infinity}),null);
});

test("season cumulative and rolling accuracy weight individual games and use calendar days",()=>{
  const g={group:"replay",home:"H",away:"A",home_score:110,away_score:100,margin:7,predicted_total:215};
  const records=[
    ...[1,2,3,4].map(id=>({...g,id:String(id),date:"2026-10-20",probability:.7})),
    {...g,id:"5",date:"2026-10-21",probability:.2},
    {...g,id:"6",date:"2026-10-28",probability:.2},
    {...g,id:"7",date:"2026-11-20",probability:.7},
  ];
  const p=accuracyTrend(records);
  assert.equal(p[1].cumulative,80);
  assert.equal(p[2].rolling7.value,0);
  assert.equal(p[2].rolling7.n,1);
  assert.equal(p[3].rolling28.n,2);
  assert.equal(p[3].rolling28.value,50);
  const r=dailyRows(records.map(g=>({...g,date:"all"})))[0];
  assert.equal(r.totalMAE,5);
  assert.equal(r.mae,3);
});
