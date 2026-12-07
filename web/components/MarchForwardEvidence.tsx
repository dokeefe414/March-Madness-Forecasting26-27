"use client";
import {useEffect,useState} from "react";
import StateSpaceV2Evidence from "./StateSpaceV2Evidence";
import StateSpaceReview from "./StateSpaceReview";
import CalibrationEvidence from "./CalibrationEvidence";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Metrics={games:number;brier:number|null;logLoss:number|null;accuracy:number|null;ece:number|null};
type Compare={model:string;firstPicks:number;pairedGames:number;pairedDates:number;production:Metrics;candidate:Metrics;brierGain:number|null;dateBlockGain95:number[]|null;winnerDisagreements:number;reviewEligible:boolean};
type Collection={model:string;status:string;firstPicks:number;verified:number;verifiedDates:number;upcoming:number;recentStart:number;awaitingVerification:number;delayedVerification:number;laterOnlyEvents:number;nonFirstCaptureRows:number;captureRowsLast24h:number;remainingGames:number;remainingDates:number;gates:Record<string,boolean>;firstPickConfigs:Record<string,number>};
type ContextPair={pairedGames:number;pairedDates:number;control:Metrics;candidate:Metrics;brierGain:number|null;dateBlock95:number[]|null};
type Report={matchupContextComparison?:ContextPair&{incrementalReviewEligible?:boolean;gates?:Record<string,boolean>;segments?:Record<string,ContextPair>};collectionReadiness?:{models:Collection[];policy:string};schemaVersion:number;generatedAtUtc:string;immutableFirstPicks:number;verifiedFinals:number;comparisons:Compare[];
  fourFactorAblation:{games:number;efficiency:Metrics;factors:Metrics;brierGain:number|null};
  commonCohort:{games:number;models:Record<string,Metrics>};
  scores:{games:number;marginMAE:number|null;totalMAE:number|null;homeMAE:number|null;awayMAE:number|null;margin90Coverage:number|null;total90Coverage:number|null};
  boxCoverage?:{acceptedScoreGames:number;pairedGameBoxes:number;completeFourFactorGames:number};
  historicalIdentity?:{verifiedPriorTeams:number;currentUniqueEspnTeams:number;seasons:{season:number;sourceGames?:number;matchedGames?:number;coverage?:number;eligible:boolean}[]};
  daily:{date:string;production:Metrics;models:Record<string,Metrics>}[];automaticPromotion:boolean};
