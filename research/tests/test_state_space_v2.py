import unittest
from datetime import datetime,timedelta,timezone
from forecast.core import Game
from forecast.state_space_v2 import Filter,BASE,GRID,replay,live_fit,known_venues
class VenueStateTests(unittest.TestCase):
    def test_venue_symmetry_and_unknown_uncertainty(self):
        m=Filter(GRID[-1])
        self.assertAlmostEqual(m.predict("a","b","neutral"),.5)
        self.assertAlmostEqual(m.predict("a","b","home")+m.predict("b","a","away"),1.)
        self.assertGreater(m.predict("a","b","home"),.5)
        a,b=Filter(BASE),Filter(BASE)
        a.update_day([("a","b",10,"neutral")]);b.update_day([("a","b",10,"unknown")])
        self.assertGreater(b.state("a").variance,a.state("a").variance)
    def test_frozen_date_and_prior(self):
        a=Game(2025,1,1,2,80,70,"H");b=Game(2025,1,1,1,3,80,70,"N")
        c=GRID[-1]
        x,_=replay([a,b],c,{1:1660.})
        y,_=replay([Game(2025,1,2,1,99,60,"A"),b],c,{1:1660.})
        self.assertEqual(next(r["p"] for r in x if r["venue"]=="neutral"),next(r["p"] for r in y if r["venue"]=="neutral"))
        self.assertGreater(Filter(c,{1:1660.}).predict(1,2,"neutral"),.5)
    def test_live_venue_asof_and_exact_score(self):
        at=datetime(2026,12,7,tzinfo=timezone.utc)
        r={"date":"2026-12-05","home":"a","away":"b","h":80,"a":70,"neutral":True,"at":at-timedelta(days=3),"settled":at-timedelta(days=1)}
        self.assertEqual(known_venues([r],at)[("2026-12-05","b","a",70,80)],"neutral")
        g={"date":"2026-12-05","home":"a","away":"b","homeScore":80,"awayScore":70}
        same={"date":"2026-12-07","home":"a","away":"b","homeScore":90,"awayScore":80}
        a,n,d=live_fit([g,same],{},[r],"2026-12-07",at,BASE)
        self.assertEqual(n,{"neutral":1});self.assertEqual(d,"2026-12-05")
        b,n,_=live_fit([g],{},[{**r,"settled":at}],"2026-12-07",at,BASE)
        self.assertEqual(n,{"unknown":1})
        self.assertNotEqual(a.state("a").mean,b.state("a").mean)
    def test_conflicting_venue_withheld(self):
        at=datetime(2026,12,7,tzinfo=timezone.utc)
        r={"date":"2026-12-05","home":"a","away":"b","h":80,"a":70,"neutral":True,"at":at-timedelta(days=3),"settled":at-timedelta(days=1)}
        self.assertEqual(known_venues([r,{**r,"neutral":False}],at),{})
