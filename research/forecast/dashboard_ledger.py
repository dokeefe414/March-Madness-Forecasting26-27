"""Export the recent browser view alongside first-pick evidence from the full ledger."""
import json
from .performance import summarize_forward


def favorite_change(baseline, candidate):
    if baseline == .5 or candidate == .5:
        return "even"
    return "changed" if (baseline > .5) != (candidate > .5) else "same"


def write_dashboard(path, index, captures, first, verified, outcomes):
    if not index:
        raise ValueError("The compact dashboard requires the matching current archive index")
    fields = ("eventId","home","away","scheduledStartUtc","homeWinProbability","model",
              "modelId","baselineHomeWinProbability","modelTrainingThroughDate")
    recent = []
    for snap in index["snapshots"]:
        picks = [{k:p[k] for k in fields if k in p} for p in snap["predictions"]]
        recent.append({**snap, "predictions":picks})
    conference = {}
    peers = {}
    for eid, (snap, pick) in first.items():
        meta = pick.get("conferenceResearch")
        if not meta:
            continue
        conference[eid] = {"home":pick["home"], "away":pick["away"], "start":pick["scheduledStartUtc"],
                           "snapshotId":snap["snapshotId"], "captured":snap["generatedAtUtc"], "elo":meta["baseline"],
                           "adjusted":meta["homeWinProbability"], "through":meta["trainedThroughDate"],
                           "cohort":"Tournament" if meta["ncaaTournament"] else "Other fixtures",
                           "change":favorite_change(meta["baseline"], meta["homeWinProbability"])}
    for row in outcomes:
        item = conference.get(row["eventId"])
        if item:
            group = peers.setdefault(item["cohort"], {}).setdefault(item["change"],
                                {"games":0, "eloBrier":0., "adjustedBrier":0.})
            group["games"] += 1
            group["eloBrier"] += (item["elo"]-row["observedHome"])**2
            group["adjustedBrier"] += (item["adjusted"]-row["observedHome"])**2
    for groups in peers.values():
        for group in groups.values():
            for field in ("eloBrier","adjustedBrier"):
                group[field] = round(group[field]/group["games"], 6)
    result = {k:index[k] for k in ("schemaVersion","generatedAtUtc","scores","settlements","warning")}
    result.update(snapshots=recent, uniqueGames=summarize_forward(captures, [r for _, r in verified.values()]),
                  conferenceFirst=conference, conferencePeers=peers)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, separators=(",",":"), allow_nan=False)+"\n", encoding="utf-8")
