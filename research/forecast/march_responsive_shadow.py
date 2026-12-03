"""Pinned, date-frozen responsive Elo forecast receipts.

Shared parameter identity with the display ranking; no historical backfill.
The capture's prior/box source contracts are enforced by MarchPregame.
"""
from __future__ import annotations
import math
from .elo_v3 import probability

DISPLAY_CONFIG=(24.,.5,72.,.55)
VERSION="elo3-responsive-v1"
CONFIG_ID="elo3-responsive-k24-m50-cap72-pr55"
LABEL="Elo 3.1 Responsive shadow"

def make_receipt(model,prior,hi,ai,neutral,day,trained,source_stamp,prior_at,source_games,paired_boxes):
    if not trained or trained>=day or hi not in prior or ai not in prior or not paired_boxes:
        return None
    if hi==ai:raise ValueError("Invalid responsive matchup")
    h=model["powerRatings"].get(hi,prior[hi])
    a=model["powerRatings"].get(ai,prior[ai])
    temp=model["nextForecastTemperature"]
    advantage=0. if neutral else model["finalHomeAdvantage"]
    return {"modelVersion":VERSION,"configId":CONFIG_ID,"config":list(DISPLAY_CONFIG),
            "ratingRetrievedAtUtc":source_stamp,"priorGeneratedAtUtc":prior_at,
            "cutoffExclusive":day,"trainedThroughDate":trained,"sourceGames":source_games,
            "pairedBoxGames":paired_boxes,"homePrior":prior[hi],"awayPrior":prior[ai],
            "homePower":h,"awayPower":a,"temperature":temp,"venueAdjustment":advantage,
            "neutralSite":bool(neutral),
            "homeWinProbability":round(probability(h-a+advantage,temp),7),
            "automaticPromotion":False}

def validate_receipt(item,march,pred,snap):
    if not isinstance(item,dict) or item.get("modelVersion")!=VERSION or item.get("configId")!=CONFIG_ID or tuple(item.get("config",()))!=DISPLAY_CONFIG or item.get("automaticPromotion") is not False:
        raise ValueError("Unpinned responsive forecast")
    day=pred["scheduledEasternDate"]
    if item.get("ratingRetrievedAtUtc")!=snap["ratingRetrievedAtUtc"] or item.get("cutoffExclusive")!=day:
        raise ValueError("Responsive source mismatch")
    trained=item.get("trainedThroughDate")
    if not trained or trained>=day or trained!=march["trainedThroughDate"]:
        raise ValueError("Responsive same-date leakage")
    if not item.get("priorGeneratedAtUtc") or item["priorGeneratedAtUtc"]!=march.get("priorGeneratedAtUtc") or march["priorTeams"]<2:
        raise ValueError("Responsive prior provenance mismatch")
    if item.get("sourceGames")!=march["sourceGames"] or item.get("pairedBoxGames")!=march["pairedBoxGames"] or not 0<item["pairedBoxGames"]<=item["sourceGames"]:
        raise ValueError("Responsive source coverage mismatch")
    for key in ("homePrior","awayPrior","homePower","awayPower","temperature","venueAdjustment","homeWinProbability"):
        x=item.get(key)
        if type(x) not in (float,int) or not math.isfinite(x):raise ValueError("Invalid responsive numeric field")
    if not all(1412<=item[k]<=1588 for k in ("homePrior","awayPrior")):
        raise ValueError("Unverified responsive prior")
    if not all(500<=item[k]<=2500 for k in ("homePower","awayPower")) or item["temperature"] not in (.8,.9,1.,1.1,1.2,1.35):
        raise ValueError("Invalid responsive model power/temperature")
    neutral=item.get("neutralSite")
    if type(neutral) is not bool or neutral!=bool(pred.get("neutralSite",False)):
        raise ValueError("Responsive venue mismatch")
    venue=item["venueAdjustment"]
    if (neutral and venue!=0) or (not neutral and not 15<=venue<=110):
        raise ValueError("Invalid responsive venue adjustment")
    p=item["homeWinProbability"]
    if not 0<p<1 or abs(probability(item["homePower"]-item["awayPower"]+venue,item["temperature"])-p)>1e-7:
        raise ValueError("Responsive probability cannot be reproduced")
