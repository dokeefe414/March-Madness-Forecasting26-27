"""Contender transitions and first-published source-date captures."""
from __future__ import annotations
import argparse,json,math
from datetime import date,datetime
from pathlib import Path
from .championship_checklist import METRICS,MODES,compact

def rules(p,mode):
    base=p["historicalRule"] if mode in ("historical","advancedHistorical") else p["developmentRule"]
    if not mode.startswith("advanced"):return base
    extra=p.get(mode+"Rule")
    return {**base,**extra} if extra is not None else None

def values(row,mode):
    return {k:v["value"] for k,v in row["checks"][mode]["metrics"].items()} if row and mode in row["checks"] else None

def status(vals,rule):
    if vals is None:return "unassessed"
    checks=[]
    for key,label,rkey,unit,direction in METRICS:
        limit=rule.get(rkey)
        if limit is None:continue
        v=vals.get(key)
        checks.append(None if v is None else (limit-v if direction=="max" else v-limit)>=-1e-12)
    return "unassessed" if not checks or None in checks else "matches" if all(checks) else "outside"

def transition(a,b,mode,names):
    old,new=rules(a,mode),rules(b,mode)
    if old is None or new is None:return {"status":"unavailable"}
    groups={k:[] for k in ("entered","exited","newlyAssessed","lostAssessment")}
    movers=[]
    for tid in sorted(set(a["teams"])|set(b["teams"])):
        ar,br=a["teams"].get(tid),b["teams"].get(tid)
        x,y=values(ar,mode),values(br,mode)
        before,after=status(x,old),status(y,new)
        for row,s in ((ar,before),(br,after)):
            if row and mode in row["checks"] and row["checks"][mode]["status"]!=s:raise ValueError("Checklist disagreement")
        delta=ar["rank"]-br["rank"] if ar and br else None
        cause=None;changes=[]
        if before!=after and before!="unassessed" and after!="unassessed":
            m,t=status(y,old),status(x,new)
            if "unassessed" in (m,t):cause="changed-evidence-or-rule"
            elif m==after and t==after:cause="either-sufficient"
            elif m==after:cause="metrics-sufficient"
            elif t==after:cause="thresholds-sufficient"
            else:cause="joint-change"
        if x is not None and y is not None and before!=after:
            for key,label,rkey,unit,direction in METRICS:
                ot,nt=old.get(rkey),new.get(rkey)
                if ot is None and nt is None:continue
                os=ar["checks"][mode]["metrics"].get(key,{}).get("status")
                ns=br["checks"][mode]["metrics"].get(key,{}).get("status")
                if os!=ns or ot!=nt:changes.append({"label":label,"unit":unit,"oldValue":x.get(key),"newValue":y.get(key),"oldThreshold":ot,"newThreshold":nt,"oldStatus":os,"newStatus":ns})
        record={"teamId":tid,"team":names.get(tid,tid),"before":before,"after":after,"cause":cause,"rankChange":delta,"changes":changes}
        if before=="outside" and after=="matches":groups["entered"].append(record)
        elif before=="matches" and after=="outside":groups["exited"].append(record)
        elif before=="unassessed" and after!="unassessed":groups["newlyAssessed"].append(record)
        elif before!="unassessed" and after=="unassessed":groups["lostAssessment"].append(record)
        if delta and before!="unassessed" and after!="unassessed":movers.append(record)
    return {"status":"ready","oldCount":a["counts"][mode],"newCount":b["counts"][mode],**groups,
        "rankRisers":sorted((r for r in movers if r["rankChange"]>0),key=lambda r:(-r["rankChange"],r["team"]))[:10],
        "rankFallers":sorted((r for r in movers if r["rankChange"]<0),key=lambda r:(r["rankChange"],r["team"]))[:10],
        "thresholdChanges":[{"key":k,"old":old.get(k),"new":new.get(k)} for k in sorted(set(old)|set(new)) if old.get(k)!=new.get(k)]}

def compare(a,b,names,kind):
    if a["date"]>=b["date"]:raise ValueError("Comparison dates must increase")
    return {"kind":kind,"from":a["date"],"to":b["date"],"modes":{m:transition(a,b,m,names) for m in MODES}}

