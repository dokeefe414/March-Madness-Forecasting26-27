"use client";
import {useState} from "react";

type Scores = {games:number; brier:number|null; logLoss:number|null; accuracy:number|null};
type Limits = [number,number]|null;
type Stratum = Scores & {label:string; dates:number};
type Model = Scores & {model:string; brierGainVsFixed:number|null; dateBlockGain95:Limits};
export type BaselineEvidence = {
  dates:number; dateRange:[string,string]|null; intervals95:Record<"accuracy"|"brier"|"logLoss",Limits>;
  strata:Record<"season"|"stage"|"venue"|"matchup",Stratum[]>;
  upsets:{decisivePicks:number; expected:number; observed:number; highConfidencePicks:number; highConfidenceMisses:number};
  commonCohorts:{cohort:string; games:number; dates:number; models:Model[]}[];
};
const decimal = (n:number|null) => n===null ? "—" : n.toFixed(4);
const percent = (n:number|null) => n===null ? "—" : (100*n).toFixed(1)+"%";
const interval = (v:Limits, format=decimal) => v ? v.map(format).join(" to ") : "Insufficient data";
const categories = {venue:"Listed venue",stage:"Season stage",matchup:"Conference matchup",season:"Season"} as const;

export default function FirstPickBaseline({data,cutoff}:{data:BaselineEvidence;cutoff:string}) {
  const [category,setCategory] = useState<keyof typeof categories>("venue");
  const [group,setGroup] = useState("Other fixtures");
  const pool = data.commonCohorts.find(c=>c.cohort===group);
  const u = data.upsets;
  return <section aria-label="Verified first-pick baseline">
    <div className="v19-group-head"><h4>Verified baseline</h4></div>
    <p>Receipts through <time dateTime={cutoff}>{new Date(cutoff).toLocaleString("en-US",{timeZone:"America/New_York"})} ET</time>.
      {data.dateRange && <> Results span {data.dates} dates from {data.dateRange[0]} through {data.dateRange[1]}.</>}</p>
    <p>95% date-block intervals · Winner accuracy {interval(data.intervals95.accuracy,percent)} · Brier {interval(data.intervals95.brier)} · Log loss {interval(data.intervals95.logLoss)}.</p>
    <label>Breakdown <select value={category} onChange={e=>setCategory(e.target.value as keyof typeof categories)}>
      {Object.entries(categories).map(([k,label])=><option key={k} value={k}>{label}</option>)}</select></label>
    <div className="v15-score-table-wrap"><table className="v15-score-table">
      <thead><tr>{[categories[category],"Games","Dates","Accuracy","Brier ↓","Log loss ↓"].map(h=><th key={h} scope="col">{h}</th>)}</tr></thead>
      <tbody>{data.strata[category].map(r=><tr key={r.label}><th scope="row">{r.label}</th><td>{r.games}</td><td>{r.dates}</td>
        <td>{percent(r.accuracy)}</td><td>{decimal(r.brier)}</td><td>{decimal(r.logLoss)}</td></tr>)}</tbody>
    </table></div>
    {u.decisivePicks>0 && <p>Underdogs won {u.observed} of {u.decisivePicks} games with a favorite. The probabilities implied {u.expected.toFixed(1)} upsets.
      Favorites rated at least 80% lost {u.highConfidenceMisses} of {u.highConfidencePicks} games.</p>}
    <details className="v19-review"><summary>Compare six models on the same games</summary>
      <p>All six forecasts were in the original capture. Positive Brier gain means lower error than fixed State-Space.</p>
      <label>Competition <select value={group} onChange={e=>setGroup(e.target.value)}>
        {data.commonCohorts.map(c=><option key={c.cohort}>{c.cohort}</option>)}</select></label>
      {pool && pool.games>0 ? <><p>{pool.games} games across {pool.dates} dates.</p>
        <div className="v15-score-table-wrap"><table className="v15-score-table"><thead><tr>
          {["Model","Accuracy","Brier ↓","Log loss ↓","Gain vs fixed","95% interval"].map(h=><th scope="col" key={h}>{h}</th>)}</tr></thead>
          <tbody>{pool.models.map(r=><tr key={r.model}><th scope="row">{r.model}</th><td>{percent(r.accuracy)}</td>
            <td>{decimal(r.brier)}</td><td>{decimal(r.logLoss)}</td><td>{decimal(r.brierGainVsFixed)}</td><td>{interval(r.dateBlockGain95)}</td></tr>)}</tbody>
        </table></div></> : <p role="status">No verified games in this competition have all six original forecasts.</p>}
    </details>
  </section>;
}
