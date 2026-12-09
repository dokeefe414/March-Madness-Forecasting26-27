"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Analog={season:number;team:string;distance:number;historicalPowerRank:number;differences:{metric:string;current:number;historical:number;scaledDifference:number}[]};
type Placement={similarityRank:number;developmentDistance:number;combinedRank:number;analogs:Analog[]};
type Evidence={rankLoss:number;titles:number;finalFour:number;cumulative:{maxRank:number;titlesCaptured:number;finalFourCaptured:number}[]};
type Model={selected:{weights:number[];neighbors:number;blend:number};holdout:Evidence;rankOnly:Evidence;pureSimilarity:Evidence;descriptiveReferenceCount:number;developmentReferenceCount:number};
type Team={teamId:string;team:string;profileRank:number;base:Placement|null;advanced:Placement|null};
type Report={schemaVersion:number;modelVersion:string;automaticPromotion:boolean;sourceRetrievedAtUtc:string;models:Record<"base"|"advanced",Model>;teams:Team[];policy:string};
const labels:Record<string,string>={powerRankFraction:"Power rank percentile (lower better)",winPct:"Win percentage",margin:"Mean scoring margin",offenseRankFraction:"Offense rank percentile",defenseRankFraction:"Defense rank percentile",netRankFraction:"Net rank percentile"};
const fmt=(v:number,k:string)=>k==="margin"?v.toFixed(2)+" pts":(100*v).toFixed(1)+"%";
export default function ChampionshipDNA({stamp,selectedId,onSelect}:{stamp:string;selectedId:string;onSelect:(id:string)=>void}){
 const [d,setD]=useState<Report|null>(null),[mode,setMode]=useState<"base"|"advanced">("advanced"),[query,setQuery]=useState(""),[index,setIndex]=useState(0);
 useEffect(()=>{let active=true;fetch(base+"/current/championship-dna.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(x=>{if(active&&x?.schemaVersion===1&&x.modelVersion==="championship-dna-v1"&&x.automaticPromotion===false&&x.sourceRetrievedAtUtc===stamp)setD(x)}).catch(()=>{});return()=>{active=false}},[stamp]);
 if(!d)return <p className="ev2-footnote">Championship DNA awaiting matching-source evidence.</p>;
 const t=d.teams.find(t=>t.teamId===selectedId)??d.teams[0],v=t?.[mode],m=d.models[mode],a=v?.analogs[index]??v?.analogs[0];
 const options=d.teams.filter(x=>x.teamId===t?.teamId||x.team.toLowerCase().includes(query.toLowerCase())).sort((a,b)=>a.team.localeCompare(b.team));
 return <div className="ev2-content"><h3>Championship <em>DNA.</em></h3><p>Compare a team's current profile with past champions at the same season stage. Distance measures resemblance, not a chance of winning.</p>
 <label>Model <select value={mode} onChange={e=>{setMode(e.target.value as "base"|"advanced");setIndex(0)}}><option value="advanced">Efficiency and results</option><option value="base">Results only</option></select></label> <label>Search <input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Team name"/></label> <label>Team <select value={t?.teamId??""} onChange={e=>{onSelect(e.target.value);setIndex(0)}}>{options.map(x=><option key={x.teamId} value={x.teamId}>{x.team}</option>)}</select></label>
 {!v?<p>Insufficient evidence for this team in the selected model.</p>:<><h4>{t.team}</h4><p>Development-library similarity rank #{v.similarityRank}; selected combined rank #{v.combinedRank}; ordinary power rank #{t.profileRank}.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>PAST CHAMPION</th><th>DISTANCE (LOWER CLOSER)</th><th>PAST STAGE RANK</th></tr></thead><tbody>{v.analogs.map((r,i)=><tr key={r.season}><td><button type="button" onClick={()=>setIndex(i)}>{r.season} {r.team}</button></td><td>{r.distance.toFixed(3)}</td><td>#{r.historicalPowerRank}</td></tr>)}</tbody></table></div>
 {a&&<><h4>{t.team} versus {a.season} {a.team}</h4><div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>METRIC</th><th>CURRENT</th><th>CHAMPION</th></tr></thead><tbody>{a.differences.map(x=><tr key={x.metric}><td>{labels[x.metric]??x.metric}</td><td>{fmt(x.current,x.metric)}</td><td>{fmt(x.historical,x.metric)}</td></tr>)}</tbody></table></div></>}</>}
 <p>Descriptive library: {m.descriptiveReferenceCount} champions. Independently tested library: {m.developmentReferenceCount} earlier champions. Selected blend: {(100*m.selected.blend).toFixed(0)}% similarity.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>HOLDOUT COMPARISON</th><th>RANK LOSS ↓</th><th>TOP 10 TITLES / FINAL FOURS</th><th>TOP 50 TITLES / FINAL FOURS</th></tr></thead><tbody>{([["Selected",m.holdout],["Rank only",m.rankOnly],["Similarity only",m.pureSimilarity]] as const).map(([l,e])=><tr key={l}><td>{l}</td><td>{e.rankLoss.toFixed(4)}</td>{[0,2].map(i=><td key={i}>{e.cumulative[i].titlesCaptured}/{e.titles} · {e.cumulative[i].finalFourCaptured}/{e.finalFour}</td>)}</tr>)}</tbody></table></div><p className="ev2-footnote">{d.policy}</p></div>
}
