"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Compare={gain:number|null;dateBlock95:number[]|null;baseline:{brier:number|null};candidate:{brier:number|null}};
type Summary={games:number;eligible:number;teamVsSkill:Compare;playerVsTeam:Compare};
type Report={schemaVersion:number;modelVersion:string;automaticPromotion:boolean;historicalGate:boolean;selected:{weight:number;penalty:number};holdout:Summary;bySeason:({season:number}&Summary)[];segments:Record<string,Summary>;policy:string};
const n=(x:number|null)=>x==null?"—":x.toFixed(5);
export default function PlayerAdjustedEvidence(){
 const [d,setD]=useState<Report|null>(null);
 useEffect(()=>{let active=true;fetch(base+"/research/player-adjusted.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(x=>{if(active&&x?.schemaVersion===1&&x.modelVersion==="player-adjusted-strength-v1"&&x.automaticPromotion===false)setD(x)}).catch(()=>{});return()=>{active=false}},[]);
 return <section className="ev2" aria-label="Player-adjusted strength benchmark"><div className="ev2-head"><div className="ev2-title-row"><div><h2>PLAYER-ADJUSTED <em>STRENGTH.</em></h2><p>Historical ESPN-aligned comparison against a team-only control.</p></div><div className="ev2-stamp"><small>STATUS</small><strong>RESEARCH</strong></div></div></div>
 {!d?<p className="ev2-empty">Historical player benchmark unavailable; no improvement claimed.</p>:<div className="ev2-content"><p>Selected player weight {(d.selected.weight*100).toFixed(0)}% · Historical gate {d.historicalGate?"passed":"not met"} · Not prospective.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>COHORT</th><th>GAMES / ELIGIBLE</th><th>TEAM BRIER</th><th>PLAYER BRIER</th><th>PLAYER GAIN</th></tr></thead><tbody>{[["All holdouts",d.holdout] as [string,Summary],...d.bySeason.map(v=>[String(v.season),v] as [string,Summary]),...Object.entries(d.segments)].map(([k,v])=><tr key={k}><td>{k}</td><td>{v.games} / {v.eligible}</td><td>{n(v.playerVsTeam.baseline.brier)}</td><td>{n(v.playerVsTeam.candidate.brier)}</td><td>{n(v.playerVsTeam.gain)}</td></tr>)}</tbody></table></div>
 <p className="ev2-footnote">{d.policy}</p></div>}</section>
}
