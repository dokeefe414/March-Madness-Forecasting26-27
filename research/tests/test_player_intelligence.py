import unittest
from datetime import date
from forecast.player_intelligence import parse,replay,profile,matching

def rows(year,day,gid,ids=("1","2"),players=None):
    out=[]
    for i,t in enumerate(ids):
        for j in range(5):
            aid=players[i][j] if players else str(i*10+j+1)
            pts=16 if i==0 else 14
            out.append({"season":year,"season_type":2,"game_id":gid,"game_date":day,"team_id":t,"opponent_team_id":ids[1-i],"athlete_id":aid,
            "minutes":40,"points":pts,"field_goals_made":pts//2,"field_goals_attempted":12,"three_point_field_goals_made":0,"free_throws_made":0,"free_throws_attempted":0,"turnovers":2,"assists":2,
            "team_score":80 if i==0 else 70,"opponent_team_score":70 if i==0 else 80,"did_not_play":False})
    return out
class PlayerTests(unittest.TestCase):
    def test_reject_bad_pair_duplicate_score(self):
        a=rows(2026,"2025-11-01",10)
        g,meta=parse(a,2026,date(2026,4,1));self.assertEqual(len(g),1)
        self.assertEqual(parse(a+[a[0]],2026,date(2026,4,1))[0],[])
        self.assertEqual(parse(a[:-1],2026,date(2026,4,1))[0],[])
        self.assertEqual(parse(a,2026,date(2025,11,1))[0],[])
    def test_causal_profiles_and_incoming(self):
        past,_=parse(rows(2025,"2024-11-01",1),2025,date(2026,1,1))
        current=[]
        for i in range(1,6):
            current+=rows(2026,f"2025-11-{i:02}",10+i,players=(["1","2","3","4","11"],["12","13","14","15","99"]))
        games,_=parse(current,2026,date(2026,1,1))
        a,latest=replay(games,past);b,_=replay(games[:4],past)
        self.assertIsNone(a[2]["features"]["1"])
        self.assertEqual(a[3]["features"],b[3]["features"])
        self.assertAlmostEqual(a[3]["features"]["1"]["returningMinuteShare"],.8)
        self.assertAlmostEqual(a[3]["features"]["1"]["incomingMinuteShare"],.2)
        self.assertAlmostEqual(a[3]["features"]["2"]["unknownMinuteShare"],.2)
        self.assertEqual(latest["1"]["games"],5)
    def test_verified_orientation(self):
        past,_=parse(rows(2025,"2024-11-01",1),2025,date(2026,1,1))
        allrows=sum((rows(2026,f"2025-11-{i:02}",10+i) for i in range(1,5)),[])
        g,_=parse(allrows,2026,date(2026,1,1));g,_=replay(g,past)
        ratings={"teams":[{"name":"A","espnSourceTeamId":"1"},{"name":"B","espnSourceTeamId":"2"}]}
        v={"id":"14","date":"2025-11-04","home":"B","away":"A","h":70,"a":80,"p":{"Production":.4},"y":0}
        self.assertEqual(len(matching(g,[v],ratings)[0]),1)
        self.assertEqual(len(matching(g,[{**v,"h":71}],ratings)[0]),0)
