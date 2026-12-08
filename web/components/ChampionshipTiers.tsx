"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Bucket={teamSeasons:number;titles:number;finalFour:number;titleFrequency:number|null;finalFourFrequency:number|null};
type Evidence={seasons:number;titles:number;finalFour:number;tiers:Record<string,Bucket>;cumulative:{maxTier:number;maxRank:number;titlesCaptured:number;finalFourCaptured:number}[];bySeason:{season:number;championTier:string;championRank:number|null;finalFourByTier:Record<string,number>}[];rankLoss:number};
type Model={boundaries:number[];weights:number[];holdout:Evidence;development:Evidence;rankOnlyHoldout:Evidence;currentCounts:Record<string,number>};
type Placement={rank:number|null;score:number|null;tier:string};
type Team={teamId:string;team:string;conference:string|null;profileRank:number;base:Placement;advanced:Placement};
type Report={schemaVersion:number;modelVersion:string;automaticPromotion:boolean;sourceRetrievedAtUtc:string;asOf:string;base:Model;advanced:Model;teams:Team[];policy:string};
const labels:Record<string,string>={"1":"Strongest historical profile","2":"Credible contender profile","3":"Outside contender profile","4":"Lower historical fit","unassessed":"Insufficient evidence"};
const pct=(v:number|null)=>v==null?"—":(100*v).toFixed(2)+"%";
export default function ChampionshipTiers({stamp,onSelect}:{stamp:string;onSelect:(id:string)=>void}){
 const [d,setD]=useState<Report|null>(null),[mode,setMode]=useState<"base"|"advanced">("advanced"),[filter,setFilter]=useState("1"),[q,setQ]=useState(""),[show,setShow]=useState(false);
 useEffect(()=>{let active=true;fetch(base+"/current/championship-tiers.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(x=>{if(active&&x?.schemaVersion===1&&x.modelVersion==="championship-tiers-v1"&&x.automaticPromotion===false&&x.sourceRetrievedAtUtc===stamp)setD(x)}).catch(()=>{});return()=>{active=false}},[stamp]);
 if(!d)return <p className="ev2-footnote">Championship tier evidence unavailable for the current source.</p>;
 const m=d[mode],e=m.holdout;
 const teams=d.teams.filter(t=>(filter==="all"||t[mode].tier===filter)&&t.team.toLowerCase().includes(q.toLowerCase())).sort((a,b)=>(a[mode].rank??10000)-(b[mode].rank??10000)||a.team.localeCompare(b.team));
 return <div className="ev2-content"><h3>Championship <em>tiers.</em></h3><p>Stage-matched profile tiers selected on 2003–12, checked on {e.seasons} later seasons. Historical frequencies are not individual title odds.</p>
 <label>Model <select value={mode} onChange={e=>setMode(e.target.value as "base"|"advanced")}><option value="advanced">Efficiency and results</option><option value="base">Results only</option></select></label>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>TIER</th><th>CURRENT TEAMS</th><th>HOLDOUT TEAM-SEASONS</th><th>TITLES</th><th>FINAL FOURS</th></tr></thead><tbody>{Object.entries(labels).map(([k,l])=>{const v=e.tiers[k];return <tr key={k}><td><button type="button" className="button-secondary" onClick={()=>setFilter(k)}>{k==="unassessed"?l:"Tier "+k+" · "+l}</button></td><td>{m.currentCounts[k]??0}</td><td>{v.teamSeasons}</td><td>{v.titles} ({pct(v.titleFrequency)})</td><td>{v.finalFour} ({pct(v.finalFourFrequency)})</td></tr>})}</tbody></table></div>
 <p>Tier boundaries: top {m.boundaries[0]}, {m.boundaries[1]}, {m.boundaries[2]} by tier score. {e.cumulative.map(v=>"Tiers 1–"+v.maxTier+": "+v.titlesCaptured+"/"+e.titles+" titles, "+v.finalFourCaptured+"/"+e.finalFour+" Final Fours").join(" · ")}.</p>
 <p>Holdout rank loss (lower better): {e.rankLoss.toFixed(4)} versus {m.rankOnlyHoldout.rankLoss.toFixed(4)} for rank-only control on the same assessment cohort.</p>
 <label>Show <select value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">All tiers</option>{Object.entries(labels).map(([k,v])=><option key={k} value={k}>{k==="unassessed"?v:"Tier "+k}</option>)}</select></label> <label>Search team <input value={q} onChange={e=>setQ(e.target.value)} placeholder="Team name"/></label>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>TEAM</th><th>TIER</th><th>TIER SCORE RANK</th><th>PROFILE RANK</th></tr></thead><tbody>{teams.map(t=><tr key={t.teamId}><td><button type="button" className="button-secondary" onClick={()=>onSelect(t.teamId)}>{t.team}</button></td><td>{t[mode].tier==="unassessed"?"Unassessed":"Tier "+t[mode].tier}</td><td>{t[mode].rank??"—"}</td><td>{t.profileRank}</td></tr>)}</tbody></table></div>
 {!teams.length&&<p>No teams match.</p>}
 <button type="button" onClick={()=>setShow(v=>!v)} aria-expanded={show}>{show?"Hide":"Show"} holdout seasons</button>
 {show&&<div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>SEASON</th><th>CHAMPION TIER</th><th>CHAMPION RANK</th><th>FINAL FOUR TIERS</th></tr></thead><tbody>{e.bySeason.map(v=><tr key={v.season}><td>{v.season}</td><td>{v.championTier}</td><td>{v.championRank??"—"}</td><td>{Object.entries(v.finalFourByTier).map(([k,n])=>k+": "+n).join(" · ")}</td></tr>)}</tbody></table></div>}
 <p className="ev2-footnote">{d.policy}</p></div>
}
