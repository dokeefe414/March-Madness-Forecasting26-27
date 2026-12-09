"""Prior-date schedule strength, congestion, and performance dispersion.

Separate Kaggle team and ESPN player cohorts. No invented geographic or
conference data and no retrospective target-lineup leakage.
"""
from __future__ import annotations
import argparse,json,math
from collections import defaultdict,Counter
from datetime import datetime,timezone,date
from pathlib import Path
from .matchup_context import TRAIN,SELECT,TEST,season_rows,clip,logistic,logit
from .matchup_context_shadow import correction
from .preseason_priors import history_for,PriorFilter
from .adaptive_selection import PRIOR
from .state_space_v2 import historical_row
from .state_space_v2_backtest import compare
from .download import download_all,COMMIT,FILES
from .elo_v2_historical import read_games
from .elo_v3_box_historical import download_detailed,parse_detail,DETAIL_COMMIT,DETAIL_BLOB_SHA1
from . import player_adjusted as player
from .player_intelligence import parse,totals,empty,add

VERSION="expanded-pregame-features-v1"
PENALTIES=(.02,.08,.2)
BLENDS=(0.,.25,.5,.75,1.)
TEAM_GROUPS={
 "scheduleStrength":("opponentSkillLast5","opponentSkillLast10","opponentSkillSeason","opponentSkill14Days","priorOpponentStrength"),
 "congestion":("games7Days","games14Days","daysSinceGame","priorAwayShare"),
 "variability":("residualSDLast5","residualSDLast10","residualSDSeason","negativeResidualShare","absoluteResidual","scoringSD"),
}
PLAYER_GROUPS={
 "returningProduction":("returningPriorPointsShare","returningPriorAssistsShare","returningPriorAttemptsShare","priorMinutesCoverage"),
 "priorPlayerRates":("priorEfg","priorFtRate","priorAssistRate","priorTurnoverRate"),
 "rotationChanges":("last3Overlap","currentConcentration","recentConcentration","rotationSize"),
}
def avg(a):return sum(a)/len(a) if a else 0.
def sd(a,prior=0.,n0=4):
    # Shrink observed variance toward a fixed population scale, avoiding
    # high-confidence estimates from two or three games.
    if not a:return prior
    mu=avg(a)
    return math.sqrt((sum((v-mu)**2 for v in a)+n0*prior**2)/(len(a)+n0))
def team_profile(h,day):
    if len(h)<5:return None
    last5=h[-5:];last10=h[-10:];recent=[v for v in h if day-v["day"]<=14]
    def strength(rs):return clip(avg([v["opp"] for v in rs])/200)
    def dispersion(rs):return clip((sd([v["residual"] for v in rs],1.)-1.))
    return {
      "scheduleStrength":[strength(last5),strength(last10),strength(h),strength(recent),clip(avg([v["oppPrior"] for v in h])/200)],
      "congestion":[sum(day-v["day"]<=7 for v in h)/4,sum(day-v["day"]<=14 for v in h)/7,min(14,day-h[-1]["day"])/7,avg([v["away"] for v in last10])],
      "variability":[dispersion(last5),dispersion(last10),dispersion(h),avg([v["residual"]<-.5 for v in last10]),avg([abs(v["residual"]) for v in last10]),clip((sd([v["points"] for v in last10],12.)-12)/12)]}
