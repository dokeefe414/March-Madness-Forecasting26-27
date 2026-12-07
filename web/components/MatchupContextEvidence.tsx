"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Stats={games:number;brier:number|null;accuracy:number|null;logLoss:number|null;ece:number|null};
type Pair={baseline:Stats;candidate:Stats;gain:number|null;dateBlock95:number[]|null};
type Summary={games:number;boxEligibleGames:number;scheduleEligibleGames:number;comparisons:Record<string,Pair>;ensembleVsCombined:Pair;confidence:{band:number[];games:number;expectedFavoriteWin:number;actualFavoriteWin:number;upsetRate:number}[];disagreements:Pair;lowEvidence:Pair};
type Regime={historicalGate:boolean;weights:Record<string,number>;summary:Summary;bySeason:({season:number}&Summary)[]};
type Evidence={schemaVersion:number;modelVersion:string;automaticPromotion:boolean;historicalGate:boolean;regimes:Record<string,Regime>;limitations:string[]};
const f=(n:number|null|undefined)=>n==null?"—":n.toFixed(5);
const pct=(n:number|null|undefined)=>n==null?"—":(100*n).toFixed(1)+"%";
export default function MatchupContextEvidence(){
 const [data,setData]=useState<Evidence|null>(null),[regime,setRegime]=useState("known"),[loaded,setLoaded]=useState(false);
 useEffect(()=>{let active=true;fetch(base+"/research/matchup-context.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(d=>{if(active&&d?.schemaVersion===1&&d.modelVersion==="matchup-context-v1"&&d.automaticPromotion===false&&d.regimes?.known?.summary&&d.regimes?.masked?.summary)setData(d)}).catch(()=>{}).finally(()=>{if(active)setLoaded(true)});return()=>{active=false}},[]);
 const v=data?.regimes[regime],s=v?.summary;
 return <section className="ev2" aria-label="Matchup context historical research">
 <div className="ev2-head"><div className="ev2-eyebrow">MATCHUP INTELLIGENCE / HISTORICAL RESEARCH</div><div className="ev2-title-row"><div><h2>MATCHUP <em>CONTEXT.</em></h2><p>Opponent-adjusted playing styles, persistent score surprise, schedule effects and context-dependent ensemble weights. All evaluated against pinned State-Space 2.0.</p></div><div className="ev2-stamp"><small>STATUS</small><strong>RESEARCH</strong><span>No production change</span></div></div></div>
 {!loaded?<p className="ev2-empty">Reading benchmark…</p>:!data||!v||!s?<p className="ev2-empty">Verified historical report not available. No forecast improvement claimed.</p>:<div className="ev2-content">
 <label>Training venue <select value={regime} onChange={e=>setRegime(e.target.value)}><option value="known">Known venue</option><option value="masked">Masked venue</option></select></label>
 <p>{s.games.toLocaleString()} paired holdout games · {s.boxEligibleGames.toLocaleString()} with three prior boxes per team · {s.scheduleEligibleGames.toLocaleString()} with prior dates for both teams. Combined historical gate: {data.historicalGate?"passed":"not met"}.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>MODEL</th><th>CONTROL BRIER</th><th>CANDIDATE BRIER</th><th>ACCURACY</th><th>GAIN</th><th>95% DATE-BLOCK CI</th></tr></thead><tbody>{Object.entries(s.comparisons).map(([k,p])=><tr key={k}><td>{k}</td><td>{f(p.baseline.brier)}</td><td>{f(p.candidate.brier)}</td><td>{pct(p.candidate.accuracy)}</td><td>{f(p.gain)}</td><td>{p.dateBlock95?.map(f).join(" to ")??"—"}</td></tr>)}</tbody></table></div>
 <h3>Conditional <em>ensemble weights.</em></h3><p>Weight on the full correction; remaining weight is State-Space. Selected on 2019 only.</p><div className="ev2-method-strip">{Object.entries(v.weights).map(([k,w])=><div key={k}><b>{k}</b><span>{pct(w)}</span></div>)}</div>
 <h3>Season <em>robustness.</em></h3><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>SEASON</th><th>GAMES</th><th>ENSEMBLE BRIER GAIN</th></tr></thead><tbody>{v.bySeason.map(y=><tr key={y.season}><td>{y.season}</td><td>{y.games}</td><td>{f(y.comparisons.ensemble.gain)}</td></tr>)}</tbody></table></div>
 <h3>Favorite reliability &amp; <em>upsets.</em></h3><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>CONFIDENCE</th><th>GAMES</th><th>EXPECTED FAVORITE WIN</th><th>ACTUAL FAVORITE WIN</th><th>UPSET RATE</th></tr></thead><tbody>{s.confidence.map(c=><tr key={c.band[0]}><td>{c.band.map(pct).join("–")}</td><td>{c.games}</td><td>{pct(c.expectedFavoriteWin)}</td><td>{pct(c.actualFavoriteWin)}</td><td>{pct(c.upsetRate)}</td></tr>)}</tbody></table></div>
 <p>Winner disagreements: {s.disagreements.candidate.games} games, gain {f(s.disagreements.gain)}. Low prior evidence: {s.lowEvidence.candidate.games} games, gain {f(s.lowEvidence.gain)}.</p>
 <p className="ev2-footnote">{data.limitations.join(" ")}</p></div>}
 </section>
}
