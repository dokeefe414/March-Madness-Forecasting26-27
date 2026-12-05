import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { buildHistoricalField, buildFieldFromSlots, simulateFullBracket, firstRoundUpsetCandidates, SEED_ORDER, REGIONS } from "../lib/fullBracket.ts";

function makeField(extra: number) {
  let id = 0;
  const regions = REGIONS.map((code) => ({
    code,
    slots: SEED_ORDER.map((seed, i) => ({
      region: code, seed,
      teams: Array.from({length: 1 + (id++ < extra ? 1 : 0)}, (_, j) => {
        const unique = code + "-" + seed + "-" + j;
        return {teamId: unique, name: unique, rating: 1500 + seed, projectedRating: 1500 + seed, region: code, seed};
      }),
    })),
  }));
  return buildFieldFromSlots(2027, regions);
}
for (const [extra, expected] of [[0,64],[1,65],[4,68],[12,76]]) {
  test("supports verified " + expected + "-team bracket structure", () => {
    const field = makeField(extra);
    assert.equal(field.entrants.length, expected);
    assert.equal(field.openingRoundGames, extra);
    const result = simulateFullBracket(field, 160, 42);
    assert.equal(result.length, expected);
    assert.ok(Math.abs(result.reduce((s,x) => s + x.champion, 0) - 1) < 1e-10);
    assert.ok(Math.abs(result.reduce((s,x) => s + x.final4, 0) - 4) < 1e-10);
    assert.ok(Math.abs(result.reduce((s,x) => s + x.titleGame, 0) - 2) < 1e-10);
    assert.ok(Math.abs(result.reduce((s,x) => s + x.round32, 0) - 32) < 1e-10);
    const a = simulateFullBracket(field, 200, 42);
    const b = simulateFullBracket(field, 200, 42);
    assert.deepEqual(a, b);
    assert.notDeepEqual(a, simulateFullBracket(field, 200, 17));
  });
}
test("rejects incomplete field and repeated team", () => {
  const field = makeField(12);
  field.regions[0].slots[0].teams = [];
  assert.throws(() => simulateFullBracket(field, 100), /Invalid slot/);
  const duplicate = makeField(0);
  duplicate.regions[0].slots[0].teams[0].teamId = duplicate.regions[1].slots[0].teams[0].teamId;
  assert.throws(() => simulateFullBracket(duplicate, 100), /Each team/);
});

test("every eligible historical 1985–2025 NCAA archive reconstructs without invented entrants", () => {
  const index = JSON.parse(readFileSync("data/history-index.json", "utf8"));
  let checked = 0;
  const counts = new Map();
  for (const entry of index.seasons) {
    const y = entry.season;
    if (y > 2025 || y === 2020 || !entry.tournamentGames) continue;
    const archive = JSON.parse(readFileSync("public/tournaments/" + y + ".json", "utf8"));
    const snapshot = JSON.parse(readFileSync("public/seasons/" + y + ".json", "utf8"));
    const field = buildHistoricalField(archive, snapshot.teams);
    assert.ok([64, 65, 68].includes(field.entrants.length), "unexpected real format for " + y);
    assert.equal(field.regions.length, 4);
    counts.set(field.entrants.length, (counts.get(field.entrants.length) || 0) + 1);
    checked++;
  }
  assert.equal(checked, 40, "Historical NCAA held tournaments from 1985–2025 excluding canceled 2020");
  assert.ok(counts.has(64), "Expected original-era tournament fields");
  assert.ok(counts.has(68), "Expected First Four-era fields");
});
test("partial 2026 main draw cannot be mistaken for complete tournament", () => {
  const archive = JSON.parse(readFileSync("public/tournaments/2026.json", "utf8"));
  const snapshot = JSON.parse(readFileSync("public/seasons/2026.json", "utf8"));
  assert.throws(() => buildHistoricalField(archive, snapshot.teams), /Partial tournament/);
});