def team_rows(raw,pairs,history,y):
    prior={t:v["rating"] for t,v in history[y-1].items()}
    control=season_rows(raw[y],pairs[y],prior,True,initial_filter=PriorFilter(history,y,PRIOR))
    by={r["id"]:r for r in control};games=defaultdict(list);states=defaultdict(list);out=[]
    if len(by)!=len(raw[y]):raise ValueError("Duplicate game ID")
    model=PriorFilter(history,y,PRIOR)
    for g in raw[y]:games[g.day_num].append(g)
    for day,batch in sorted(games.items()):
        updates=defaultdict(list);obs=[]
        for g in sorted(batch,key=lambda x:x.contest_id):
            h,a,m,v=historical_row(g);r=by[g.contest_id]
            if not math.isclose(model.predict(h,a,v),r["p"],abs_tol=1e-12) or r["y"]!=int(m>0):raise ValueError("Control replay mismatch")
            hp,ap=team_profile(states[h],day),team_profile(states[a],day)
            eligible=hp is not None and ap is not None
            groups={k:[clip(x-z) for x,z in zip(hp[k],ap[k])] if eligible else [0.]*len(names) for k,names in TEAM_GROUPS.items()}
            p=correction(r["p"],r["x"],v=="neutral")[-1]
            out.append({**r,"p":p,"groups":groups,"eligible":eligible,"early":min(len(states[h]),len(states[a]))<12})
            x,z=model.state(h).mean,model.state(a).mean
            residual=clip((max(-400,min(400,18*m))-(x-z))/225)
            hs,as_=(g.winner_score,g.loser_score) if h==g.winner else (g.loser_score,g.winner_score)
            # WLoc describes the historical site; no venue inference from
            # current school, no geographical mileage. Skill update masked.
            updates[h].append({"day":day,"opp":z-1500,"oppPrior":prior.get(a,1500)-1500,"residual":residual,"points":hs,"away":0.})
            updates[a].append({"day":day,"opp":x-1500,"oppPrior":prior.get(h,1500)-1500,"residual":-residual,"points":as_,"away":float(v=="home")})
            obs.append((h,a,m,"unknown"))
        for t,rs in updates.items():states[t].extend(rs)
        model.update_day(obs)
    return out

def rotation_profile(team,observed,previous,owners,last):
    prior=previous.get(team,{})
    total=sum(p["minutes"] for p in observed.values())
    if not total or len(last)<3:return None
    active={a:p for a,p in observed.items() if p["minutes"]>0}
    returning={a for a in active if owners.get(a)=={team}}
    def share(k):
        den=sum(p[k] for p in prior.values())
        return sum(prior[a][k] for a in returning)/den if den else 0.
    # Weight prior player rates by earlier current-season observed minutes.
    # Avoid using the actual target rotation. Ambiguous ownership excluded.
    vals=[];weight=0.
    for a,p in active.items():
        ids=owners.get(a,set())
        if len(ids)!=1:continue
        old=previous[next(iter(ids))][a]
        if old["minutes"]<100:continue
        m=p["minutes"];fga=old["field_goals_attempted"]
        vals.append((m,((old["field_goals_made"]+.5*old["three_point_field_goals_made"]+25)/(fga+50)-.5)/.1,
            ((old["free_throws_attempted"]+15)/(fga+50)-.3)/.2,
            ((old["assists"]+5)/(old["minutes"]+100)*40-2)/3,
            ((old["turnovers"]+5)/(old["minutes"]+100)*40-2)/3))
        weight+=m
    if weight/total<.5:return None
    def distribution(rs):
        sums=Counter()
        for r in rs:sums.update(r)
        den=sum(sums.values());return {a:m/den for a,m in sums.items()} if den else {}
    recent=distribution(last[-3:]);season={a:p["minutes"]/total for a,p in active.items()}
    overlap=sum(min(v,season.get(a,0)) for a,v in recent.items())
    return {"returningProduction":[share("points"),share("assists"),share("field_goals_attempted"),weight/total],
        "priorPlayerRates":[clip(sum(v[0]*v[i] for v in vals)/weight) for i in range(1,5)],
        "rotationChanges":[overlap,sum(v*v for v in season.values()),sum(v*v for v in recent.values()),len(active)/15]}
