"use client";
import {useEffect,useState} from "react";
const base=process.env.NEXT_PUBLIC_BASE_PATH||"";
type Stat={brier:number;logLoss:number;ece:number;topFieldHits:number;seedMAE:number};
type Report={schemaVersion:number;modelVersion:string;status:string;automaticPromotion:boolean;selectedWeight:number;exploratoryGate:boolean;positiveSeasons:number;runs:number;holdoutSummary:Record<string,Stat>;selectedBlend:Stat;developmentBlends:Record<string,Stat>;holdoutSeasons:number[];policy:string};
const labels:Record<string,string>={early:"Early resume",simulatedResume:"Average simulated resume",meanLogit:"Mean simulated logit",bidProxy:"Conference / at-large proxy",oracleActualResume:"Actual later resume (oracle; NOT forecast)"};
export default function SeasonSelectionDiagnostics(){
 const [report,setReport]=useState<Report|null>(null),[loaded,setLoaded]=useState(false);
 useEffect(()=>{let active=true;fetch(base+"/research/season-selection-diagnostics.json",{cache:"no-store"}).then(r=>r.ok?r.json():null).then((r:Report|null)=>{
 if(active&&r?.schemaVersion===1&&r.modelVersion==="season-selection-diagnostics-v1"&&r.status==="ready"&&r.automaticPromotion===false&&r.holdoutSeasons?.join(",")==="2021,2022,2023,2024,2025"&&Object.keys(labels).every(k=>Number.isFinite(r.holdoutSummary?.[k]?.brier))&&[0,.25,.5,.75,1].includes(r.selectedWeight))setReport(r)
 }).catch(()=>{}).finally(()=>{if(active)setLoaded(true)});return()=>{active=false}},[]);
 return <details className="ev2-content"><summary>Why did remaining-season selection lose accuracy?</summary>
 {!loaded?<p>Checking published diagnostics…</p>:!report?<p>No verified diagnostic report published.</p>:<>
 <p>Exploratory decomposition using the same historical cohorts already examined. The actual later resume is an explanatory oracle, never a pregame forecast. No model promotion.</p>
 <div className="ev2-table-scroll"><table className="ev2-table"><thead><tr><th>METHOD</th><th>FIELD BRIER</th><th>LOG LOSS</th><th>ECE</th><th>FIELD HITS / 68</th><th>SEED MAE</th></tr></thead><tbody>{[...Object.entries(report.holdoutSummary),["selectedBlend",report.selectedBlend] as [string,Stat]].map(([k,m])=><tr key={k}><td>{labels[k]??"Development-selected blend"}</td><td>{m.brier.toFixed(4)}</td><td>{m.logLoss.toFixed(4)}</td><td>{m.ece.toFixed(4)}</td><td>{m.topFieldHits.toFixed(1)}</td><td>{m.seedMAE.toFixed(2)}</td></tr>)}</tbody></table></div>
 <p>Development-selected simulated-resume weight: {(report.selectedWeight*100).toFixed(0)}%. Improved over early resume in {report.positiveSeasons}/5 checked seasons; exploratory gate {report.exploratoryGate?"met":"not met"}. Even a passing result requires fresh evidence before transfer.</p>
 <p className="ev2-footnote">{report.policy}</p></>}
 </details>
}
