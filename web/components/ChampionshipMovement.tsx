"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Mode="historical"|"development"|"advancedHistorical"|"advancedDevelopment";
type Change={label:string;unit:string;oldValue:number|null;newValue:number|null;oldThreshold:number|null;newThreshold:number|null;oldStatus:string|null;newStatus:string|null};
type Team={teamId:string;team:string;before:string;after:string;cause:string|null;rankChange:number|null;changes:Change[]};
type Result={status:string;oldCount:number;newCount:number;entered:Team[];exited:Team[];newlyAssessed:Team[];lostAssessment:Team[];rankRisers:Team[];rankFallers:Team[];thresholdChanges:{key:string;old:number|null;new:number|null}[]};
type Comparison={from:string;to:string;modes:Record<Mode,Result>};
type Report={schemaVersion:number;modelVersion:string;sourceRetrievedAtUtc:string;publishedComparison:Comparison|null;dailyComparison:Comparison|null;weeklyComparison:Comparison|null;policy:string};
const causes:Record<string,string>={"metrics-sufficient":"Metric change sufficient","thresholds-sufficient":"Threshold change sufficient","joint-change":"Both needed","either-sufficient":"Either sufficient","changed-evidence-or-rule":"Evidence / rule change"};
const fmt=(v:number|null,u:string)=>v==null?"—":u==="percent"?(100*v).toFixed(1)+"%":u==="rank"?"#"+v:v.toFixed(2);
export default function ChampionshipMovement({stamp,mode,onSelect}:{stamp:string;mode:Mode;onSelect:(id:string)=>void}){
 const [d,setD]=useState<Report|null>(null),[choice,setChoice]=useState("published"),[detail,setDetail]=useState<string|null>(null);
 useEffect(()=>{let active=true;fetch(base+"/current/championship-movement.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(x=>{if(active&&x?.schemaVersion===1&&x.modelVersion==="championship-movement-v1"&&x.sourceRetrievedAtUtc===stamp)setD(x)}).catch(()=>{});return()=>{active=false}},[stamp]);
 if(!d)return <p className="ev2-footnote">Contender movement awaiting matching-source evidence.</p>;
 const options=[["published",d.publishedComparison,"First-published captures"],["daily",d.dailyComparison,"Reconstructed previous game date"],["weekly",d.weeklyComparison,"Reconstructed weekly"]] as const;
 const active=options.find(v=>v[0]===choice&&v[1])??options.find(v=>v[1]);const c=active?.[1],m=c?.modes[mode];
 return <div className="ev2-content"><h3>Championship <em>stock watch.</em></h3><p>Entry, exit and rank changes, not championship odds. {!d.publishedComparison?"No earlier published capture yet.":""}</p>
 <label>Compare <select value={active?.[0]??""} onChange={e=>{setChoice(e.target.value);setDetail(null)}}>{options.map(([k,v,l])=><option value={k} key={k} disabled={!v}>{l}</option>)}</select></label>
 {!c||!m||m.status!=="ready"?<p>Comparable evidence unavailable.</p>:<>
 <p>{c.from} → {c.to} · {active?.[2]}</p><div className="v11-model-grid"><div><small>ENTERED</small><strong>{m.entered.length}</strong></div><div><small>LEFT</small><strong>{m.exited.length}</strong></div><div><small>FIELD</small><strong>{m.oldCount} → {m.newCount}</strong></div></div>
 {([["Entered profile",m.entered],["Left profile",m.exited],["Newly assessed",m.newlyAssessed],["Assessment lost",m.lostAssessment]] as const).map(([l,rows])=><div key={l}><h4>{l} ({rows.length})</h4>{!rows.length?<p>None.</p>:<div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>TEAM</th><th>CHANGE</th><th>EXPLANATION</th></tr></thead><tbody>{rows.map(t=><tr key={t.teamId}><td><button type="button" className="button-secondary" onClick={()=>onSelect(t.teamId)}>{t.team}</button></td><td>{t.before} → {t.after}</td><td>{causes[t.cause??""]??"Evidence change"} <button type="button" onClick={()=>setDetail(detail===t.teamId?null:t.teamId)} aria-expanded={detail===t.teamId}>Details</button>{detail===t.teamId&&<div>{t.changes.map((v,i)=><p key={i}>{v.label}: {fmt(v.oldValue,v.unit)} → {fmt(v.newValue,v.unit)}; target {fmt(v.oldThreshold,v.unit)} → {fmt(v.newThreshold,v.unit)} ({v.oldStatus??"inactive"} → {v.newStatus??"inactive"})</p>)}</div>}</td></tr>)}</tbody></table></div>}</div>)}
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>BIGGEST RISERS</th><th>RANK CHANGE</th><th>BIGGEST FALLERS</th><th>RANK CHANGE</th></tr></thead><tbody>{Array.from({length:Math.max(m.rankRisers.length,m.rankFallers.length)},(_,i)=>{const a=m.rankRisers[i],b=m.rankFallers[i];return <tr key={i}><td>{a?.team??"—"}</td><td>{a?"+"+a.rankChange:"—"}</td><td>{b?.team??"—"}</td><td>{b?.rankChange??"—"}</td></tr>})}</tbody></table></div>
 {m.thresholdChanges.length>0&&<p>Changed thresholds: {m.thresholdChanges.map(t=>t.key+" "+(t.old??"inactive")+" → "+(t.new??"inactive")).join("; ")}.</p>}</>}
 <p className="ev2-footnote">{d.policy}</p></div>
}
