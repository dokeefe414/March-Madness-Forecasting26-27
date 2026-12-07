"use client";
import {useEffect,useState} from "react";
import type {RatingsDataset} from "../lib/models";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Stats={games:number;brier:number;logLoss:number;accuracy:number;ece:number};
type Comparison={baseline:Stats;candidate:Stats;gain:number;dateBlock95:number[]|null};
type Historical={schemaVersion:number;modelVersion:string;status:string;automaticPromotion:boolean;historicalGate:boolean;selectedConfig:number[];development:{config:number[];objective:number}[];holdout:Record<string,Comparison>;bySeason:({season:number}&Record<string,unknown>)[];policy:string};
type HomeEvidence={modelVersion:string;historicalGate:boolean;selectedShrinkage:number;automaticPromotion:boolean;holdout:Record<string,Comparison>};
type Team={teamId:string;name:string;mean:number;sd:number;games:number;priorVerified:boolean};
type Current={schemaVersion:number;modelVersion:string;status:string;automaticPromotion:boolean;ratingRetrievedAtUtc:string;lastGameDate:string;sourceGames:number;venueCounts:Record<string,number>;priorTeams:number;config:number[];teams:Team[];policy:string};
const f=(n:number)=>n.toFixed(5);
export default function StateSpaceV2Evidence(){
 const [he,setHE]=useState<HomeEvidence|null>(null);
 const [h,setH]=useState<Historical|null>(null),[c,setC]=useState<Current|null>(null),[loaded,setLoaded]=useState(false),[home,setHome]=useState(""),[away,setAway]=useState(""),[venue,setVenue]=useState("neutral");
 useEffect(()=>{let active=true;const fetchJson=(path:string)=>fetch(base+path,{cache:"no-store"}).then(r=>r.ok?r.json():null).catch(()=>null);
 Promise.all([fetchJson("/research/state-space-v2.json"),fetchJson("/current/state-space-v2.json"),fetchJson("/current/2027.json"),fetchJson("/research/team-home-court.json")]).then(([a,b,data,e]:[Historical|null,Current|null,RatingsDataset|null,HomeEvidence|null])=>{
 if(!active)return;
 if(a?.schemaVersion!==1||a.modelVersion!=="venue-state-space-v2"||a.automaticPromotion!==false||a.status!=="ready"||a.development?.length!==32||a.selectedConfig?.length!==5)return;
 setH(a);
 if(e?.modelVersion==="team-home-court-v1"&&e.automaticPromotion===false&&e.holdout?.knownHome&&e.holdout?.maskedHome)setHE(e);
 if(a.historicalGate&&b?.schemaVersion===1&&b.modelVersion===a.modelVersion&&b.automaticPromotion===false&&b.status==="ready"&&b.config.join(",")===a.selectedConfig.join(",")&&data&&b.ratingRetrievedAtUtc===data.retrievedAtUtc&&b.lastGameDate===data.lastGameDate&&Array.isArray(b.teams)){
 const source=new Map(data.teams.map(t=>[t.teamId,t.name]));
 if(b.teams.length>1&&new Set(b.teams.map(t=>t.teamId)).size===b.teams.length&&b.teams.every(t=>source.get(t.teamId)===t.name&&Number.isFinite(t.mean)&&Number.isFinite(t.sd)&&t.sd>0)){setC(b);setHome(b.teams[0].teamId);setAway(b.teams[1].teamId)}
 }
 }).finally(()=>{if(active)setLoaded(true)});return()=>{active=false}},[]);
 const x=c?.teams.find(t=>t.teamId===home),y=c?.teams.find(t=>t.teamId===away);
 const p=x&&y&&c&&home!==away?1/(1+10**(-(x.mean-y.mean+(venue==="home"?c.config[0]:venue==="away"?-c.config[0]:0))/(400*Math.sqrt(1+c.config[4]*(Math.log(10)/400)**2*(x.sd*x.sd+y.sd*y.sd)/(Math.PI**2/3))))):null;
 return <section className="ev2" aria-label="Venue-aware state-space 2.0 research">
 <div className="ev2-head"><div className="ev2-eyebrow">MODEL RESEARCH / VENUE-AWARE LATENT STRENGTH</div><div className="ev2-title-row"><div><h2>STATE-SPACE <em>2.0.</em></h2><p>Separate true historical venue labels from unknown live venue, carry prior-season strength and test whether uncertainty-adjusted probabilities improve results.</p></div><div className="ev2-stamp"><small>STATUS</small><strong>RESEARCH</strong><span>No automatic promotion</span></div></div></div>
 {!loaded?<p className="ev2-empty">Checking historical model evidence…</p>:!h?<p className="ev2-empty">No verified historical benchmark published.</p>:<div className="ev2-content">
 <p>32 settings selected on 2017–2019, checked on 2021–2025. Historical WLoc supplies home/away/neutral. Masked venue training deliberately removes all historical venue labels from observations while retaining known forecast venue. These are historical replays, not original published picks.</p>
 <div className="ev2-stat-strip"><div><small>HOME ELO</small><strong>{h.selectedConfig[0]}</strong><span>Development-selected</span></div><div><small>PROCESS SD</small><strong>{h.selectedConfig[1]}</strong><span>Observation SD {h.selectedConfig[2]}</span></div><div><small>PRIOR SCALE</small><strong>{h.selectedConfig[3]}</strong><span>Uncertainty {h.selectedConfig[4]?"on":"off"}</span></div><div><small>HISTORICAL GATE</small><strong>{h.historicalGate?"Passed":"Not met"}</strong><span>No live promotion</span></div></div>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>COMPARISON</th><th>GAMES</th><th>BASE BRIER</th><th>NEW BRIER</th><th>GAIN</th><th>95% DATE-BLOCK CI</th></tr></thead><tbody>{Object.entries({known:"Known venue",masked:"Unknown training venue",knownNeutral:"Known / neutral target",maskedNeutral:"Masked / neutral target",knownHome:"Known / home target",maskedHome:"Masked / home target",legacyProxy:"Legacy-assumption proxy"}).map(([k,label])=>{const v=h.holdout[k];return <tr key={k}><td>{label}</td><td>{v.candidate.games}</td><td>{f(v.baseline.brier)}</td><td>{f(v.candidate.brier)}</td><td>{f(v.gain)}</td><td>{v.dateBlock95?.map(f).join(" to ")??"—"}</td></tr>})}</tbody></table></div>
 {!c?<p>Source-matched live preview unavailable or historical gate not met. No guessed probabilities.</p>:<>
 <h3>Current research <em>matchup preview.</em></h3><p>{c.sourceGames.toLocaleString()} prior-date scores; {c.venueCounts.unknown??0} unknown-venue observations, {c.venueCounts.neutral??0} neutral designations, {c.priorTeams} verified priors. Preview is not a frozen prediction.</p>
 <div className="watch-filters"><label>TEAM A<select aria-label="State-space 2 team A" value={home} onChange={e=>setHome(e.target.value)}>{c.teams.map(t=><option key={t.teamId} value={t.teamId}>{t.name}</option>)}</select></label><label>TEAM B<select aria-label="State-space 2 team B" value={away} onChange={e=>setAway(e.target.value)}>{c.teams.map(t=><option key={t.teamId} value={t.teamId}>{t.name}</option>)}</select></label><label>VENUE<select value={venue} onChange={e=>setVenue(e.target.value)}><option value="neutral">Neutral</option><option value="home">Team A listed home</option><option value="away">Team B listed home</option></select></label></div>
 {p===null?<p>Choose distinct teams.</p>:<p><strong>{x?.name}: {(100*p).toFixed(1)}%</strong> · {y?.name}: {(100*(1-p)).toFixed(1)}%</p>}
 <p className="ev2-footnote">{c.policy}</p></>}
 {he&&<details><summary>Does team-specific home court improve forecasts?</summary><p>Prior-date opponent-adjusted residuals, shrunk toward 75 Elo. Selected shrinkage {he.selectedShrinkage}. Historical gate {he.historicalGate?"passed":"not met"}; no automatic promotion.</p><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>COHORT</th><th>GAMES</th><th>FIXED BRIER</th><th>TEAM BRIER</th><th>GAIN</th></tr></thead><tbody>{["knownHome","maskedHome","knownNeutral","maskedNeutral"].map(k=>{const v=he.holdout[k];return <tr key={k}><td>{k}</td><td>{v.candidate.games}</td><td>{f(v.baseline.brier)}</td><td>{f(v.candidate.brier)}</td><td>{f(v.gain)}</td></tr>})}</tbody></table></div><p>Team effects describe listed-home associations, not causal arena advantages. Failed gate leaves the fixed-home challenger unchanged.</p></details>}
 <p className="ev2-footnote">{h.policy}</p></div>}
 </section>
}