def capture(report):
    if report.get("modelVersion")!="champion-profile-v1" or report.get("season")!=2027 or report.get("automaticPromotion") is not False:raise ValueError("Unexpected profile")
    s=report["stage"]
    return {"schemaVersion":1,"modelVersion":"championship-capture-v1","profileVersion":report["modelVersion"],"season":2027,"sourceDate":s["asOf"],"sourceRetrievedAtUtc":s["retrievedAtUtc"],"generatedAtUtc":report["generatedAtUtc"],"source":report["source"],"names":{t["teamId"]:t["team"] for t in report["teams"]},"checkpoint":compact(report)}

def verify(c):
    if c.get("schemaVersion")!=1 or c.get("modelVersion")!="championship-capture-v1" or c.get("profileVersion")!="champion-profile-v1" or c.get("season")!=2027:raise ValueError("Capture version")
    day=date.fromisoformat(c["sourceDate"]);stamp=datetime.fromisoformat(c["sourceRetrievedAtUtc"].replace("Z","+00:00"))
    if not date(2026,11,1)<=day<=date(2027,3,14) or stamp.tzinfo is None or stamp.date()<day:raise ValueError("Capture date")
    p=c["checkpoint"]
    if not p["teams"] or p["date"]!=c["sourceDate"] or set(p["teams"])!=set(c["names"]):raise ValueError("Capture identities")
    for mode in MODES:
        rule=rules(p,mode)
        if rule is None:raise ValueError("Incomplete capture")
        count=0
        for row in p["teams"].values():
            v=values(row,mode)
            if v is None or any(x is not None and (type(x) not in (int,float) or not math.isfinite(x)) for x in v.values()):raise ValueError("Capture metrics")
            s=status(v,rule)
            if s!=row["checks"][mode]["status"]:raise ValueError("Capture status")
            count+=s=="matches"
        if count!=p["counts"][mode]:raise ValueError("Capture count")
    return c

def build(report,folder):
    c=verify(capture(report));p=c["checkpoint"];names=c["names"];prior=None
    for path in sorted(folder.glob("202?-??-??.json"),reverse=True):
        if path.stem>=c["sourceDate"]:continue
        q=verify(json.loads(path.read_text()))
        if q["sourceDate"]!=path.stem:raise ValueError("Capture filename")
        if q["source"]==c["source"]:prior=q;break
    weekly=report.get("timeline",{}).get("checkpoints",[])
    daily=report.get("dailyComparison")
    d={"schemaVersion":1,"modelVersion":"championship-movement-v1","sourceRetrievedAtUtc":c["sourceRetrievedAtUtc"],"asOf":c["sourceDate"],
       "publishedComparison":compare(prior["checkpoint"],p,{**prior["names"],**names},"first-published-source-date") if prior else None,
       "dailyComparison":compare(daily,p,names,"reconstructed-prior-game-date") if daily else None,
       "weeklyComparison":compare(weekly[-2],p,names,"reconstructed-weekly") if len(weekly)>1 else None,
       "policy":"First successful published source-date captures are separate from reconstructed comparisons. Same-day refreshes do not overwrite captures. Reconstructed dates use current source and identity knowledge; source revisions can change them. Counterfactual metric/threshold attribution is descriptive, not causal. Ranks depend on other teams. Missing evidence is not elimination. No title probability."}
    return d,c

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest="cmd",required=True)
    a=s.add_parser("build")
    for k in ("profile","archive","out","capture"):a.add_argument("--"+k,type=Path,required=True)
    a=s.add_parser("verify");a.add_argument("--capture",type=Path,required=True)
    a=p.parse_args()
    if a.cmd=="verify":print(verify(json.loads(a.capture.read_text()))["sourceDate"]);return
    d,c=build(json.loads(a.profile.read_text()),a.archive)
    for path,obj in ((a.out,d),(a.capture,c)):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(obj,separators=(",",":"),allow_nan=False)+"\n")
    print("Contender movement:",json.dumps({k: {m:{f:len(v[f]) if isinstance(v[f],list) else v[f] for f in ("oldCount","newCount","entered","exited","newlyAssessed","lostAssessment")} for m,v in d[k]["modes"].items() if v["status"]=="ready"} if d[k] else None for k in ("publishedComparison","dailyComparison","weeklyComparison")}))
if __name__=="__main__":main()