test("rating sensitivity preserves original field and yields deterministic paired probabilities", () => {
  const field = makeField(0);
  const original = simulateFullBracket(field, 800, 73);
  const target = field.entrants[0];
  const scenario = buildFieldFromSlots(field.season, field.regions.map(region => ({
    code:region.code,
    slots:region.slots.map(slot => ({
      region:slot.region, seed:slot.seed,
      teams:slot.teams.map(team => team.teamId === target.teamId ?
        {...team, projectedRating:team.projectedRating + 150}:team)
    }))
  })));
  assert.equal(field.entrants.find(t=>t.teamId===target.teamId)?.projectedRating,target.projectedRating);
  assert.equal(scenario.entrants.length,field.entrants.length);
  const newResult=simulateFullBracket(scenario,800,73);
  assert.deepEqual(newResult,simulateFullBracket(scenario,800,73));
  assert.ok(newResult.find(r=>r.teamId===target.teamId)!.champion >=
            original.find(r=>r.teamId===target.teamId)!.champion,
            "A stronger team should not lose title probability under common random numbers");
  assert.ok(Math.abs(newResult.reduce((s,r)=>s+r.champion,0)-1)<1e-9);
});

test("v2.0 title Monte Carlo intervals, field-wide wins and sourced seed-line upset scenarios",()=>{
 for(const extra of [0,1,4,12]){
   const field=makeField(extra);
   const runs=2400;
   const forecasts=simulateFullBracket(field,runs,141);
   assert.equal(forecasts.length,64+extra);
   const sumExpected=forecasts.reduce((acc,r)=>acc+r.expectedWins,0);
   // In each realized tournament: 63 main bracket wins + 1 for every play-in.
   assert.ok(Math.abs(sumExpected-(63+extra))<.025, "Expected total playoff wins must equal completed games");
   for(const team of forecasts){
     assert.ok(team.championMonteCarlo95[0]<=team.champion+1e-12);
     assert.ok(team.championMonteCarlo95[1]>=team.champion-1e-12);
     assert.ok(team.championMonteCarlo95[0]>=0&&team.championMonteCarlo95[1]<=1);
     assert.ok(team.expectedWins>=0&&team.expectedWins<=7);
   }
   const upsets=firstRoundUpsetCandidates(field);
   assert.equal(upsets.length,32-Math.ceil(extra/2),"Do not invent outcomes from unresolved play-in matchups");
   assert.ok(upsets.every(x=>x.underdogSeed>x.favoriteSeed));
   assert.ok(upsets.every(x=>x.underdogWinProbability>0&&x.underdogWinProbability<1));
   assert.deepEqual(forecasts,simulateFullBracket(field,runs,141));
   assert.deepEqual(upsets,firstRoundUpsetCandidates(field));
 }
});


