"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Metrics={games:number;brier:number|null;logLoss:number|null;accuracy:number|null;ece:number|null};
type Comparison={model:string;baseline:string;pairedGames:number;baselineMetrics:Metrics;candidateMetrics:Metrics;brierGain:number|null;dateBlockGain95:number[]|null};
type Summary={games:number;commonGames:number;common:Record<string,Metrics>;comparisons:Comparison[];factorEligible:Comparison;earlySeasonPrior:Comparison;priorSensitivity:Comparison[];score:{games:number;marginError:number|null;totalError:number|null;marginCovered:number|null;totalCovered:number|null}};
type Report={schemaVersion:number;status:string;generatedAtUtc:string;holdoutSeasons:number[];overall:Summary;bySeason:(Summary&{season:number})[];sourceAudit:{season:number;matchedGames?:number;sourceGames?:number;status:string;boxAudit?:{completePairs:number;coverage:number}}[];automaticPromotion:boolean;policy:string};
const fmt=(x:number|null|undefined,d=4)=>x==null?"—":x.toFixed(d);
const pct=(x:number|null|undefined)=>x==null?"—":(x*100).toFixed(1)+"%";
const labels:Record<string,string>={elo2:"Elo 2.0 / verified prior",scoreOnly:"Elo 3.0 score only",efficiency:"Elo 3.0 efficiency",fourFactors:"Elo 3.0 Four Factors",carryover:"Four Factors + 55% carryover",scoreDistribution:"Possession score distribution",prior25:"25% carryover",prior80:"80% carryover"};
export default function MarchHoldoutEvidence(){
 const [r,setR]=useState<Report|null>(null),[loaded,setLoaded]=useState(false),[year,setYear]=useState("all");
 useEffect(()=>{let active=true;fetch(base+"/research/march-holdouts.json",{cache:"no-store"}).then(x=>x.ok?x.json():null)
 .then(x=>{if(active&&x?.schemaVersion===1&&x.automaticPromotion===false)setR(x)}).catch(()=>{}).finally(()=>{if(active)setLoaded(true)});return()=>{active=false}},[]);
 const data=year==="all"?r?.overall:r?.bySeason.find(x=>String(x.season)===year);
 const comparison=(c:Comparison)=> <tr key={c.model}><td>{labels[c.model]||c.model}</td><td>{c.pairedGames.toLocaleString()}</td><td>{fmt(c.baselineMetrics.brier)}</td><td>{fmt(c.candidateMetrics.brier)}</td><td>{fmt(c.brierGain)}</td><td>{c.dateBlockGain95?.map(v=>fmt(v)).join(" to ")||"—"}</td></tr>;
 return <section className="ev2" aria-label="Modern historical season holdouts">
 <div className="ev2-head"><div className="ev2-eyebrow">HISTORICAL RESEARCH / MODERN NCAA BOX SCORES</div><div className="ev2-title-row"><div><h2>TEST THE <em>NEW SIGNALS.</em></h2><p>Separate date-frozen holdouts test the value of verified carryover, Four Factors and score uncertainty on earlier seasons. These are not public first-published picks.</p></div><div className="ev2-stamp"><small>PRODUCTION</small><strong>UNCHANGED</strong><span>Research only</span></div></div></div>
 {!loaded?<p className="ev2-empty">Reading historical evidence…</p>:!r?<p className="ev2-empty">Modern historical report not published.</p>:<>
 <div className="ev2-stat-strip"><div><small>HOLDOUT SEASONS</small><strong>{r.holdoutSeasons.join(" / ")||"—"}</strong><span>2024 warmup</span></div><div><small>PAIRED GAME RECORDS</small><strong>{r.overall.games.toLocaleString()}</strong></div><div><small>COMMON COHORT</small><strong>{r.overall.commonGames.toLocaleString()}</strong></div><div><small>STATUS</small><strong>{r.status}</strong><span>Never automatic promotion</span></div></div>
 <div className="ev2-content"><h3>Source <em>coverage.</em></h3><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>SEASON</th><th>IDENTITY MATCHED</th><th>PAIRED NATIVE BOXES</th><th>COVERAGE</th><th>STATUS</th></tr></thead><tbody>{r.sourceAudit.map((a,i)=><tr key={a.season+":"+i}><td>{a.season}</td><td>{a.matchedGames??"—"} / {a.sourceGames??"—"}</td><td>{a.boxAudit?.completePairs??"—"}</td><td>{pct(a.boxAudit?.coverage)}</td><td>{a.status}</td></tr>)}</tbody></table></div>
 <label>Evaluation season <select aria-label="Modern holdout season" value={year} onChange={e=>setYear(e.target.value)}><option value="all">All holdouts</option>{r.bySeason.map(x=><option key={x.season}>{x.season}</option>)}</select></label>
 {data&&data.games>0?<><h3>Common cohort <em>leaderboard.</em></h3><p>{data.commonGames.toLocaleString()} identical games; smaller Brier and log loss are better.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>MODEL</th><th>BRIER</th><th>LOG LOSS</th><th>ACCURACY</th><th>ECE</th></tr></thead><tbody>{Object.entries(data.common).sort((a,b)=>(a[1].brier??Infinity)-(b[1].brier??Infinity)).map(([k,m])=><tr key={k}><td>{labels[k]||k}</td><td>{fmt(m.brier)}</td><td>{fmt(m.logLoss)}</td><td>{pct(m.accuracy)}</td><td>{fmt(m.ece)}</td></tr>)}</tbody></table></div>
 <h3>Incremental value <em>vs efficiency.</em></h3><p>Positive Brier gain favors the candidate. Each row has its own explicit matched denominator.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>MODEL</th><th>GAMES</th><th>BASELINE BRIER</th><th>CANDIDATE BRIER</th><th>GAIN</th><th>DATE-BLOCK 95% CI</th></tr></thead><tbody>{data.comparisons.map(comparison)}</tbody></table></div>
 <p>Factor-ready games: {data.factorEligible.pairedGames} · Four Factors gain {fmt(data.factorEligible.brierGain)}. Early-season carryover vs neutral-prior Four Factors: {data.earlySeasonPrior.pairedGames} games · gain {fmt(data.earlySeasonPrior.brierGain)}.</p>
 <h3>Prior <em>sensitivity.</em></h3><p>Exploratory fixed carryover scales vs no carryover; no winner automatically selected.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>SCALE</th><th>GAMES</th><th>BASELINE</th><th>CANDIDATE</th><th>GAIN</th><th>95% CI</th></tr></thead><tbody>{data.priorSensitivity.map(comparison)}</tbody></table></div>
 <h3>Score <em>distribution validation.</em></h3><p>{data.score.games} tested games · margin MAE {fmt(data.score.marginError,2)} · total MAE {fmt(data.score.totalError,2)} · nominal 90% margin coverage {pct(data.score.marginCovered)} · total coverage {pct(data.score.totalCovered)}.</p></>:<p>No eligible season holdouts yet.</p>}
 <p className="ev2-footnote">{r.policy} Generated {r.generatedAtUtc}.</p></div></>}
 </section>
}
