"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Metrics={games:number;brier:number|null;accuracy:number|null;logLoss:number|null;ece:number|null};
type Comp={pairedGames:number;baselineMetrics:Metrics;candidateMetrics:Metrics;brierGain:number|null;dateBlockGain95:number[]|null};
type Report={schemaVersion:number;modelVersion:string;gridSize:number;selectedConfig:number[];developmentGames:number;checkGames:number;neutralComparison:Comp;priorComparison:Comp;researchEligible:boolean;automaticPromotion:boolean;policy:string};
type Team={teamId:string;name:string;rank:number;originalRank:number;rating:number;originalRating:number;rankChange:number;wins:number;losses:number;verifiedPrior:boolean;divisionIConfirmed:boolean;adjustedNet100:number|null;components:{prior:number;sos:number;efficiency:number;rawElo:number;form:number;fourFactors:number}};
type Current={schemaVersion:number;modelVersion:string;retrievedAtUtc:string;lastGameDate:string;sourceGames:number;pairedBoxes:number;verifiedPriors:number;teams:Team[];selectedConfig:number[];historicalResearchEligible:boolean;automaticPromotion:boolean};
const f=(v:number|null|undefined,n=4)=>v==null?"—":v.toFixed(n);
const pct=(v:number|null|undefined)=>v==null?"—":(100*v).toFixed(2)+"%";
export default function MarchResponsiveEvidence(){
 const [report,setReport]=useState<Report|null>(null),[current,setCurrent]=useState<Current|null>(null),[loaded,setLoaded]=useState(false),[search,setSearch]=useState(""),[all,setAll]=useState(false);
 useEffect(()=>{let active=true;const load=(p:string)=>fetch(base+p,{cache:"no-store"}).then(r=>r.ok?r.json():null).catch(()=>null);
 Promise.all([load("/research/march-responsive.json"),load("/current/elo-responsive-teams.json"),load("/current/2027.json")]).then(([r,c,src])=>{if(!active)return;
 if(r?.schemaVersion===1&&r.modelVersion==="elo3-responsive-v1"&&r.automaticPromotion===false){setReport(r);
 if(c?.schemaVersion===1&&c.modelVersion===r.modelVersion&&c.retrievedAtUtc===src?.retrievedAtUtc&&c.lastGameDate===src?.lastGameDate&&c.automaticPromotion===false&&JSON.stringify(c.selectedConfig)===JSON.stringify(r.selectedConfig)&&Array.isArray(c.teams)&&Array.isArray(src?.teams)&&c.teams.length===src.teams.length)setCurrent(c);}
 setLoaded(true)});return()=>{active=false}},[]);
 const rows=(current?.teams??[]).filter(t=>(all||t.divisionIConfirmed)&&t.name.toLowerCase().includes(search.toLowerCase())).slice(0,search?100:25);
 const comps=report?[["Neutral-prior Elo 3.0",report.neutralComparison],["Verified-prior Elo 3.0",report.priorComparison]] as const:[];
 return <section className="ev2" aria-label="Responsive Elo ranking research">
 <div className="ev2-head"><div className="ev2-eyebrow">MARCH 2027 / RATING RESPONSIVENESS</div><div className="ev2-title-row"><div><h2>REWARD <em>QUALITY WINS.</em></h2><p>A versioned challenger measures margin surprise, stronger opponent adjustment and verified preseason strength. No school-specific weights. Historically checked responsive ratings can be displayed on both ranking pages; the active game forecasts remain unchanged.</p></div><div className="ev2-stamp"><small>MODEL</small><strong>RESPONSIVE ELO</strong><span>Display only / no forecast promotion</span></div></div></div>
 {!loaded?<p className="ev2-empty">Reading responsive rating evidence…</p>:!report?<p className="ev2-empty">No validated research report published.</p>:<>
 <div className="ev2-stat-strip"><div><small>CONFIGURATIONS</small><strong>{report.gridSize}</strong></div><div><small>2026 CHECK GAMES</small><strong>{report.checkGames.toLocaleString()}</strong></div><div><small>GAIN VS VERIFIED PRIOR ELO</small><strong>{f(report.priorComparison.brierGain)}</strong></div><div><small>RESEARCH GATE</small><strong>{report.researchEligible?"Passed":"Not met"}</strong><span>No prediction promotion</span></div></div>
 <div className="ev2-content"><p>2025-selected K {report.selectedConfig[0]} · margin response {report.selectedConfig[1]} · smooth efficiency bound {report.selectedConfig[2]} · carryover {pct(report.selectedConfig[3])}.</p>
 <h3>Historical <em>matched comparisons.</em></h3><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>CONTROL</th><th>GAMES</th><th>CONTROL BRIER</th><th>RESPONSIVE BRIER</th><th>GAIN</th><th>95% DATE-BLOCK CI</th></tr></thead><tbody>{comps.map(([label,c])=><tr key={label}><td>{label}</td><td>{c.pairedGames}</td><td>{f(c.baselineMetrics.brier)}</td><td>{f(c.candidateMetrics.brier)}</td><td>{f(c.brierGain)}</td><td>{c.dateBlockGain95?.map(x=>f(x)).join(" to ")||"—"}</td></tr>)}</tbody></table></div>
 <h3>Current <em>ranking comparison.</em></h3>{!current?<p>Current source comparison unavailable or out of sync.</p>:<><p>{current.sourceGames} source games · {current.pairedBoxes} paired boxes · {current.verifiedPriors} verified priors · through {current.lastGameDate}. Ranks use the full shared source cohort; D-I filter only changes visible rows.</p>
 <label>Search teams <input aria-label="Search responsive rankings" value={search} onChange={e=>setSearch(e.target.value)}/></label> <label><input type="checkbox" checked={all} onChange={e=>setAll(e.target.checked)}/> Include all source teams</label>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>TEAM</th><th>RECORD</th><th>ORIGINAL RANK</th><th>CANDIDATE RANK</th><th>CHANGE</th><th>OLD ELO</th><th>RESPONSIVE</th><th>PRIOR</th><th>SOS</th><th>EFFICIENCY</th></tr></thead><tbody>{rows.map(t=><tr key={t.teamId}><td>{t.name}</td><td>{t.wins}–{t.losses}</td><td>{t.originalRank}</td><td>{t.rank}</td><td>{t.rankChange>0?"+":""}{t.rankChange}</td><td>{f(t.originalRating,1)}</td><td>{f(t.rating,1)}</td><td>{f(t.components.prior,1)}{t.verifiedPrior?"":" (neutral)"}</td><td>{f(t.components.sos,1)}</td><td>{f(t.components.efficiency,1)}</td></tr>)}</tbody></table></div></>}
 <p className="ev2-footnote">{report.policy} This retrospective result cannot establish superiority on 2027 first-published predictions.</p></div></>}
 </section>
}