def rotation_rows(games,previous,schedule,prior_schedule):
    prior,owners=totals(player.align(previous,prior_schedule))
    observed=defaultdict(lambda:defaultdict(empty));last=defaultdict(list);days=defaultdict(list);out={}
    for g in player.align(games,schedule):days[g["date"]].append(g)
    for day,batch in sorted(days.items()):
        for g in batch:
            s=g["schedule"];h,a=s["home"],s["away"]
            x,z=rotation_profile(h,observed[h],prior,owners,last[h]),rotation_profile(a,observed[a],prior,owners,last[a])
            ok=x is not None and z is not None
            out[g["id"]]={"eligible":ok,"groups":{k:[clip(v-w) for v,w in zip(x[k],z[k])] if ok else [0.]*len(n) for k,n in PLAYER_GROUPS.items()}}
        updates=defaultdict(Counter)
        for g in batch:
            for t,s in g["sides"].items():
                for a,p in s["players"].items():
                    add(observed[t][a],p);updates[t][a]+=p["minutes"]
        for t,v in updates.items():last[t].append(v)
    return out

def design(rows,groups):
    return [{**r,"extra":[v for k in groups for v in r["groups"][k]]} for r in rows]
def apply(rows,w,blend):
    return [{**r,"p":(1-blend)*r["p"]+blend*player.adjust(r,"extra","p",w) if r["eligible"] else r["p"]} for r in rows]
def choose(fit,check,groups):
    fit=design(fit,groups);check=design(check,groups);eligible=[r for r in fit if r["eligible"]]
    if len(eligible)<200:raise ValueError("Insufficient feature training coverage")
    trials=[]
    for penalty in PENALTIES:
        w=player.fit(eligible,"extra","p",penalty)
        for z in BLENDS:
            pred=apply(check,w,z);b=avg([(r["p"]-r["y"])**2 for r in pred])
            trials.append({"penalty":penalty,"blend":z,"weights":w,"brier":b,"objective":b+.00025*z*z})
    return min(trials,key=lambda r:(r["objective"],r["blend"],-r["penalty"])),trials
def paired(a,b):
    if len(a)!=len(b) or any((x["season"],x["id"])!=(y["season"],y["id"]) for x,y in zip(a,b)):raise ValueError("Unmatched contests")
    return compare(a,b)
def benchmark(rows,train,select,test,groups):
    fit=[r for y in train for r in rows[y]];check=[r for y in select for r in rows[y]]
    hold=[r for y in test for r in rows[y]]
    models={};configs=[(k,(k,)) for k in groups]+[("combined",tuple(groups))]
    for key,ks in configs:
        best,trials=choose(fit,check,ks)
        pred=apply(design(hold,ks),best["weights"],best["blend"])
        result=paired(hold,pred)
        by=[{"season":y,**paired([r for r in hold if r["season"]==y],[r for r in pred if r["season"]==y])} for y in test]
        a,b=result["baseline"],result["candidate"]
        gate=bool(best["blend"]>0 and result["gain"]>=.001 and result["dateBlock95"] and result["dateBlock95"][0]>0 and b["logLoss"]<=a["logLoss"] and b["ece"]<=a["ece"]+.005 and sum(v["gain"]>0 for v in by)>=math.ceil(.8*len(test)))
        models[key]={"selected":best,"trials":trials,"holdout":result,"bySeason":by,"historicalGate":gate,
          "eligibleHoldout":paired([r for r in hold if r["eligible"]],[r for r in pred if r["eligible"]])}
    # Choose on selection only; no winner picking by later holdout.
    winner=min(models,key=lambda k:(models[k]["selected"]["objective"],models[k]["selected"]["blend"],k))
    return {"fitGames":len(fit),"selectionGames":len(check),"holdoutGames":len(hold),"eligibleGames":sum(r["eligible"] for r in hold),
      "selectedGroup":winner,"historicalGate":models[winner]["historicalGate"],"models":models,"featureGroups":{k:list(v) for k,v in groups.items()}}
