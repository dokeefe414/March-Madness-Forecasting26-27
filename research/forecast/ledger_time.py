"""Read immutable files using their recorded generation times, cutoff inclusive."""
import json
from datetime import datetime
from pathlib import Path


def stamp(value: str) -> datetime:
    instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if instant.tzinfo is None:
        raise ValueError("Archive time requires an explicit timezone")
    return instant


def recorded(folder: Path, cutoff: datetime):
    if cutoff.tzinfo is None:
        raise ValueError("Archive cutoff requires an explicit timezone")
    for path in sorted(folder.glob("*.json")):
        item = json.loads(path.read_text(encoding="utf-8"))
        if not item.get("generatedAtUtc"):
            raise ValueError(f"Missing generation time in {path.name}")
        at = stamp(item["generatedAtUtc"])
        if at <= cutoff:
            yield at, item


def first_picks(captures):
    first = {}
    for _, snap in sorted(captures, key=lambda entry: (entry[0], entry[1]["snapshotId"])):
        for pick in snap["predictions"]:
            first.setdefault(str(pick["eventId"]), (snap, pick))
    return first
