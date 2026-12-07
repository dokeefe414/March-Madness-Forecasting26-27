"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Dist={games:number;marginMAE:number;totalMAE:number;marginCRPS:number;totalCRPS:number;marginCoverage90:number;totalCoverage90:number;marginWidth90:number;totalWidth90:number};
type Comparison={gain:number;dateBlock95:number[]|null;baseline:{brier:number};candidate:{brier:number}};
type Summary={games:number;distributions:Record<string,Dist>;comparisons:Record<string,Comparison>};
type Report={schemaVersion:number;modelVersion:string;automaticPromotion:boolean;drawsPerGame:number;blendWeight:number;winGate:boolean;scoreGate:boolean;historicalGate:boolean;holdout:Summary;bySeason:({season:number}&Summary)[];policy:string};
const f=(v:number)=>v.toFixed(4);
export default function PossessionSimulationEvidence(){
 const [d,setD]=useState<Report|null>(null),[loaded,setLoaded]=useState(false);
 useEffect(()=>{let active=true;fetch(base+"/research/possession-simulation.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(x=>{if(active&&x?.schemaVersion===1&&x.modelVersion==="possession-simulator-v1"&&x.automaticPromotion===false&&x.holdout?.comparisons)setD(x)}).catch(()=>{}).finally(()=>{if(active)setLoaded(true)});return()=>{active=false}},[]);
 return <section className="ev2" aria-label="Possession simulation research"><div className="ev2-head"><div className="ev2-eyebrow">GENERATIVE BASKETBALL / HISTORICAL BENCHMARK</div><div className="ev2-title-row"><div><h2>POSSESSION <em>SIMULATION.</em></h2><p>Synthetic turnovers, shots, free throws, rebound continuations and shared tempo. Matched analytical and matchup model controls.</p></div><div className="ev2-stamp"><small>STATUS</small><strong>RESEARCH</strong><span>No production change</span></div></div></div>
 {!loaded?<p className="ev2-empty">Checking simulation evidence…</p>:!d?<p className="ev2-empty">Historical benchmark unavailable; no simulation improvement claimed.</p>:<div className="ev2-content"><p>{d.holdout.games.toLocaleString()} matched games · {d.drawsPerGame} simulations per game · selected blend weight {(d.blendWeight*100).toFixed(0)}%. Win gate {d.winGate?"passed":"not met"}; score gate {d.scoreGate?"passed":"not met"}.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>MODEL</th><th>MARGIN CRPS</th><th>TOTAL CRPS</th><th>MARGIN 90% COVERAGE</th><th>TOTAL 90% COVERAGE</th></tr></thead><tbody>{Object.entries(d.holdout.distributions).map(([k,v])=><tr key={k}><td>{k}</td><td>{f(v.marginCRPS)}</td><td>{f(v.totalCRPS)}</td><td>{(100*v.marginCoverage90).toFixed(1)}%</td><td>{(100*v.totalCoverage90).toFixed(1)}%</td></tr>)}</tbody></table></div>
 <h3>Matched win <em>comparisons.</em></h3><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>COMPARISON</th><th>BASE BRIER</th><th>NEW BRIER</th><th>GAIN</th><th>95% DATE-BLOCK CI</th></tr></thead><tbody>{Object.entries(d.holdout.comparisons).map(([k,v])=><tr key={k}><td>{k}</td><td>{f(v.baseline.brier)}</td><td>{f(v.candidate.brier)}</td><td>{f(v.gain)}</td><td>{v.dateBlock95?.map(f).join(" to ")??"—"}</td></tr>)}</tbody></table></div>
 <p className="ev2-footnote">{d.policy}</p></div>}</section>
}
