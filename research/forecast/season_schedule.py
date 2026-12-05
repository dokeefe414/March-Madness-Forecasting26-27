"""Bounded, read-only ESPN scheduled regular-season fixture import.

Only unique independently linked ESPN team IDs; no fuzzy names.
No scores or past fixtures become forecasts. Coverage is descriptive.
"""
from __future__ import annotations
import argparse,json,hashlib
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from .snapshot import ESPN_BASE,LOCAL,parse_time
from .learned_field import SELECTION_DAY

VERSION="remaining-schedule-v1"
LIMIT=500
def retrieve(start,end):
    url=ESPN_BASE+"?"+urlencode({"groups":"50","limit":str(LIMIT),"dates":start.strftime("%Y%m%d")+"-"+end.strftime("%Y%m%d")})
    return _retrieve_url(url)

def retrieve_single(day):
    from .snapshot import fixture_source
    return _retrieve_url(fixture_source(day))

def _retrieve_url(url):
    with urlopen(Request(url,headers={"User-Agent":"MarchForecastResearch/0.7","Accept":"application/json"}),timeout=15) as response:
        raw=response.read(8_000_001)
    if len(raw)>8_000_000:raise ValueError("Oversize scoreboard")
    board=json.loads(raw)
    if not isinstance(board.get("events"),list):raise ValueError("Missing events")
    if len(board["events"])>=LIMIT:raise ValueError("Possible truncated scoreboard")
    return board,hashlib.sha256(raw).hexdigest()

def windows(first,last):
    day=first
    while day<=last:
        end=min(last,day+timedelta(days=2))
        yield day,end
        day=end+timedelta(days=1)

def eligible_ids(ratings):
    all_ids=Counter(str(t.get("espnSourceTeamId") or "") for t in ratings["teams"])
    return {str(t["espnSourceTeamId"]):t["teamId"] for t in ratings["teams"]
            if t.get("divisionIConfirmed") is True and t.get("conferenceVerified") is True
            and t.get("divisionConferenceGroupId") and str(t.get("espnSourceTeamId") or "").isdecimal()
            and all_ids[str(t["espnSourceTeamId"])]==1}

