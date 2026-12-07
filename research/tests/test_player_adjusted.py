import unittest
from forecast.player_adjusted import schedule_index,align,fit,adjust,player_features,rows_for
from forecast.player_intelligence import parse
from test_player_intelligence import rows
from datetime import date

class PlayerAdjustedTests(unittest.TestCase):
    def fixture(self,year,days):
        raw=[];schedule=[]
        for i in range(1,days+1):
            day=f"{year-1}-11-{i:02}";gid=year*100+i
            raw+=rows(year,day,gid)
            schedule.append(dict(game_id=gid,game_date=day,season=year,season_type=2,home_id=1,away_id=2,home_score=80,away_score=70,neutral_site=False,status_type_name="STATUS_FINAL",status_type_completed=True))
        return parse(raw,year,date(year,5,1))[0],schedule_index(schedule,year)
    def test_exact_match_and_frozen_features(self):
        prev,ps=self.fixture(2025,5);g,s=self.fixture(2026,5)
        self.assertEqual(len(align(g,s)),5)
        r=rows_for(2026,g,prev,s,ps)
        short=rows_for(2026,g[:4],prev,{k:v for k,v in s.items() if v["date"]<"2025-11-05"},ps)
        self.assertEqual(r[:4],short)
        self.assertFalse(r[2]["eligible"]);self.assertTrue(r[3]["eligible"])
        bad={k:dict(v) for k,v in s.items()};bad[g[0]["id"]]["h"]=81
        self.assertEqual(len(align(g,bad)),4)
    def test_offset_fit(self):
        data=[{"p":.5,"y":1,"player":[1.]}]*20
        w=fit(data,"player","p",.04)
        self.assertGreater(adjust(data[0],"player","p",w),.5)
        self.assertIsNone(player_features(None))
