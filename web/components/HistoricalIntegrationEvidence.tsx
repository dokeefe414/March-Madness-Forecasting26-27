"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Coverage={diGames:number;conferenceGames:number;conferenceStrengthGames:number;venueGames:number;cityStateGames:number;previousVenueGames:number;previousStateGames:number;rotationGames:number};
type Report={schemaVersion:number;modelVersion:string;automaticPromotion:boolean;identityNamespace:string;dataset:{rows:number;sha256Uncompressed:string};coverage:Coverage;seasons:({season:number}&Coverage)[];rosterAudit:Record<string,{listedTeamAthletes:number;observedTeamAthletes:number;observedAlsoListed:number;pregameEligible:boolean}>;unavailable:Record<string,string>;policy:string};
export default function HistoricalIntegrationEvidence(){
 const [d,setD]=useState<Report|null>(null);
 useEffect(()=>{let active=true;fetch(base+"/research/historical-integration.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(x=>{if(active&&x?.schemaVersion===1&&x.modelVersion==="historical-integration-v1"&&x.automaticPromotion===false)setD(x)}).catch(()=>{});return()=>{active=false}},[]);
 if(!d)return <section className="ev2"><p className="ev2-empty">Historical integration coverage awaiting validation.</p></section>;
 const n=d.coverage.diGames;
 const keys=[["conferenceGames","Conference IDs"],["conferenceStrengthGames","Prior conference strength"],["venueGames","Arena ID"],["cityStateGames","City/state"],["previousVenueGames","Prior venue transition"],["rotationGames","Earlier rotation profiles"]] as const;
 return <section className="ev2" aria-label="Historical training data integration"><div className="ev2-head"><div className="ev2-eyebrow">SOURCE INTEGRITY / ESPN IDENTITIES</div><h2>VERIFIED <em>TRAINING DATA.</em></h2><p>{n.toLocaleString()} D-I matchups in a separate source-aligned historical dataset. Training readiness, not model accuracy.</p></div><div className="ev2-content">
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>FEATURE COVERAGE</th><th>GAMES</th><th>COVERAGE</th></tr></thead><tbody>{keys.map(([k,l])=><tr key={k}><td>{l}</td><td>{d.coverage[k].toLocaleString()}</td><td>{(100*d.coverage[k]/n).toFixed(1)}%</td></tr>)}</tbody></table></div>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>SEASON</th><th>D-I GAMES</th>{keys.map(([k,l])=><th key={k}>{l}</th>)}</tr></thead><tbody>{d.seasons.map(s=><tr key={s.season}><td>{s.season}</td><td>{s.diGames}</td>{keys.map(([k])=><td key={k}>{s[k]}</td>)}</tr>)}</tbody></table></div>
 <h3>Retrospective roster audit</h3>{Object.entries(d.rosterAudit).map(([y,r])=><p key={y}>{y}: {r.observedAlsoListed}/{r.observedTeamAthletes} observed team-athlete pairs also listed in season snapshot. Not a pregame roster.</p>)}
 <h3>Unavailable inputs</h3>{Object.entries(d.unavailable).map(([k,v])=><p key={k}>{v}</p>)}<p className="ev2-footnote">{d.policy}</p></div></section>
}