const num=(x:number|null|undefined,d=4)=>x==null?"—":x.toFixed(d);
const pct=(x:number|null|undefined)=>x==null?"—":(100*x).toFixed(1)+"%";
export default function MarchForwardEvidence(){
 const [data,setData]=useState<Report|null>(null);
 const [loaded,setLoaded]=useState(false);
 const [focus,setFocus]=useState("Elo 3.0 native Four Factors");
 useEffect(()=>{let live=true;fetch(base+"/current/march-forward.json",{cache:"no-store"}).then(r=>r.ok?r.json():null)
 .then(d=>{if(live&&d?.schemaVersion===1&&d.automaticPromotion===false&&Array.isArray(d.comparisons))setData(d)})
 .catch(()=>{}).finally(()=>{if(live)setLoaded(true)});return()=>{live=false}},[]);
 return <section className="ev2" aria-label="March 2027 prospective model competition">
 <div className="ev2-head"><div className="ev2-eyebrow">MARCH 2027 / IMMUTABLE FIRST PICKS</div>
 <div className="ev2-title-row"><div><h2>THE MODEL <em>COMPETITION.</em></h2>
 <p>New native Four Factors, verified season identities, score uncertainty and adaptive model weighting compete without changing production picks. Every comparison uses the same originally archived games.</p></div>
 <div className="ev2-stamp"><small>ACTIVE PREDICTOR</small><strong>UNCHANGED</strong><span>Manual review only</span></div></div></div>
 {!loaded?<p role="status" className="ev2-empty">Reading daily model evidence…</p>:!data?<p role="status" className="ev2-empty">March research report not published yet. No performance is assumed.</p>:<>
 <div className="ev2-stat-strip">
 <div><small>COMPLETE NATIVE FACTOR GAMES</small><strong>{data.boxCoverage?.completeFourFactorGames??"—"}</strong><span>{data.boxCoverage?.pairedGameBoxes??"—"} paired boxes</span></div>
 <div><small>VERIFIED HISTORICAL PRIORS</small><strong>{data.historicalIdentity?.verifiedPriorTeams??"—"}</strong><span>Season-specific source identities</span></div>
 <div><small>VERIFIED FIRST PICKS</small><strong>{data.verifiedFinals}</strong><span>{data.immutableFirstPicks} originally captured</span></div>
 <div><small>FACTOR ABLATION FINALS</small><strong>{data.fourFactorAblation.games}</strong><span>Same games, efficiency vs factors</span></div></div>
 <div className="ev2-content"><h3>Paired <em>forward evidence.</em></h3>
 <p>Positive Brier gain favors the challenger. A row with zero settled games is collecting evidence, not a perfect score. Date-block intervals quantify sampling uncertainty; comparisons use different available cohorts.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>MODEL</th><th>FIRST PICKS</th><th>SETTLED / DAYS</th><th>PROD. BRIER</th><th>MODEL BRIER</th><th>LOG LOSS</th><th>ACCURACY</th><th>ECE</th><th>GAIN / 95% CI</th><th>DISAGREE</th><th>REVIEW</th></tr></thead><tbody>
 {data.comparisons.map(c=><tr key={c.model}><td>{c.model}</td><td>{c.firstPicks}</td><td>{c.pairedGames} / {c.pairedDates}</td><td>{num(c.production.brier)}</td><td>{num(c.candidate.brier)}</td><td>{num(c.candidate.logLoss)}</td><td>{pct(c.candidate.accuracy)}</td><td>{num(c.candidate.ece)}</td><td>{num(c.brierGain)} / {c.dateBlockGain95?.map(v=>num(v)).join(" to ")||"—"}</td><td>{c.winnerDisagreements}</td><td>{c.reviewEligible?"Review only":"Collecting"}</td></tr>)}</tbody></table></div>
 <p className="ev2-footnote">Manual review requires at least 150 paired finals, 20 dates, gain ≥ .002, positive lower interval, and calibration/log-loss checks. Never auto-promotes.</p>
 {data.collectionReadiness&&<><h3>Evidence <em>collection status.</em></h3><p>Why can a model have many captures but no scored first picks? An event's earliest archived pick is the only eligible forecast. Later captures are never backfilled. Past starts with no verified result are not counted as losses.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>MODEL</th><th>ELIGIBLE FIRST</th><th>VERIFIED / DATES</th><th>UPCOMING</th><th>STARTED / AWAITING</th><th>DELAYED &gt;48H</th><th>LATER ONLY EVENTS</th><th>NON-FIRST ROWS</th><th>REMAINING GAMES / DATES</th><th>STATUS</th></tr></thead><tbody>{data.collectionReadiness.models.map(m=><tr key={m.model}><td>{m.model}</td><td>{m.firstPicks}</td><td>{m.verified} / {m.verifiedDates}</td><td>{m.upcoming}</td><td>{m.recentStart+m.awaitingVerification}</td><td>{m.delayedVerification}</td><td>{m.laterOnlyEvents}</td><td>{m.nonFirstCaptureRows}</td><td>{m.remainingGames} / {m.remainingDates}</td><td>{m.status.replaceAll("-"," ")}</td></tr>)}</tbody></table></div>
 <p className="ev2-footnote">{data.collectionReadiness.policy}</p></>}
 {data.matchupContextComparison&&<><h3>Matchup context <em>matched control.</em></h3><p>{data.matchupContextComparison.pairedGames} independently settled original forecasts. Masked State-Space Brier {num(data.matchupContextComparison.control.brier)} · context ensemble {num(data.matchupContextComparison.candidate.brier)} · gain {num(data.matchupContextComparison.brierGain)}. Date-block interval {data.matchupContextComparison.dateBlock95?.map(v=>num(v)).join(" to ")??"—"}. Incremental review: {data.matchupContextComparison.incrementalReviewEligible?"eligible":"not yet eligible"}. No automatic promotion.</p>
 {data.matchupContextComparison.segments&&<div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>MATCHED SEGMENT</th><th>GAMES / DATES</th><th>CONTROL BRIER</th><th>MODEL BRIER</th><th>GAIN</th></tr></thead><tbody>{Object.entries(data.matchupContextComparison.segments).map(([k,v])=><tr key={k}><td>{k}</td><td>{v.pairedGames} / {v.pairedDates}</td><td>{num(v.control.brier)}</td><td>{num(v.candidate.brier)}</td><td>{num(v.brierGain)}</td></tr>)}</tbody></table></div>}
 <p className="ev2-footnote">Additional matchup review requires 150 matched finals, 20 dates, gain ≥ .001 versus its own masked control, positive lower date-block interval, non-worse log loss and ECE tolerance .005.</p></>}
 <h3>Four Factors <em>ablation.</em></h3><p>{data.fourFactorAblation.games} matched original forecasts. Efficiency Brier {num(data.fourFactorAblation.efficiency.brier)} · factor Brier {num(data.fourFactorAblation.factors.brier)} · gain {num(data.fourFactorAblation.brierGain)}.</p>
 <h3>Common-cohort <em>leaderboard.</em></h3><p>{data.commonCohort.games} identical verified finals with all core new candidates present.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>MODEL</th><th>BRIER</th><th>ACCURACY</th><th>LOG LOSS</th></tr></thead><tbody>{Object.entries(data.commonCohort.models).sort((a,b)=>(a[1].brier??Infinity)-(b[1].brier??Infinity)).map(([k,m])=><tr key={k}><td>{k}</td><td>{num(m.brier)}</td><td>{pct(m.accuracy)}</td><td>{num(m.logLoss)}</td></tr>)}</tbody></table></div>
 <h3>Score forecast <em>quality.</em></h3><div className="ev2-method-strip"><div><b>VERIFIED SCORE PROJECTIONS</b><span>{data.scores.games}</span></div><div><b>MARGIN MAE / TOTAL MAE</b><span>{num(data.scores.marginMAE,2)} / {num(data.scores.totalMAE,2)}</span></div><div><b>HOME / AWAY MAE</b><span>{num(data.scores.homeMAE,2)} / {num(data.scores.awayMAE,2)}</span></div><div><b>90% INTERVAL COVERAGE</b><span>{pct(data.scores.margin90Coverage)} margin / {pct(data.scores.total90Coverage)} total</span></div></div>
 <h3>Historical <em>identity audit.</em></h3>
 {data.historicalIdentity?.seasons?.map(y=><p key={y.season}>{y.season}: {y.matchedGames??0} / {y.sourceGames??0} linked games ({pct(y.coverage)}) — {y.eligible?"eligible source season":"withheld"}</p>)}
 {!data.historicalIdentity&&<p>Historical identity source not available.</p>}
 <h3>Daily <em>research monitor.</em></h3><label>Candidate <select aria-label="March daily candidate" value={focus} onChange={e=>setFocus(e.target.value)}>{data.comparisons.map(c=><option key={c.model}>{c.model}</option>)}</select></label>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>DATE</th><th>ALL PRODUCTION FINALS</th><th>CANDIDATE FINALS</th><th>CANDIDATE BRIER</th><th>ACCURACY</th><th>LOG LOSS</th></tr></thead><tbody>{[...data.daily].reverse().map(d=><tr key={d.date}><td>{d.date}</td><td>{d.production.games}</td><td>{d.models[focus]?.games??0}</td><td>{num(d.models[focus]?.brier)}</td><td>{pct(d.models[focus]?.accuracy)}</td><td>{num(d.models[focus]?.logLoss)}</td></tr>)}</tbody></table></div>
 <p className="ev2-footnote">Generated {data.generatedAtUtc}. Repeated snapshots cannot backfill earlier first picks. Daily counts are descriptive, not an unpaired performance comparison.</p>
 </div></>}
 <CalibrationEvidence/>
 <StateSpaceReview/>
 <StateSpaceV2Evidence/>
 </section>
}
