"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Compare={gain:number|null;dateBlock95:number[]|null;baseline:{brier:number|null;games:number};candidate:{brier:number|null}};
type Summary={games:number;eligible:number;independentVsContext:Compare;graphVsContext:Compare;graphVsIndependent:Compare};
type Selection={penalty:number;halfLife:number|null;weight:number};
type Report={schemaVersion:number;modelVersion:string;automaticPromotion:boolean;historicalGate:boolean;gates:Record<string,boolean>;graphIncrementalGate:boolean;selected:Record<string,Selection>;holdout:Summary;segments:Record<string,Summary>;bySeason:({season:number}&Summary)[];policy:string};
const n=(x:number|null|undefined)=>x==null?"—":x.toFixed(5);
export default function ResidualGraphEvidence(){
 const [data,setData]=useState<Report|null>(null),[loaded,setLoaded]=useState(false);
 useEffect(()=>{let active=true;fetch(base+"/research/residual-graph.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(x=>{if(active&&x?.schemaVersion===1&&x.modelVersion==="opponent-residual-graph-v1"&&x.automaticPromotion===false&&x.holdout?.graphVsContext)setData(x)}).catch(()=>{}).finally(()=>{if(active)setLoaded(true)});return()=>{active=false}},[]);
 return <section className="ev2" aria-label="Opponent-linked team residual calibration"><div className="ev2-head"><div className="ev2-eyebrow">TEAM STRENGTH / RESIDUAL RESEARCH</div><div className="ev2-title-row"><div><h2>RESIDUAL <em>GRAPH.</em></h2><p>Can persistent probability bias be corrected after accounting for which opponents each team faced?</p></div><div className="ev2-stamp"><small>STATUS</small><strong>RESEARCH</strong><span>Frozen matchup control</span></div></div></div>
 {!loaded?<p className="ev2-empty">Reading historical evidence…</p>:!data?<p className="ev2-empty">Benchmark unavailable; no improvement claimed.</p>:<div className="ev2-content">
 <p>{data.holdout.games.toLocaleString()} matched games; {data.holdout.eligible.toLocaleString()} eligible for a residual correction. Historical gate {data.historicalGate?"passed":"not met"}. Graph incremental gate {data.graphIncrementalGate?"passed":"not met"}.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>CORRECTION</th><th>RIDGE</th><th>HALF-LIFE</th><th>BLEND</th><th>GATE</th></tr></thead><tbody>{Object.entries(data.selected).map(([k,v])=><tr key={k}><td>{k}</td><td>{v.penalty}</td><td>{v.halfLife??"No decay"}</td><td>{(100*v.weight).toFixed(0)}%</td><td>{data.gates[k]?"passed":"not met"}</td></tr>)}</tbody></table></div>
 <h3>Matched <em>comparisons.</em></h3><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>COMPARISON</th><th>CONTROL BRIER</th><th>CANDIDATE BRIER</th><th>GAIN</th><th>95% DATE BLOCK</th></tr></thead><tbody>{(["independentVsContext","graphVsContext","graphVsIndependent"] as const).map(k=>{const c=data.holdout[k];return <tr key={k}><td>{k}</td><td>{n(c.baseline.brier)}</td><td>{n(c.candidate.brier)}</td><td>{n(c.gain)}</td><td>{c.dateBlock95?.map(n).join(" to ")??"—"}</td></tr>})}</tbody></table></div>
 <h3>Segment and season <em>stability.</em></h3><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>SEGMENT</th><th>GAMES</th><th>INDEPENDENT GAIN</th><th>GRAPH GAIN</th><th>GRAPH VS SIMPLE</th></tr></thead><tbody>{[...Object.entries(data.segments),...data.bySeason.map(v=>[String(v.season),v] as [string,Summary])].map(([k,v])=><tr key={k}><td>{k}</td><td>{v.games}</td><td>{n(v.independentVsContext.gain)}</td><td>{n(v.graphVsContext.gain)}</td><td>{n(v.graphVsIndependent.gain)}</td></tr>)}</tbody></table></div>
 <p className="ev2-footnote">{data.policy}</p></div>}</section>
}
