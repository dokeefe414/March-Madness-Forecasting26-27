"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Stats={topFieldHits:number;brier:number;logLoss:number;ece:number;seedMAE:number;seedWithinOne:number};
type Horizon={cutoffDay:number;testSeasons:{season:number;trainedThrough:number;trainingTeams:number;models:{powerOnly:Stats;resumeConference:Stats}}[];powerOnly:Stats;resumeConference:Stats;brierGain:number;positiveSeasons:number;seedMAEGain:number;eligibleForResearch:boolean};
type Report={schemaVersion:number;modelVersion:string;status:string;historicalFieldSize:number;holdoutSeasons:number[];features:string[];horizons:Horizon[];automaticPromotion:boolean;policy:string};
const num=(x:number,n=4)=>x.toFixed(n);
export default function SelectionBacktestEvidence(){
 const [report,setReport]=useState<Report|null>(null),[loaded,setLoaded]=useState(false),[day,setDay]=useState(35);
 useEffect(()=>{let active=true;fetch(base+"/research/selection-backtest.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then((r:Report|null)=>{
 if(active&&r?.schemaVersion===1&&r.modelVersion==="selection-walk-forward-v1"&&r.status==="ready"&&r.automaticPromotion===false&&r.historicalFieldSize===68&&Array.isArray(r.horizons)&&r.horizons.length===3)setReport(r)
 }).catch(()=>{}).finally(()=>{if(active)setLoaded(true)});return()=>{active=false}},[]);
 const h=report?.horizons.find(x=>x.cutoffDay===day);
 return <section className="ev2" aria-label="Historical selection and seed backtest">
 <div className="ev2-head"><div className="ev2-eyebrow">SELECTION SCIENCE / WALK-FORWARD EVIDENCE</div><div className="ev2-title-row"><div><h2>LEARN FROM <em>REAL FIELDS.</em></h2><p>Train exclusively on earlier seasons. Compare power-only selection with schedule quality, resume and conference features at the same point in each season.</p></div><div className="ev2-stamp"><small>HISTORICAL</small><strong>68 TEAMS</strong><span>Not calibrated for 2027 expansion</span></div></div></div>
 {!loaded?<p className="ev2-empty">Checking historical selection evidence…</p>:!h?<p className="ev2-empty">No verified selection benchmark published.</p>:<div className="ev2-content">
 <label>FORECAST HORIZON<select aria-label="Historical selection cutoff" value={day} onChange={e=>setDay(Number(e.target.value))}><option value={35}>Day 35 / early December</option><option value={85}>Day 85 / late January</option><option value={132}>Day 132 / Selection Sunday</option></select></label>
 <p>Each held-out year is scored once using only the previous years' labels and games through the chosen cutoff. Day 132 is a selection-day nowcast, not an early-season projection. Metrics average equally across seasons.</p>
 <div className="ev2-stat-strip"><div><small>HOLDOUT SEASONS</small><strong>{report!.holdoutSeasons.length}</strong><span>{report!.holdoutSeasons.join(", ")}</span></div><div><small>RESUME BRIER GAIN</small><strong>{num(h.brierGain)}</strong><span>Positive favors resume model</span></div><div><small>AVERAGE FIELD HITS</small><strong>{num(h.resumeConference.topFieldHits,1)} / 68</strong><span>Top-68 ranked probabilities</span></div><div><small>CONDITIONAL SEED MAE</small><strong>{num(h.resumeConference.seedMAE,2)}</strong><span>Actual selected teams only</span></div></div>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>MODEL</th><th>FIELD HITS</th><th>BRIER</th><th>LOG LOSS</th><th>ECE</th><th>SEED MAE</th><th>WITHIN ONE SEED</th></tr></thead><tbody>{([["Power only",h.powerOnly],["Resume + conference",h.resumeConference]] as const).map(([name,m])=><tr key={name}><td>{name}</td><td>{num(m.topFieldHits,1)}</td><td>{num(m.brier)}</td><td>{num(m.logLoss)}</td><td>{num(m.ece)}</td><td>{num(m.seedMAE,2)}</td><td>{num(m.seedWithinOne*100,1)}%</td></tr>)}</tbody></table></div>
 <h3>Season-by-season <em>holdouts.</em></h3>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>YEAR</th><th>TRAINED THROUGH</th><th>POWER HITS</th><th>RESUME HITS</th><th>POWER BRIER</th><th>RESUME BRIER</th><th>RESUME SEED MAE</th></tr></thead><tbody>{h.testSeasons.map(y=><tr key={y.season}><td>{y.season}</td><td>{y.trainedThrough}</td><td>{y.models.powerOnly.topFieldHits}</td><td>{y.models.resumeConference.topFieldHits}</td><td>{num(y.models.powerOnly.brier)}</td><td>{num(y.models.resumeConference.brier)}</td><td>{num(y.models.resumeConference.seedMAE,2)}</td></tr>)}</tbody></table></div>
 <p>Features: {report!.features.join(", ")}. Research gate: {h.eligibleForResearch?"passed":"not met"}; no automatic promotion. Whole-field inclusion labels do not distinguish automatic from at-large bids. No 2027 probabilities are replaced by this historical model.</p>
 <p className="ev2-footnote">{report!.policy}</p></div>}
 </section>
}
