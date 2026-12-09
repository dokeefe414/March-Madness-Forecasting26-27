import unittest
from forecast.historical_integration import group_members,venue_index,build_rows,coverage,roster_audit
class IntegrationTests(unittest.TestCase):
    def test_conflicts_and_season(self):
        groups=[{"league":"mbb","season":"2025","group_id":i,"level":l,"name":n} for i,l,n in [("d","subdivision","Division I"),("c","conference","Example"),("e","conference","Other")]]
        def m(t,c,y="2025"):return {"league":"mbb","season":y,"team_id":t,"subdivision_id":"d","conference_id":c}
        r=group_members(groups,[m("1","c"),m("2","c"),m("2","e"),m("3","c","2024")],2025)
        self.assertEqual(set(r),{"1"});self.assertTrue(r["1"]["di"])
    def test_same_date_and_unknown_venue(self):
        def s(i,d):return {"id":str(i),"date":d,"home":"1","away":"2","h":80,"a":70,"neutral":False}
        ss={str(i):s(i,d) for i,d in [(1,"2024-11-01"),(2,"2024-11-01"),(3,"2024-11-02"),(4,"2024-11-03")]}
        mem={t:{"di":True,"conferenceId":"c"} for t in ("1","2")}
        v={str(i):{"id":str(i),"state":"PA"} for i in (1,2,3,4)}
        a=build_rows(2025,ss,mem,v,[],[]);b=build_rows(2025,{k:ss[k] for k in ("1","2")},mem,v,[],[])
        self.assertEqual(a[:2],b)
        self.assertIsNone(a[2]["features"]["home"]["previousVenueChanged"])
        self.assertTrue(a[3]["features"]["home"]["previousVenueChanged"])
        self.assertFalse(a[3]["features"]["home"]["previousStateChanged"])
        self.assertEqual(coverage(a)["previousVenueGames"],1)
    def test_venue_mismatch_and_roster_not_pregame(self):
        ss={"1":{"id":"1","date":"2024-11-01","home":"1","away":"2","h":80,"a":70}}
        row={"game_id":1,"game_date":"2024-11-01","home_id":1,"away_id":2,"home_score":81,"away_score":70,"venue_id":3,"venue_full_name":"Arena","venue_address_city":"City","venue_address_state":"PA"}
        self.assertEqual(venue_index([row],ss),{})
        row["home_score"]=80
        self.assertEqual(venue_index([row],ss)["1"]["id"],"3")
        self.assertFalse(roster_audit([{"season":2025,"team_id":1,"athlete_id":2}],2025,[])["pregameEligible"])
    def test_rotation_independent_of_target_box_availability(self):
        from forecast.player_intelligence import empty
        ss={};games=[]
        for i in range(1,5):
            day=f"2024-11-0{i}";gid=str(i)
            ss[gid]={"id":gid,"date":day,"home":"1","away":"2","h":80,"a":70,"neutral":True}
            sides={}
            for t,score in (("1",80),("2",70)):
                p=empty();p["minutes"]=40;p["points"]=score
                sides[t]={"score":score,"players":{t:p}}
            games.append({"id":gid,"date":day,"sides":sides})
        mem={t:{"di":True,"conferenceId":"c"} for t in ("1","2")}
        full=build_rows(2025,ss,mem,{},games,[])
        missing=build_rows(2025,ss,mem,{},games[:3],[])
        self.assertEqual(full[-1],missing[-1])
        self.assertIsNotNone(missing[-1]["features"]["home"]["observedRotation"])
