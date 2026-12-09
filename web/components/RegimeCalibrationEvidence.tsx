"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Metric={games:number;brier:number|null;logLoss:number|null;accuracy:number|null;ece:number|null};
type Pair={games:number;dates:number;baseline:Metric;candidate:Metric;gain:number|null;dateBlock95:number[]|null};
type Report={schemaVersion:number;modelVersion:string;automaticPromotion:boolean;eligibleGames:number;adjustedGames:number;verifiedFinals:number;v1VsProduction:Pair;v2VsProduction:Pair;v2VsV1:Pair;ungatedVsV1:Pair;replayReviewGate:boolean;segments:Record<string,Pair>;daily:({date:string;adjusted:number}&Pair)[];policy:string};
const fmt=(x:number|null|undefined)=>x==null?"—":x.toFixed(5);
export default function RegimeCalibrationEvidence(){
 const [d,setD]=useState<Report|null>(null),[show,setShow]=useState(false);
 useEffect(()=>{let active=true;fetch(base+"/current/regime-calibration.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(x=>{if(active&&x?.schemaVersion===1&&x.modelVersion==="regime-calibration-v1"&&x.automaticPromotion===false)setD(x)}).catch(()=>{});return()=>{active=false}},[]);
 if(!d)return <p className="ev2-footnote">Regime calibration research not yet available.</p>;
 const rows=[["Original production",d.v1VsProduction.baseline],["Temperature V1",d.v1VsProduction.candidate],["Guarded regime V2",d.v2VsProduction.candidate],["Ungated regime challenger",d.ungatedVsV1.candidate]] as const;
 return <div className="ev2-content"><h3>Confidence by <em>game regime.</em></h3><p>{d.eligibleGames}/{d.verifiedFinals} verified originals eligible, {d.adjustedGames} V2 adjustments. {d.replayReviewGate?"Retrospective research gate passed":"Retrospective research gate not met"}. Not a prospective forecast.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>MODEL (SAME GAMES)</th><th>BRIER ↓</th><th>LOG LOSS ↓</th><th>ACCURACY</th><th>ECE ↓</th></tr></thead><tbody>{rows.map(([k,v])=><tr key={k}><td>{k}</td><td>{fmt(v.brier)}</td><td>{fmt(v.logLoss)}</td><td>{v.accuracy==null?"—":(100*v.accuracy).toFixed(2)+"%"}</td><td>{fmt(v.ece)}</td></tr>)}</tbody></table></div>
 <p>Incremental gain versus V1: {fmt(d.v2VsV1.gain)}; date-block interval {d.v2VsV1.dateBlock95?.map(fmt).join(" to ")??"insufficient dates"}.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>REGIME</th><th>GAMES / DATES</th><th>V1 BRIER</th><th>V2 BRIER</th><th>GAIN</th></tr></thead><tbody>{Object.entries(d.segments).map(([k,v])=><tr key={k}><td>{k}</td><td>{v.games} / {v.dates}</td><td>{fmt(v.baseline.brier)}</td><td>{fmt(v.candidate.brier)}</td><td>{fmt(v.gain)}</td></tr>)}</tbody></table></div>
 <button type="button" onClick={()=>setShow(v=>!v)} aria-expanded={show}>{show?"Hide":"Show"} daily replay</button>{show&&<div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>DATE</th><th>GAMES</th><th>ADJUSTED</th><th>INCREMENTAL GAIN</th></tr></thead><tbody>{d.daily.map(v=><tr key={v.date}><td>{v.date}</td><td>{v.games}</td><td>{v.adjusted}</td><td>{fmt(v.gain)}</td></tr>)}</tbody></table></div>}<p className="ev2-footnote">{d.policy}</p></div>
}
