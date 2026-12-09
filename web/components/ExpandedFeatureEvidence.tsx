"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Metric={games:number;brier:number|null;logLoss:number|null;accuracy:number|null};
type Pair={baseline:Metric;candidate:Metric;gain:number|null;dateBlock95:number[]|null};
type Cohort={fitGames:number;selectionGames:number;holdoutGames:number;eligibleGames:number;selectedGroup:string;historicalGate:boolean;featureGroups:Record<string,string[]>;models:Record<string,{selected:{blend:number;penalty:number};holdout:Pair;eligibleHoldout:Pair;historicalGate:boolean}>};
type Report={schemaVersion:number;modelVersion:string;automaticPromotion:boolean;team:Cohort;player:Cohort;unavailable:Record<string,string>;policy:string};
const fmt=(x:number|null|undefined)=>x==null?"—":x.toFixed(6);
export default function ExpandedFeatureEvidence(){
 const [d,setD]=useState<Report|null>(null),[mode,setMode]=useState<"team"|"player">("team");
 useEffect(()=>{let active=true;fetch(base+"/research/expanded-features.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(x=>{if(active&&x?.schemaVersion===1&&x.modelVersion==="expanded-pregame-features-v1"&&x.automaticPromotion===false)setD(x)}).catch(()=>{});return()=>{active=false}},[]);
 if(!d)return <section className="ev2"><p className="ev2-empty">Expanded feature research awaiting evidence.</p></section>;
 const h=d[mode];
 return <section className="ev2" aria-label="Expanded pregame data"><div className="ev2-head"><div className="ev2-eyebrow">DATA QUALITY / NEW INPUTS</div><h2>BETTER DATA, <em>NOT JUST MORE MODELS.</em></h2><p>Separate historical team and player cohorts, prior-date evidence only.</p></div><div className="ev2-content">
 <label>Source cohort <select value={mode} onChange={e=>setMode(e.target.value as typeof mode)}><option value="team">Team score and schedule</option><option value="player">ESPN player production</option></select></label>
 <p>{h.fitGames.toLocaleString()} fit · {h.selectionGames.toLocaleString()} selection · {h.holdoutGames.toLocaleString()} holdout · {h.eligibleGames.toLocaleString()} supported. Selected {h.selectedGroup}; {h.historicalGate?"research gate passed":"research gate not met"}.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>FEATURE GROUP</th><th>BLEND</th><th>CONTROL BRIER</th><th>CHALLENGER</th><th>GAIN</th><th>SUPPORTED GAIN</th></tr></thead><tbody>{Object.entries(h.models).map(([k,v])=><tr key={k}><td>{k}</td><td>{Math.round(v.selected.blend*100)}%</td><td>{fmt(v.holdout.baseline.brier)}</td><td>{fmt(v.holdout.candidate.brier)}</td><td>{fmt(v.holdout.gain)}</td><td>{fmt(v.eligibleHoldout.gain)}</td></tr>)}</tbody></table></div>
 <details><summary>Feature inventory</summary>{Object.entries(h.featureGroups).map(([k,v])=><p key={k}>{k}: {v.join(", ")}</p>)}</details>
 <h3>Unavailable or unverified inputs</h3>{Object.entries(d.unavailable).map(([k,v])=><p key={k}><strong>{k}:</strong> {v}</p>)}<p className="ev2-footnote">{d.policy}</p></div></section>
}