def normalize(ratings,blocks,first,last,now):
    ids=eligible_ids(ratings);reject=Counter();seen={};invalid=set();days=set();proof=[]
    for a,b,board,sha in blocks:
        if board is None:
            proof.append({"start":a.isoformat(),"end":b.isoformat(),"status":"unavailable"});continue
        proof.append({"start":a.isoformat(),"end":b.isoformat(),"status":"retrieved","sha256":sha,"events":len(board["events"])})
        for j in range((b-a).days+1):days.add(a+timedelta(days=j))
        for event in board["events"]:
            try:
                start=parse_time(event["date"]);day=start.astimezone(LOCAL).date()
                if not a<=day<=b or not first<=day<=last or start<=now:
                    reject["outsideRequestedFutureWindow"]+=1;continue
                st=event.get("status",{}).get("type",{})
                if st.get("name")!="STATUS_SCHEDULED" or st.get("completed") is not False:
                    reject["notExplicitlyScheduled"]+=1;continue
                comps=event.get("competitions",[])
                if len(comps)!=1:raise ValueError("competition")
                c=comps[0];sides=c["competitors"];home=[s for s in sides if s.get("homeAway")=="home"];away=[s for s in sides if s.get("homeAway")=="away"]
                if len(sides)!=2 or len(home)!=1 or len(away)!=1:raise ValueError("sides")
                # Unknown/TBD opponents are omitted. Conference tournaments
                # are modeled separately; exclude explicitly postseason events.
                if (event.get("season",{}).get("type") not in (2,"2")
                    or any("tournament" in str(n.get("headline","")).casefold() for n in c.get("notes",[]) or [])):
                    reject["nonRegularSeasonOrTournamentNote"]+=1;continue
                h=ids.get(str(home[0]["team"]["id"]));v=ids.get(str(away[0]["team"]["id"]))
                if not h or not v or h==v:
                    reject["unlinkedOrNonDI"]+=1;continue
                eid=str(event.get("id") or "")
                if not eid or type(c.get("neutralSite")) is not bool:raise ValueError("venue/id")
                row={"eventId":eid,"date":day.isoformat(),"startUtc":start.isoformat(),"homeId":h,"awayId":v,"neutral":c["neutralSite"]}
                if eid in seen and seen[eid]!=row:invalid.add(eid);reject["conflictingEventId"]+=1
                seen[eid]=row
            except (KeyError,TypeError,ValueError,AttributeError):
                reject["malformedEvent"]+=1
    # Distinct event IDs for the same pair on one date are ambiguous.
    pairs=Counter((r["date"],*sorted((r["homeId"],r["awayId"]))) for k,r in seen.items() if k not in invalid)
    rows=[]
    for k,r in seen.items():
        if k in invalid:continue
        if pairs[(r["date"],*sorted((r["homeId"],r["awayId"]))) ]!=1:
            reject["ambiguousSameDatePair"]+=1;continue
        rows.append(r)
    rows.sort(key=lambda r:(r["date"],r["eventId"]))
    counts=Counter(t for r in rows for t in (r["homeId"],r["awayId"]))
    candidates=[t["teamId"] for t in ratings["teams"] if t.get("divisionIConfirmed") is True and t.get("conferenceVerified") is True and t.get("divisionConferenceGroupId")]
    remaining=(last-first).days+1
    # Require broad actual schedule signal; this is not a completeness guarantee.
    minimum=10 if remaining>=70 else 5 if remaining>=35 else 1
    coverage=sum(counts[t]>=minimum for t in candidates)/len(candidates) if candidates else 0.
    date_coverage=len(days)/remaining if remaining>0 else 0.
    ready=bool(rows and coverage>=.8 and date_coverage>=.95 and max(r["date"] for r in rows)>=(last-timedelta(days=14)).isoformat())
    return {"schemaVersion":1,"modelVersion":VERSION,"season":2027,"status":"ready" if ready else "insufficient-coverage",
        "retrievedAtUtc":ratings["retrievedAtUtc"],"lastGameDate":ratings["lastGameDate"],"generatedAtUtc":now.isoformat(),
        "firstDate":first.isoformat(),"lastDate":last.isoformat(),"requestedDays":remaining,"retrievedDays":len(days),
        "candidateCount":len(candidates),"linkedCandidates":len(ids),"fixtures":rows,"fixtureCount":len(rows),
        "minimumFixturesPerTeam":minimum,"fractionMeetingMinimum":coverage,"dateCoverage":date_coverage,
        "teamFixtureCounts":{t:counts[t] for t in candidates},"rejections":dict(reject),"sourceBlocks":proof,"source":ESPN_BASE,
        "policy":"Only explicitly scheduled regular-season, named, two-sided source-ID verified games after the current Eastern calendar date. Empty retrieved dates do not establish schedule completeness. Missing fixtures never invented. Postseason proxies simulated separately."}

def build(ratings,now=None,fetch=retrieve,fallback=retrieve_single):
    now=now or datetime.now(timezone.utc)
    first=max(now.astimezone(LOCAL).date(),date.fromisoformat(ratings["lastGameDate"]))+timedelta(days=1)
    last=SELECTION_DAY-timedelta(days=1)
    if first>last:raise ValueError("No remaining regular season window")
    def one(pair):
        a,b=pair
        try:
            board,sha=fetch(a,b);return a,b,board,sha
        except (OSError,ValueError,KeyError,TimeoutError):return a,b,None,None
    with ThreadPoolExecutor(max_workers=4) as pool:
        blocks=list(pool.map(one,windows(first,last)))
    # The provider may reject range syntax while accepting its documented
    # single-date scoreboard requests. Retry only failed/empty windows.
    retry=[a+timedelta(days=i) for a,b,board,_ in blocks
           if board is None or not board["events"] for i in range((b-a).days+1)]
    def daily(day):
        try:
            board,sha=fallback(day);return day,day,board,sha
        except (OSError,ValueError,KeyError,TimeoutError):return day,day,None,None
    with ThreadPoolExecutor(max_workers=6) as pool:
        recovered=list(pool.map(daily,retry))
    final=[x for x in blocks if x[2] is not None and x[2]["events"]]+recovered
    report=normalize(ratings,final,first,last,now)
    report["retrievalAudit"]={"rangeWindows":len(blocks),"rangeUnavailable":sum(b[2] is None for b in blocks),
        "rangeEmpty":sum(b[2] is not None and not b[2]["events"] for b in blocks),
        "dailyRetries":len(retry),"dailyRetrieved":sum(b[2] is not None for b in recovered)}
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--ratings",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    d=build(json.loads(a.ratings.read_text()));a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Remaining schedule:",json.dumps({k:d[k] for k in ("status","firstDate","lastDate","fixtureCount","candidateCount","linkedCandidates","fractionMeetingMinimum","dateCoverage","rejections","retrievalAudit")}))
if __name__=="__main__":main()
