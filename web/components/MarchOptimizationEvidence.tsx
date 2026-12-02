"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Score={config:number[];games:number;brier:number;accuracy:number;logLoss:number;ece:number;marginError:number;totalError:number;marginCovered:number;totalCovered:number};
type Report={schemaVersion:number;status:string;modelVersion:string;selectionSeason:number;checkSeason:number;gridSize:number;selectedConfig:number[];configId:string;developmentGames:number;developmentTop10:Score[];developmentDefault:Score;validation:{default:Score;selected:Score;comparison:{brierGain:number;dateBlockGain95:number[]|null}};prospectiveEligible:boolean;automaticPromotion:boolean;policy:string};
type Forward={optimizedScoreComparison?:{pairedGames:number;optimized:{brier:number|null};original:{brier:number|null};brierGain:number|null}};
const fmt=(n:number|null|undefined,d=4)=>n==null?"—":n.toFixed(d);
const pct=(n:number|null|undefined)=>n==null?"—":(n*100).toFixed(2)+"%";
export default function MarchOptimizationEvidence(){
 const [r,setR]=useState<Report|null>(null),[forward,setForward]=useState<Forward|null>(null),[loaded,setLoaded]=useState(false);
 useEffect(()=>{let live=true;const get=(p:string)=>fetch(base+p,{cache:"no-store"}).then(r=>r.ok?r.json():null).catch(()=>null);
 Promise.all([get("/research/march-score-optimization.json"),get("/current/march-forward.json")]).then(([r,f])=>{if(!live)return;if(r?.schemaVersion===1&&r.automaticPromotion===false)setR(r);setForward(f);setLoaded(true)});return()=>{live=false}},[]);
 const live=forward?.optimizedScoreComparison;
 return <section className="ev2" aria-label="Score model chronological optimization">
 <div className="ev2-head"><div className="ev2-eyebrow">MARCH 2027 / SCORE MODEL DEVELOPMENT</div><div className="ev2-title-row"><div><h2>OPTIMIZE <em>THE SCORE MODEL.</em></h2><p>One configuration selected on 2025, checked on 2026, and frozen for future first picks. This is not a claim of live superiority.</p></div><div className="ev2-stamp"><small>PRODUCTION</small><strong>UNCHANGED</strong><span>Versioned shadow only</span></div></div></div>
 {!loaded?<p className="ev2-empty">Reading pinned optimization…</p>:!r?<p className="ev2-empty">No pinned optimization report yet.</p>:<>
 <div className="ev2-stat-strip"><div><small>CONFIGURATIONS</small><strong>{r.gridSize}</strong><span>{r.developmentGames} development games</span></div><div><small>2026 BRIER GAIN</small><strong>{fmt(r.validation.comparison.brierGain)}</strong><span>vs original score model</span></div><div><small>PROSPECTIVE STATUS</small><strong>{r.prospectiveEligible?"Eligible":"Withheld"}</strong><span>Research only</span></div><div><small>LIVE MATCHED FINALS</small><strong>{live?.pairedGames??0}</strong><span>Never backfilled</span></div></div>
 <div className="ev2-content"><h3>Locked <em>configuration.</em></h3><p>Initial possession regularizer {r.selectedConfig[0]} · evidence shrinkage {r.selectedConfig[1]} · uncertainty scale {r.selectedConfig[2]} · historical Elo blend {pct(r.selectedConfig[3])}. ID {r.configId}.</p>
 <h3>2026 <em>chronological check.</em></h3><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>MODEL</th><th>GAMES</th><th>BRIER</th><th>ACCURACY</th><th>LOG LOSS</th><th>ECE</th><th>MARGIN MAE</th><th>TOTAL MAE</th><th>90% MARGIN COVERAGE</th></tr></thead><tbody>{[["Original",r.validation.default],["Selected",r.validation.selected]].map(([name,s])=>{const m=s as Score;return <tr key={name as string}><td>{name as string}</td><td>{m.games}</td><td>{fmt(m.brier)}</td><td>{pct(m.accuracy)}</td><td>{fmt(m.logLoss)}</td><td>{fmt(m.ece)}</td><td>{fmt(m.marginError,2)}</td><td>{fmt(m.totalError,2)}</td><td>{pct(m.marginCovered)}</td></tr>})}</tbody></table></div>
 <p>Date-block 95% Brier gain interval: {r.validation.comparison.dateBlockGain95?.map(n=>fmt(n)).join(" to ")||"—"}.</p>
 <h3>2025 <em>selection evidence.</em></h3><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>SHRINKAGE</th><th>MEMORY</th><th>SIGMA</th><th>ELO BLEND</th><th>BRIER</th><th>LOG LOSS</th></tr></thead><tbody>{r.developmentTop10.map(s=><tr key={s.config.join(":")}><td>{s.config[0]}</td><td>{s.config[1]}</td><td>{s.config[2]}</td><td>{pct(s.config[3])}</td><td>{fmt(s.brier)}</td><td>{fmt(s.logLoss)}</td></tr>)}</tbody></table></div>
 <h3>2027 <em>prospective evidence.</em></h3><p>{live?.pairedGames??0} paired verified original first picks · original Brier {fmt(live?.original.brier)} · optimized Brier {fmt(live?.optimized.brier)} · gain {fmt(live?.brierGain)}.</p><p className="ev2-footnote">{r.policy}</p></div></>}
 </section>
}
