"use client";
import {useState,useMemo} from "react";
type Metric={key:string;label:string;unit:string;direction:"min"|"max";value:number|null;threshold:number;gap:number|null;status:"pass"|"fail"|"unassessed"};
type Check={status:string;passed:number;failed:number;unassessed:number;total:number;checks:Metric[]};
type Compact=Omit<Check,"checks">&{metrics:Record<string,{value:number|null;status:string}>};
type Mode="historical"|"development"|"advancedHistorical"|"advancedDevelopment";
type Team={teamId:string;team:string;conference:string|null;rank:number;wins:number;losses:number;checklists?:Partial<Record<Mode,Check>>};
type Checkpoint={date:string;elapsedDays:number;counts:Partial<Record<Mode,number|null>>;teams:Record<string,{rank:number;wins:number;losses:number;checks:Partial<Record<Mode,Compact>>}>;historicalRule:Record<string,number|null>;developmentRule:Record<string,number|null>;advancedHistoricalRule:Record<string,number>|null;advancedDevelopmentRule:Record<string,number>|null};
export type Timeline={schemaVersion:number;mode:string;sourceRetrievedAtUtc:string;checkpoints:Checkpoint[];omitted:{date:string;reason:string}[];policy:string};
const fmt=(v:number|null,unit:string)=>v==null?"—":unit==="rank"?"#"+v:unit==="percent"?(v*100).toFixed(1)+"%":v.toFixed(2)+" pts";
const label=(s:string)=>s==="matches"?"Matches":s==="outside"?"Outside profile":"Unassessed";
const thresh=(p:Checkpoint,key:string,mode:Mode)=>{const b=mode==="historical"||mode==="advancedHistorical"?p.historicalRule:p.developmentRule;const a=mode==="advancedHistorical"?p.advancedHistoricalRule:mode==="advancedDevelopment"?p.advancedDevelopmentRule:null;return ({rank:b.maxRank,winPct:b.minWinPct,margin:b.minMargin,...a} as Record<string,number|null>)[key]};
export default function ChampionshipChecklist({teams,selectedId,onSelect,mode,timeline,stamp}:{teams:Team[];selectedId:string;onSelect:(id:string)=>void;mode:Mode;timeline?:Timeline;stamp:string}){
 const [search,setSearch]=useState(""),[metric,setMetric]=useState("rank");
 const ordered=useMemo(()=>[...teams].sort((a,b)=>a.team.localeCompare(b.team)),[teams]);
 const active=teams.find(t=>t.teamId===selectedId)??teams[0];if(!active)return null;
 const c=active.checklists?.[mode],history=timeline?.sourceRetrievedAtUtc===stamp&&timeline.mode==="retrospective-weekly-stage-replay"?timeline:null;
 const filtered=ordered.filter(t=>t.team.toLowerCase().includes(search.toLowerCase()));
 const options=filtered.some(t=>t.teamId===active.teamId)?filtered:[active,...filtered];
 const selectedMetric=c?.checks.find(x=>x.key===metric)??c?.checks[0];
 const stages=history?.checkpoints??[];
 return <div className="ev2-content" id="championship-team-checklist">
 <h3>Team championship <em>checklist.</em></h3>
 <p>Inspect any assessed team, including teams outside the shortlist. Counts measure rules satisfied, not championship probability.</p>
 <div style={{display:"flex",gap:12,flexWrap:"wrap"}}><label>Search all teams <input value={search} onChange={e=>setSearch(e.target.value)} placeholder="e.g. Duke"/></label><label>Inspect team <select value={active.teamId} onChange={e=>onSelect(e.target.value)}>{options.map(t=><option key={t.teamId} value={t.teamId}>{t.team}</option>)}</select></label></div>
 <h4>{active.team} · {active.wins}–{active.losses} · profile rank #{active.rank}</h4>
 {!c?<p>Checklist unavailable for this profile.</p>:<>
 <div className="v11-model-grid"><div><small>REQUIREMENTS SATISFIED</small><strong>{c.passed}/{c.total}</strong><span>{label(c.status)}</span></div><div><small>OUTSIDE THRESHOLD</small><strong>{c.failed}</strong><span>Unassessed: {c.unassessed}</span></div></div>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>REQUIREMENT</th><th>CURRENT VALUE</th><th>HISTORICAL TARGET</th><th>STATUS / DISTANCE</th></tr></thead><tbody>{c.checks.map(m=><tr key={m.key}><td>{m.label}</td><td>{fmt(m.value,m.unit)}</td><td>{m.unit==="rank"?"Top "+m.threshold:(m.direction==="min"?"≥ ":"≤ ")+fmt(m.threshold,m.unit)}</td><td><strong>{m.status==="pass"?"✓ Pass":m.status==="fail"?"✕ Outside":"— Unassessed"}</strong>{m.gap!=null&&m.status==="fail"&&<small> · {m.unit==="rank"?Math.abs(m.gap)+" ranking places":m.unit==="percent"?(100*Math.abs(m.gap)).toFixed(1)+" percentage points":Math.abs(m.gap).toFixed(2)+" points"} from target</small>}</td></tr>)}</tbody></table></div></>}
 <h4>Season trajectory · reconstructed weekly</h4>
 {!history?<p>Matching-source trajectory unavailable.</p>:<>
 <p>Earlier checkpoints are reconstructed today, not previously published picks. Thresholds can change as the season advances.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>DATE</th><th>D-I RECORD</th><th>PROFILE RANK</th><th>RULES PASSED</th><th>STATUS</th><th>FIELD MATCHES</th></tr></thead><tbody>{stages.map(p=>{const t=p.teams[active.teamId],v=t?.checks[mode];return <tr key={p.date}><td>{p.date}</td><td>{t?t.wins+"–"+t.losses:"—"}</td><td>{t?"#"+t.rank:"—"}</td><td>{v?v.passed+"/"+v.total:"—"}</td><td>{v?label(v.status):"Unassessed"}</td><td>{p.counts[mode]??"—"}</td></tr>})}</tbody></table></div>
 {selectedMetric&&<><label>Track individual requirement <select value={selectedMetric.key} onChange={e=>setMetric(e.target.value)}>{c?.checks.map(m=><option value={m.key} key={m.key}>{m.label}</option>)}</select></label>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>DATE</th><th>TEAM VALUE</th><th>STAGE TARGET</th><th>RESULT</th></tr></thead><tbody>{stages.map(p=>{const m=p.teams[active.teamId]?.checks[mode]?.metrics[selectedMetric.key],target=thresh(p,selectedMetric.key,mode);return <tr key={p.date}><td>{p.date}</td><td>{fmt(m?.value??null,selectedMetric.unit)}</td><td>{target==null?"—":selectedMetric.unit==="rank"?"Top "+target:fmt(target,selectedMetric.unit)}</td><td>{m?.status??"Unassessed"}</td></tr>})}</tbody></table></div></>}
 {history.omitted.length>0&&<details><summary>{history.omitted.length} unavailable checkpoints</summary>{history.omitted.map(o=><p key={o.date}>{o.date}: {o.reason}</p>)}</details>}
 <p className="ev2-footnote">{history.policy}</p></>}
 </div>
}
