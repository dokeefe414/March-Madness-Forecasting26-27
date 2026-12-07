"use client";
import {useEffect,useState} from "react";
import PossessionSimulationEvidence from "./PossessionSimulationEvidence";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Metrics={games:number;brier:number;logLoss:number;marginMAE:number;totalMAE:number;marginCRPS:number;totalCRPS:number;marginCoverage50:number;totalCoverage50:number;marginCoverage90:number;totalCoverage90:number;marginWidth90:number;totalWidth90:number};
type Compare={gain:number;dateBlock95:number[]|null;baseline:{brier:number};candidate:{brier:number;games:number}};
type Summary={games:number;fixed:Metrics;selected:Metrics;winComparison:Compare;varianceOnly:Compare;meanOnly:Compare;incrementalVariance:Compare;stateSpaceReference:Compare;contextReference:Compare|null};
type Regime={selectedConfig:number[];historicalGate:boolean;holdout:Summary;bySeason:({season:number}&Summary)[]};
type Report={schemaVersion:number;modelVersion:string;automaticPromotion:boolean;historicalGate:boolean;regimes:Record<string,Regime>;policy:string};
const f=(x:number|null|undefined,d=4)=>x==null?"—":x.toFixed(d);
export default function ShootingDistributionEvidence(){
 const [data,setData]=useState<Report|null>(null),[loaded,setLoaded]=useState(false),[regime,setRegime]=useState("masked");
 useEffect(()=>{let active=true;fetch(base+"/research/shooting-distribution.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(d=>{if(active&&d?.schemaVersion===1&&d.modelVersion==="shooting-distribution-v1"&&d.automaticPromotion===false&&d.regimes?.known&&d.regimes?.masked)setData(d)}).catch(()=>{}).finally(()=>{if(active)setLoaded(true)});return()=>{active=false}},[]);
 const v=data?.regimes[regime],h=v?.holdout;
 return <><section className="ev2" aria-label="Shooting score distribution research">
 <div className="ev2-head"><div className="ev2-eyebrow">SCORE RESEARCH / PREDICTIVE DISTRIBUTIONS</div><div className="ev2-title-row"><div><h2>SHOOTING <em>VARIANCE.</em></h2><p>Prior-date shot mix, opponent allowed rates and empirical score uncertainty compared on identical historical games.</p></div><div className="ev2-stamp"><small>STATUS</small><strong>RESEARCH</strong><span>No live promotion</span></div></div></div>
 {!loaded?<p className="ev2-empty">Reading historical evidence…</p>:!data||!v||!h?<p className="ev2-empty">Verified benchmark unavailable.</p>:<div className="ev2-content">
 <label>Training venue <select value={regime} onChange={e=>setRegime(e.target.value)}><option value="masked">Masked</option><option value="known">Known</option></select></label>
 <p>{h.games.toLocaleString()} paired games. Development-selected shot mean weight {v.selectedConfig[0]}, adaptive variance weight {v.selectedConfig[1]}, SD multiplier {v.selectedConfig[2]}. Historical gate: {data.historicalGate?"passed":"not met"}.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>METRIC</th><th>FIXED SCORE</th><th>SELECTED</th></tr></thead><tbody>{(["brier","logLoss","marginMAE","totalMAE","marginCRPS","totalCRPS","marginCoverage50","totalCoverage50","marginCoverage90","totalCoverage90","marginWidth90","totalWidth90"] as const).map(k=><tr key={k}><td>{k}</td><td>{f(h.fixed[k])}</td><td>{f(h.selected[k])}</td></tr>)}</tbody></table></div>
 <h3>Win probability <em>ablation.</em></h3><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>COMPARISON</th><th>CONTROL BRIER</th><th>CANDIDATE BRIER</th><th>GAIN</th><th>DATE-BLOCK 95%</th></tr></thead><tbody>{Object.entries({selected:h.winComparison,varianceOnly:h.varianceOnly,meanOnly:h.meanOnly,incrementalVariance:h.incrementalVariance,vsStateSpace:h.stateSpaceReference,vsContext:h.contextReference}).map(([k,c])=>c&&<tr key={k}><td>{k}</td><td>{f(c.baseline.brier)}</td><td>{f(c.candidate.brier)}</td><td>{f(c.gain)}</td><td>{c.dateBlock95?.map(x=>f(x)).join(" to ")??"—"}</td></tr>)}</tbody></table></div>
 <h3>Season <em>stability.</em></h3><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>SEASON</th><th>GAMES</th><th>BRIER GAIN</th><th>MARGIN CRPS</th><th>TOTAL CRPS</th></tr></thead><tbody>{v.bySeason.map(y=><tr key={y.season}><td>{y.season}</td><td>{y.games}</td><td>{f(y.winComparison.gain)}</td><td>{f(y.selected.marginCRPS)}</td><td>{f(y.selected.totalCRPS)}</td></tr>)}</tbody></table></div>
 <p className="ev2-footnote">{data.policy}</p></div>}
 </section><PossessionSimulationEvidence/></>
}
