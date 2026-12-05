"use client";
import {useEffect,useMemo,useState} from "react";
import type {RatingsDataset} from "../lib/models";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Coverage={modelVersion:string;status:string;retrievedAtUtc:string;lastGameDate:string;fixtureCount:number;candidateCount:number;linkedCandidates:number;firstDate:string;lastDate:string;requestedDays:number;retrievedDays:number;fractionMeetingMinimum:number;minimumFixturesPerTeam:number;dateCoverage:number;rejections:Record<string,number>};
type Team={teamId:string;name:string;conference:string;scheduledGames:number;observedDIWins:number;expectedRemainingWins:number;remainingWinsP10:number;remainingWinsP90:number;projectedDIWins:number;projectedPower:number;projectedLeagueWins:number;projectedLeagueGames:number;aq:number;atLarge:number;field:number;title:number;final4:number;currentField:number;currentTitle:number;seedP10:number|null;seedP50:number|null;seedP90:number|null};
type Report={schemaVersion:number;modelVersion:string;season:number;official:boolean;automaticPromotion:boolean;status:string;retrievedAtUtc:string;lastGameDate:string;sourceGames:number;scheduleGeneratedAtUtc:string;fixtureCount:number;candidateCount:number;conferenceCount:number;fractionMeetingMinimum:number;minimumFixturesPerTeam:number;dateCoverage:number;runs:number;observedFeatureGames:number;teams:Team[];policy:string};
const pct=(x:number)=>(x*100).toFixed(1)+"%";
const options=["field","title","projectedPower","projectedDIWins","fieldChange"] as const;
type Sort=typeof options[number];
export default function RemainingSeasonEvidence({data}:{data:RatingsDataset}){
 const [coverage,setCoverage]=useState<Coverage|null>(null),[report,setReport]=useState<Report|null>(null),[loaded,setLoaded]=useState(false),[search,setSearch]=useState(""),[sort,setSort]=useState<Sort>("field"),[all,setAll]=useState(false);
 useEffect(()=>{let active=true;setLoaded(false);setCoverage(null);setReport(null);
 const load=(p:string)=>fetch(base+p,{cache:"no-store"}).then(r=>r.ok?r.json():null).catch(()=>null);
 Promise.all([load("/current/remaining-schedule.json"),load("/current/remaining-season.json")]).then(([s,r]:[Coverage|null,Report|null])=>{
 if(!active)return;
 if(!s||s.modelVersion!=="remaining-schedule-v1"||s.retrievedAtUtc!==data.retrievedAtUtc||s.lastGameDate!==data.lastGameDate)return;
 setCoverage(s);
 if(s.status!=="ready"||!r||r.schemaVersion!==1||r.modelVersion!=="remaining-season-v1"||r.status!=="ready"||r.official!==false||r.automaticPromotion!==false||r.season!==2027||r.retrievedAtUtc!==data.retrievedAtUtc||r.lastGameDate!==data.lastGameDate||r.sourceGames!==data.regularSeasonGames||r.fixtureCount!==s.fixtureCount||r.candidateCount!==s.candidateCount||r.conferenceCount!==32||!Array.isArray(r.teams)||r.teams.length!==r.candidateCount||new Set(r.teams.map(t=>t.teamId)).size!==r.teams.length)return;
 const src=new Map(data.teams.map(t=>[t.teamId,t]));
 const keys=["field","aq","atLarge","title","final4","currentField","currentTitle"] as const;
 if(r.teams.some(t=>src.get(t.teamId)?.name!==t.name||src.get(t.teamId)?.divisionIConfirmed!==true||keys.some(k=>!Number.isFinite(t[k])||t[k]<0||t[k]>1)))return;
 for(const [k,total] of ([["field",76],["aq",32],["atLarge",44],["title",1],["final4",4],["expectedRemainingWins",s.fixtureCount]] as const))
 if(Math.abs(r.teams.reduce((sum,t)=>sum+t[k],0)-total)>1e-6)return;
 setReport(r)
 }).finally(()=>{if(active)setLoaded(true)});return()=>{active=false}},[data]);
 const rows=useMemo(()=>{const key=(t:Team)=>sort==="fieldChange"?t.field-t.currentField:t[sort];return report?.teams.filter(t=>t.name.toLowerCase().includes(search.toLowerCase())).sort((a,b)=>key(b)-key(a)||a.name.localeCompare(b.name))??[]},[report,search,sort]);
 return <section className="ev2" aria-label="Remaining season projection">
 <div className="ev2-head"><div className="ev2-eyebrow">ROAD TO MARCH / SOURCE-CONDITIONED SIMULATION</div><div className="ev2-title-row"><div><h2>PLAY OUT <em>THE SEASON.</em></h2><p>Simulate verified remaining games, evolve strength and resumes, then project conference tournament proxies and an unofficial 76-team national field.</p></div><div className="ev2-stamp"><small>STATUS</small><strong>SCENARIO</strong><span>Not actual future results</span></div></div></div>
 {!loaded?<p className="ev2-empty">Checking remaining schedule coverage…</p>:!coverage?<p className="ev2-empty">No source-matched schedule report.</p>:<div className="ev2-content">
 <div className="ev2-stat-strip"><div><small>VERIFIED SCHEDULED GAMES</small><strong>{coverage.fixtureCount.toLocaleString()}</strong><span>{coverage.firstDate} – {coverage.lastDate}</span></div><div><small>TEAM COVERAGE</small><strong>{pct(coverage.fractionMeetingMinimum)}</strong><span>At least {coverage.minimumFixturesPerTeam} fixtures</span></div><div><small>DATE COVERAGE</small><strong>{coverage.retrievedDays} / {coverage.requestedDays}</strong><span>Retrieved calendar dates</span></div><div><small>SIMULATIONS</small><strong>{report?.runs.toLocaleString()??"—"}</strong><span>Unplayed games only</span></div></div>
 <p>Coverage is not a claim that every remaining game is known. Unlinked, canceled, ambiguous, unnamed, postseason and missing fixtures are not invented. Games on the current Eastern date are excluded. Conference tournament brackets remain proxies.</p>
 {!report?<p className="ev2-empty">Remaining-season projections withheld: {coverage.status==="ready"?"model or aligned report unavailable":"schedule coverage gate not met"}. Existing current-resume projections are unaffected.</p>:<>
 <p>Each scenario updates two distinct rating states and recomputes the historical selection features after the simulated games. The historical selection-day model is fitted to earlier complete seasons only. Compare the current-resume learned challenger with the remaining-season scenario.</p>
 <div className="watch-filters"><label className="watch-search">FIND TEAM<input aria-label="Search remaining season projections" value={search} onChange={e=>setSearch(e.target.value)}/></label><label className="watch-search">SORT BY<select aria-label="Sort remaining season projections" value={sort} onChange={e=>setSort(e.target.value as Sort)}><option value="field">Field probability</option><option value="title">Title probability</option><option value="projectedPower">Projected strength</option><option value="projectedDIWins">Projected D-I wins</option><option value="fieldChange">Largest field increase</option></select></label></div>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>TEAM</th><th>GAMES LEFT</th><th>EXPECTED WINS LEFT</th><th>WIN RANGE P10–P90</th><th>PROJECTED D-I WINS</th><th>LEAGUE W / G</th><th>PROJECTED POWER</th><th>CURRENT FIELD</th><th>SEASON FIELD</th><th>AUTO</th><th>AT-LARGE</th><th>SEED P10–P90</th><th>CURRENT TITLE</th><th>SEASON TITLE</th></tr></thead><tbody>{rows.slice(0,search||all?rows.length:25).map(t=><tr key={t.teamId}><td>{t.name}</td><td>{t.scheduledGames}</td><td>{t.expectedRemainingWins.toFixed(1)}</td><td>{t.remainingWinsP10}–{t.remainingWinsP90}</td><td>{t.projectedDIWins.toFixed(1)}</td><td>{t.projectedLeagueWins.toFixed(1)} / {t.projectedLeagueGames.toFixed(0)}</td><td>{t.projectedPower.toFixed(1)}</td><td>{pct(t.currentField)}</td><td>{pct(t.field)}</td><td>{pct(t.aq)}</td><td>{pct(t.atLarge)}</td><td>{t.seedP50===null?"—":t.seedP50+" ("+t.seedP10+"–"+t.seedP90+")"}</td><td>{pct(t.currentTitle)}</td><td>{pct(t.title)}</td></tr>)}</tbody></table></div>
 {!search&&rows.length>25&&<button className="button-outline" onClick={()=>setAll(x=>!x)}>{all?"SHOW TOP 25":"SHOW ALL "+rows.length+" CANDIDATES"}</button>}
 <p className="ev2-footnote">{report.policy}</p></>}
 <details><summary>Schedule rejection counts</summary>{Object.entries(coverage.rejections).map(([k,v])=><p key={k}>{k}: {v}</p>)}</details></div>}
 </section>
}
