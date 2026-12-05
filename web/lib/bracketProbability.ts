/** Exact conditional bracket probabilities and correlated team-strength scenarios.
 * No official field is inferred; no tournament results are used by the engine.
 * Fixed-strength exact probabilities are computed by bottom-up message passing.
 */
import {buildFieldFromSlots,type BracketField,type BracketTeam} from "./fullBracket";
export const ROUND_KEYS=["round32","sweet16","elite8","final4","titleGame","champion"] as const;
export type RoundKey=typeof ROUND_KEYS[number];
export type Crossover="WX-YZ"|"WY-XZ"|"WZ-XY";
export type Matchup=(a:BracketTeam,b:BracketTeam)=>number;
export type ExactRow={teamId:string;name:string;region:string;seed:number;openingRoundWin:number|null;expectedWins:number}&Record<RoundKey,number>;
export type Upset={underdogId:string;underdog:string;underdogSeed:number;favorite:string;favoriteId:string;favoriteSeed:number;region:string;meetingProbability:number;conditionalWin:number;jointUpsetProbability:number};
export type ExactResult={rows:ExactRow[];upsets:Upset[];expectedSeedUpsets:Record<RoundKey|"opening",number>;crossover:Crossover};
type State={team:BracketTeam;mass:number}[];
const CROSSES:Record<Crossover,[[number,number],[number,number]]>={"WX-YZ":[[0,1],[2,3]],"WY-XZ":[[0,2],[1,3]],"WZ-XY":[[0,3],[1,2]]};
export function eloMatchup(temperature=1):Matchup{
 if(!Number.isFinite(temperature)||temperature<.5||temperature>2)throw Error("Invalid Elo temperature");
 return (a,b)=>1/(1+Math.pow(10,-(a.projectedRating-b.projectedRating)/(400*temperature)));
}
export function exactBracket(field:BracketField,matchup:Matchup=eloMatchup(),crossover:Crossover="WX-YZ"):ExactResult{
 const valid=buildFieldFromSlots(field.season,field.regions);
 if(valid.openingRoundGames!==field.openingRoundGames||valid.entrants.length!==field.entrants.length||
    new Set(field.entrants.map(t=>t.teamId)).size!==valid.entrants.length||
    valid.entrants.some(t=>!field.entrants.some(x=>x.teamId===t.teamId)))throw Error("Inconsistent field metadata");
 if(!Object.prototype.hasOwnProperty.call(CROSSES,crossover))throw Error("Invalid crossover");
 const rows=new Map<string,ExactRow>(valid.entrants.map(t=>[t.teamId,{teamId:t.teamId,name:t.name,region:t.region,seed:t.seed,
 openingRoundWin:null,round32:0,sweet16:0,elite8:0,final4:0,titleGame:0,champion:0,expectedWins:0}]));
 const expectedSeedUpsets={opening:0,round32:0,sweet16:0,elite8:0,final4:0,titleGame:0,champion:0};
 const upsets:Upset[]=[];
 function combine(left:State,right:State,round:RoundKey|"opening"):State{
   const next=new Map<string,{team:BracketTeam;mass:number}>();
   const add=(team:BracketTeam,mass:number)=>{let row=next.get(team.teamId);if(!row){row={team,mass:0};next.set(team.teamId,row)}row.mass+=mass};
   for(const a of left)for(const b of right){
     const p=matchup(a.team,b.team);
     const reverse=matchup(b.team,a.team);
     if(!Number.isFinite(p)||p<0||p>1||!Number.isFinite(reverse)||Math.abs(p+reverse-1)>1e-9)throw Error("Invalid or asymmetric matchup probability");
     const meet=a.mass*b.mass;
     add(a.team,meet*p);add(b.team,meet*(1-p));
     if(a.team.seed!==b.team.seed){
       const under=a.team.seed>b.team.seed?a.team:b.team;
       const fav=a.team.seed>b.team.seed?b.team:a.team;
       const q=under===a.team?p:1-p;
       expectedSeedUpsets[round]+=meet*q;
       if(round==="round32")upsets.push({underdogId:under.teamId,underdog:under.name,underdogSeed:under.seed,
          favorite:fav.name,favoriteId:fav.teamId,favoriteSeed:fav.seed,region:under.region,
          meetingProbability:meet,conditionalWin:q,jointUpsetProbability:meet*q});
     }
   }
   const out=[...next.values()];
   if(Math.abs(out.reduce((sum,t)=>sum+t.mass,0)-1)>1e-9)throw Error("Probability mass not conserved");
   for(const v of out){const row=rows.get(v.team.teamId)!;
     if(round==="opening")row.openingRoundWin=v.mass;else row[round]=v.mass}
   return out;
 }
 const winners=valid.regions.map(region=>{
   let nodes=region.slots.map(slot=>slot.teams.length===1?[{team:slot.teams[0],mass:1}]:
      combine([{team:slot.teams[0],mass:1}],[{team:slot.teams[1],mass:1}],"opening"));
   for(const round of ROUND_KEYS.slice(0,4)){
     const next:State[]=[];
     for(let i=0;i<nodes.length;i+=2)next.push(combine(nodes[i],nodes[i+1],round));
     nodes=next;
   }
   return nodes[0];
 });
 const finalists=CROSSES[crossover].map(([a,b])=>combine(winners[a],winners[b],"titleGame"));
 combine(finalists[0],finalists[1],"champion");
 for(const row of rows.values())row.expectedWins=ROUND_KEYS.reduce((s,k)=>s+row[k],row.openingRoundWin??0);
 return {rows:[...rows.values()].sort((a,b)=>b.champion-a.champion||a.name.localeCompare(b.name)),
   upsets:upsets.sort((a,b)=>b.jointUpsetProbability-a.jointUpsetProbability||a.underdog.localeCompare(b.underdog)),
   expectedSeedUpsets,crossover};
}
function rng(seed:number){
 let state=seed>>>0;
 return ()=>{state=(state+0x6d2b79f5)>>>0;let x=Math.imul(state^(state>>>15),1|state);x^=x+Math.imul(x^(x>>>7),61|x);return ((x^(x>>>14))>>>0)/4294967296};
}
function gaussian(next:()=>number){return Math.sqrt(-2*Math.log(Math.max(Number.MIN_VALUE,next())))*Math.cos(2*Math.PI*next())}
function quantile(v:number[],q:number){const sorted=[...v].sort((a,b)=>a-b);const p=(sorted.length-1)*q;const i=Math.floor(p);return sorted[i]+(sorted[Math.min(i+1,sorted.length-1)]-sorted[i])*(p-i)}
export type StrengthScenarioRow={teamId:string;name:string;fixedTitle:number;mixedTitle:number;titleP10:number;titleP90:number;meanFinal4:number;meanExpectedWins:number};
/** A single latent Elo shift per team is shared across ALL rounds within
 * a scenario. Exact conditional probabilities integrate game randomness;
 * scenario averaging integrates assumed strength uncertainty separately.
 * The 10–90% range is a sensitivity range, not a fitted confidence interval.
 */
