"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Compare={gain:number|null;dateBlock95:number[]|null;baseline:{brier:number|null;games:number};candidate:{brier:number|null}};
type Summary=Record<string,Compare>;
type Config=[number,number,number,boolean];
type Report={schemaVersion:number;modelVersion:string;automaticPromotion:boolean;historicalGate:boolean;baselineConfig:Config;selectedConfig:Config;simpleConfig:Config;holdout:Summary;reliabilityAblation:Summary;bySeason:({season:number}&Summary)[];policy:string};
const n=(x:number|null|undefined)=>x==null?"—":x.toFixed(5);
const describe=(v:Config)=>v[0]+" season(s), "+v[1]+" strength, ±"+v[2]+" cap, "+(v[3]?"reliability-aware":"fixed");
export default function PreseasonPriorsEvidence(){
 const [d,setD]=useState<Report|null>(null),[loaded,setLoaded]=useState(false);
 useEffect(()=>{let active=true;fetch(base+"/research/preseason-priors.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(x=>{if(active&&x?.schemaVersion===1&&x.modelVersion==="preseason-skill-priors-v1"&&x.automaticPromotion===false&&x.holdout?.early)setD(x)}).catch(()=>{}).finally(()=>{if(active)setLoaded(true)});return()=>{active=false}},[]);
 return <section className="ev2" aria-label="Preseason prior evidence"><div className="ev2-head"><div className="ev2-eyebrow">SEASON TRANSITION / PRIOR STRENGTH</div><div className="ev2-title-row"><div><h2>PRESEASON <em>PRIORS.</em></h2><p>Test how strongly earlier seasons should influence teams before current-season evidence accumulates.</p></div><div className="ev2-stamp"><small>STATUS</small><strong>RESEARCH</strong><span>No roster assumptions</span></div></div></div>
 {!loaded?<p className="ev2-empty">Reading preseason research…</p>:!d?<p className="ev2-empty">Historical benchmark unavailable.</p>:<div className="ev2-content">
 <p>Original: {describe(d.baselineConfig)}. Selected: {describe(d.selectedConfig)}. Historical gate {d.historicalGate?"passed":"not met"}. Early = either side fewer than five prior games.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>COHORT</th><th>GAMES</th><th>BASE BRIER</th><th>NEW BRIER</th><th>GAIN</th><th>95% DATE BLOCK</th></tr></thead><tbody>{Object.entries(d.holdout).map(([k,v])=><tr key={k}><td>{k}</td><td>{v.baseline.games}</td><td>{n(v.baseline.brier)}</td><td>{n(v.candidate.brier)}</td><td>{n(v.gain)}</td><td>{v.dateBlock95?.map(n).join(" to ")??"—"}</td></tr>)}</tbody></table></div>
 <h3>Season <em>stability.</em></h3><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>SEASON</th><th>EARLY GAIN</th><th>OVERALL GAIN</th><th>ESTABLISHED GAIN</th></tr></thead><tbody>{d.bySeason.map(v=><tr key={v.season}><td>{v.season}</td><td>{n(v.early.gain)}</td><td>{n(v.overall.gain)}</td><td>{n(v.established.gain)}</td></tr>)}</tbody></table></div>
 <p>Best simple prior: {describe(d.simpleConfig)}. Additional early Brier gain relative to simple prior: {n(d.reliabilityAblation.early.gain)}.</p>
 <p className="ev2-footnote">{d.policy}</p></div>}</section>
}
