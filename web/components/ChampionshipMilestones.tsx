"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Team={teamId:string;team:string;apRank:number|null;games:number;hits:number;winAfterHit:number|null;hitRate:number|null};
type Report={schemaVersion:number;modelVersion:string;ratingRetrievedAtUtc:string;apWeek:string|null;historicalChampions:({season:number;expectedGames:number}&Omit<Team,"teamId"|"apRank">)[];teams:Team[];policy:string};
const pct=(x:number|null)=>x==null?"—":(100*x).toFixed(1)+"%";
export default function ChampionshipMilestones({stamp,ids}:{stamp:string;ids:string[]}){
 const [d,setD]=useState<Report|null>(null);
 useEffect(()=>{let active=true;fetch(base+"/current/championship-milestones.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(x=>{if(active&&x?.schemaVersion===1&&x.modelVersion==="championship-milestones-v1"&&x.ratingRetrievedAtUtc===stamp)setD(x)}).catch(()=>{});return()=>{active=false}},[stamp]);
 if(!d)return <p className="ev2-footnote">40-before-30 and AP comparison awaiting matching-source evidence.</p>;
 return <div className="ev2-content"><h3>40 before 30 <em>and AP poll.</em></h3><p>Observed scoring milestone, not a championship requirement. AP edition: {d.apWeek??"unavailable"}.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>CHAMPION</th><th>ACCEPTED / EXPECTED GAMES</th><th>40 BEFORE 30</th></tr></thead><tbody>{d.historicalChampions.map(t=><tr key={t.season}><td>{t.season} {t.team}</td><td>{t.games}/{t.expectedGames}</td><td>{t.hits} ({pct(t.hitRate)})</td></tr>)}</tbody></table></div>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>CONTENDER</th><th>AP RANK</th><th>VERIFIED PBP GAMES</th><th>40 BEFORE 30</th><th>WIN AFTER HIT</th></tr></thead><tbody>{d.teams.filter(t=>ids.includes(t.teamId)).map(t=><tr key={t.teamId}><td>{t.team}</td><td>{t.apRank??(d.apWeek?"Unranked":"—")}</td><td>{t.games}</td><td>{t.hits} ({pct(t.hitRate)})</td><td>{pct(t.winAfterHit)}</td></tr>)}</tbody></table></div><p className="ev2-footnote">{d.policy}</p></div>
}