export function strengthScenarios(field:BracketField,sigma=50,scenarios=128,seed=42,temperature=1,crossover:Crossover="WX-YZ"){
 if(!Number.isFinite(sigma)||sigma<0||sigma>150||!Number.isInteger(scenarios)||scenarios<1||scenarios>512||!Number.isInteger(seed))throw Error("Invalid strength scenario controls");
 const fixed=exactBracket(field,eloMatchup(temperature),crossover);
 const sums=new Map(fixed.rows.map(r=>[r.teamId,{row:r,champions:[] as number[],f4:0,wins:0}]));
 const next=rng(seed);
 for(let i=0;i<scenarios;i++){
   const shift=new Map(field.entrants.map(t=>[t.teamId,sigma*gaussian(next)]));
   const matchup:Matchup=(a,b)=>1/(1+Math.pow(10,-(a.projectedRating+shift.get(a.teamId)!-b.projectedRating-shift.get(b.teamId)!)/(400*temperature)));
   const out=sigma===0?fixed:exactBracket(field,matchup,crossover);
   for(const r of out.rows){const s=sums.get(r.teamId)!;s.champions.push(r.champion);s.f4+=r.final4;s.wins+=r.expectedWins}
 }
 const rows:StrengthScenarioRow[]=[...sums.values()].map(s=>({teamId:s.row.teamId,name:s.row.name,
   fixedTitle:s.row.champion,mixedTitle:s.champions.reduce((a,b)=>a+b,0)/scenarios,
   titleP10:quantile(s.champions,.1),titleP90:quantile(s.champions,.9),meanFinal4:s.f4/scenarios,meanExpectedWins:s.wins/scenarios}));
 return {sigma,scenarios,seed,temperature,crossover,rows:rows.sort((a,b)=>b.mixedTitle-a.mixedTitle||a.name.localeCompare(b.name))};
}
