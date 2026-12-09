"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Metric={games:number;brier:number|null;accuracy:number|null;logLoss:number|null};
type Pair={baseline:Metric;candidate:Metric;gain:number|null;dateBlock95:number[]|null};
type Result={selected:{family:string;blend:number;penalty:number;features:string[];coefficients:number[]};overall:Pair;historicalGate:boolean;groups:Record<string,{overall:Pair}>;segments:Record<string,Pair>};
type Report={schemaVersion:number;modelVersion:string;automaticPromotion:boolean;historical:{holdoutGames:number;featureCoverage:Record<string,number>;results:Record<string,Result>;historicalGate:boolean};policy:string};
const fmt=(v:number|null|undefined)=>v==null?"—":v.toFixed(6);
export default function ExpandedContextEvidence(){
 const [d,setD]=useState<Report|null>(null),[control,setControl]=useState("calibration");
 useEffect(()=>{let active=true;fetch(base+"/research/expanded-context.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(x=>{if(active&&x?.schemaVersion===1&&x.modelVersion==="expanded-training-context-v1"&&x.automaticPromotion===false)setD(x)}).catch(()=>{});return()=>{active=false}},[]);
 if(!d)return <section className="ev2"><p className="ev2-empty">Expanded context benchmark awaiting evidence.</p></section>;
 const h=d.historical,m=h.results[control];
 return <section className="ev2" aria-label="Expanded training context"><div className="ev2-head"><div className="ev2-eyebrow">NEW INPUTS / PRIOR-DATE EVIDENCE</div><h2>DEEPER <em>TRAINING CONTEXT.</em></h2><p>Schedule difficulty over multiple windows, performance variability and prior meetings. No inferred travel or roster data.</p></div><div className="ev2-content">
 <p>{h.holdoutGames.toLocaleString()} matched held-out games. {h.historicalGate?"Both historical gates passed":"Joint historical gate not met"}. {Object.entries(h.featureCoverage).map(([k,v])=>k+": "+v.toLocaleString()).join(" · ")}</p>
 <label>Offset control <select value={control} onChange={e=>setControl(e.target.value)}><option value="strong">Strong preseason matchup</option><option value="calibration">Frozen calibration</option></select></label>
 <p>Selected {m.selected.family}, {Math.round(m.selected.blend*100)}% blend. Brier {fmt(m.overall.baseline.brier)} → {fmt(m.overall.candidate.brier)}; gain {fmt(m.overall.gain)}; interval {m.overall.dateBlock95?.map(fmt).join(" to ")??"—"}.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>FEATURE GROUP</th><th>CONTROL BRIER</th><th>ADDED CONTEXT BRIER</th><th>GAIN</th></tr></thead><tbody>{Object.entries(m.groups).map(([k,v])=><tr key={k}><td>{k}</td><td>{fmt(v.overall.baseline.brier)}</td><td>{fmt(v.overall.candidate.brier)}</td><td>{fmt(v.overall.gain)}</td></tr>)}</tbody></table></div>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>SEGMENT</th><th>GAMES</th><th>CONTROL</th><th>CANDIDATE</th><th>GAIN</th></tr></thead><tbody>{Object.entries(m.segments).map(([k,v])=><tr key={k}><td>{k}</td><td>{v.baseline.games}</td><td>{fmt(v.baseline.brier)}</td><td>{fmt(v.candidate.brier)}</td><td>{fmt(v.gain)}</td></tr>)}</tbody></table></div>
 <p className="ev2-footnote">{d.policy}</p></div></section>
}