def run_team(folder):
    download_all(folder);raw,_=read_games((folder/"MRegularSeasonCompactResults.csv").read_bytes())
    years=(*TRAIN,*SELECT,*TEST);pairs,coverage=parse_detail(download_detailed(),raw,years)
    for y in years:
        if len(raw[y])<3000 or max(g.day_num for g in raw[y])!=132 or coverage["coverageBySeason"][str(y)]["coverage"]<.9:raise ValueError("Incomplete team source")
    history=history_for(raw,(y-1 for y in years));rows={y:team_rows(raw,pairs,history,y) for y in years}
    return benchmark(rows,TRAIN,SELECT,TEST,TEAM_GROUPS)
def run_players(folder):
    g={};s={};audit={}
    for y in player.PLAYER:
        pr,pm=player.download(y,"player",folder);sr,sm=player.download(y,"schedule",folder)
        g[y],pa=parse(pr,y,date(y,5,1));s[y]=player.schedule_index(sr,y)
        if len(g[y])<3000 or len(s[y])<3000 or len(player.align(g[y],s[y]))/len(g[y])<.9 or pa["lastGameDate"]<f"{y}-03-01":raise ValueError("Incomplete player source")
        audit[str(y)]={"player":pm,"schedule":sm}
    ys=(*player.TRAIN,player.SELECT,*player.TEST)
    rows={y:player.rows_for(y,g[y],g[y-1],s[y],s[y-1]) for y in ys}
    old=player.evaluate(rows,audit)
    for y in ys:
        rot=rotation_rows(g[y],g[y-1],s[y],s[y-1])
        if set(rot)!={r["id"] for r in rows[y]}:raise ValueError("Player game cohort mismatch")
        for r in rows[y]:
            v=rot[r["id"]];r.update(v);r["p"]=r["candidate"]
    result=benchmark(rows,player.TRAIN,(player.SELECT,),player.TEST,PLAYER_GROUPS)
    return {**result,"originalPlayerControl":old["holdout"]["playerVsTeam"],"sourceAudit":audit}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);p.add_argument("--data-dir",type=Path,default=Path("research/data/raw"));p.add_argument("--player-dir",type=Path,default=Path("research/data/player-benchmark"));a=p.parse_args()
    team=run_team(a.data_dir);players=run_players(a.player_dir)
    d={"schemaVersion":1,"modelVersion":VERSION,"automaticPromotion":False,"generatedAtUtc":datetime.now(timezone.utc).isoformat(),"team":team,"player":players,
       "source":{"compactCommit":COMMIT,"compactBlob":FILES["MRegularSeasonCompactResults.csv"],"detailCommit":DETAIL_COMMIT,"detailBlob":DETAIL_BLOB_SHA1},
       "unavailable":{"travelMiles":"No verified historical arena coordinates or itineraries; congestion and prior away designations are not distance.","conferenceStrength":"No season-specific conference membership in pinned historical source; do not backfill current conferences.","individualDefense":"No validated player defensive events or lineup possessions in current schema; offensive box rates are not defensive impact.","pregameRoster":"Observed prior rotations are not announced lineups or preseason roster retention."},
       "policy":"Two separate source cohorts; no cross-provider identity guess. Team prior-date opponent skill at actual earlier encounters, recent/season schedule strengths, rest/congestion and shrunk residual/score dispersion. Historical skill update masked; past WLoc known for congestion only. Player previous-season production and prior scoring/assist/turnover rates weighted by earlier observed minutes, rotation overlap/concentration; unique athlete ownership and >=50% minute rate coverage. Strict same-date freeze, missing support gives exact baseline. Fit ridge logit offsets on development, select group/penalty/blend on separate selection, test same games on later seasons. ESPN control is existing team+player benchmark, not Kaggle control. Gates require .001 Brier gain, positive date-block interval, nonworse log loss, ECE tolerance and 80% positive seasons. Previously examined holdouts; no prospective validation, production or ledger changes."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("Expanded pregame data:",json.dumps({k:{j:d[k][j] for j in ("fitGames","selectionGames","holdoutGames","eligibleGames","selectedGroup","historicalGate","models")} for k in ("team","player")}))
if __name__=="__main__":main()
