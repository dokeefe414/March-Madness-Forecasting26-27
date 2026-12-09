import report from "../public/research/tournament-context.json";

const variants = [
  ["baseline", "Current Elo replay"],
  ["conference", "Elo + conference strength"],
  ["venue", "Elo + prior venue changes"],
  ["rotation", "Elo + player rotation"],
  ["combined", "Elo + all three groups"],
] as const;

export default function TournamentContextEvidence() {
  const periods = [
    { label: "All tournaments", models: report.pooled },
    ...report.bySeason.map(row => ({label: String(row.season), models: row.models})),
  ];
  return <section className="ev2" aria-label="NCAA tournament backtest">
    <div className="ev2-head">
      <h2>NCAA tournament backtest</h2>
      <p>Each forecast uses earlier games. Each challenger learns its weights from earlier
        tournaments. Lower Brier score and log loss mean better probabilities.</p>
    </div>
    <div className="ev2-content">
      <p>Conference strength lowered Brier in {report.bySeason.filter(s =>
        s.models.conference.brier < s.models.baseline.brier).length} of {report.bySeason.length} held-out
        tournaments. Its pooled Brier was {report.pooled.conference.brier.toFixed(4)}, compared
        with {report.pooled.baseline.brier.toFixed(4)} for Elo.</p>
      {periods.map(({label, models}, i) => {
        const table = <div className="ev2-table-scroll"><table className="ev2-table">
          <caption>{label} · {models.baseline.games} games</caption>
          <thead><tr><th scope="col">Model</th><th scope="col">Feature coverage</th>
            <th scope="col">Brier</th><th scope="col">Log loss</th></tr></thead>
          <tbody>{variants.map(([key, name]) => <tr key={key}>
            <th scope="row">{name}</th>
            <td>{key === "baseline" ? "—" : models[key].covered + "/" + models[key].games}</td>
            <td>{models[key].brier.toFixed(4)}</td><td>{models[key].logLoss.toFixed(4)}</td>
          </tr>)}</tbody>
        </table></div>;
        return i === 0 ? <div key={label}>{table}</div> :
          <details key={label}><summary>{label} tournament</summary>{table}</details>;
      })}
      <p>All five variants score the same games, including the First Four. When either
        team lacks a required feature, the challenger uses Elo. Historical ESPN extracts
        can contain later corrections.</p>
    </div>
  </section>;
}