import {exactBracket,eloMatchup,strengthScenarios,ROUND_KEYS} from "../lib/bracketProbability.ts";
test("exact probability mass, expected wins, and play-in path accounting across all four formats",()=>{
 for(const extra of [0,1,4,12]){
   const field=makeField(extra);
   const out=exactBracket(field);
   for(const [i,key] of ROUND_KEYS.entries())assert.ok(Math.abs(out.rows.reduce((s,r)=>s+r[key],0)-32/2**i)<1e-9,key);
   assert.ok(Math.abs(out.rows.reduce((s,r)=>s+r.expectedWins,0)-(63+extra))<1e-9);
   assert.ok(Math.abs(out.rows.reduce((s,r)=>s+(r.openingRoundWin??0),0)-extra)<1e-9);
   assert.equal(out.rows.filter(r=>r.openingRoundWin!==null).length,2*extra);
   for(const r of out.rows)for(let i=1;i<ROUND_KEYS.length;i++)assert.ok(r[ROUND_KEYS[i]]<=r[ROUND_KEYS[i-1]]+1e-12);
   assert.ok(Math.abs(out.upsets.reduce((s,u)=>s+u.jointUpsetProbability,0)-out.expectedSeedUpsets.round32)<1e-10);
   const resolved=field.regions.flatMap(r=>r.slots.filter(s=>s.teams.length===2).flatMap(s=>s.teams));
   for(const t of resolved)assert.ok(out.rows.find(r=>r.teamId===t.teamId)!.round32<=out.rows.find(r=>r.teamId===t.teamId)!.openingRoundWin!+1e-12);
 }
});
test("equal-strength exact closed form and deterministic uncertainty",()=>{
 const field=makeField(0);
 const equal=exactBracket(field,()=>.5);
 for(const r of equal.rows){assert.equal(r.champion,1/64);assert.equal(r.final4,1/16)}
 const out=strengthScenarios(field,0,8,42);
 for(const r of out.rows){assert.ok(Math.abs(r.fixedTitle-r.mixedTitle)<1e-12);assert.equal(r.titleP10,r.titleP90)}
 const a=strengthScenarios(field,50,16,42),b=strengthScenarios(field,50,16,42);
 assert.deepEqual(a,b);
 assert.ok(Math.abs(a.rows.reduce((s,r)=>s+r.mixedTitle,0)-1)<1e-10);
 assert.ok(a.rows.some(r=>r.titleP90>r.titleP10));
 assert.ok(Math.abs(a.rows.reduce((s,r)=>s+r.meanExpectedWins,0)-63)<1e-9);
});
test("exact solver rejects invalid matchups and separates crossover assumptions",()=>{
 const field=makeField(0);
 assert.throws(()=>exactBracket(field,()=>.7),/asymmetric/);
 assert.throws(()=>exactBracket(field,()=>NaN),/invalid/i);
 assert.throws(()=>strengthScenarios(field,200,8),/Invalid/);
 const base=exactBracket(field,eloMatchup(),"WX-YZ"),alt=exactBracket(field,eloMatchup(),"WY-XZ");
 for(const r of base.rows)assert.equal(r.final4,alt.rows.find(x=>x.teamId===r.teamId)!.final4);
 const target=field.entrants[0].teamId;
 const improved=buildFieldFromSlots(field.season,field.regions.map(r=>({code:r.code,slots:r.slots.map(s=>({...s,teams:s.teams.map(t=>t.teamId===target?{...t,projectedRating:t.projectedRating+150}:t)}))})));
 assert.ok(exactBracket(improved).rows.find(r=>r.teamId===target)!.champion>base.rows.find(r=>r.teamId===target)!.champion);
});
test("exact probabilities agree with seeded Monte Carlo on a complete historical field",()=>{
 const archive=JSON.parse(readFileSync("public/tournaments/2025.json","utf8"));
 const snapshot=JSON.parse(readFileSync("public/seasons/2025.json","utf8"));
 const field=buildHistoricalField(archive,snapshot.teams);
 const exact=exactBracket(field);
 const mc=simulateFullBracket(field,20000,73);
 for(const t of exact.rows){
   const m=mc.find(x=>x.teamId===t.teamId)!;
   for(const key of ROUND_KEYS)assert.ok(Math.abs(t[key]-m[key])<.018, t.name+" "+key);
 }
});


test("exact solver conserves mass on all 40 complete real historical fields",()=>{
 const index=JSON.parse(readFileSync("data/history-index.json","utf8"));
 let count=0;
 for(const entry of index.seasons){
   const y=entry.season;
   if(y>2025||y===2020||!entry.tournamentGames)continue;
   const field=buildHistoricalField(JSON.parse(readFileSync("public/tournaments/"+y+".json","utf8")),
      JSON.parse(readFileSync("public/seasons/"+y+".json","utf8")).teams);
   const out=exactBracket(field);
   assert.equal(out.rows.length,field.entrants.length);
   assert.ok(Math.abs(out.rows.reduce((s,r)=>s+r.champion,0)-1)<1e-9, String(y));
   assert.ok(Math.abs(out.rows.reduce((s,r)=>s+r.expectedWins,0)-(63+field.openingRoundGames))<1e-9,String(y));
   count++;
 }
 assert.equal(count,40);
});
