import json
import math
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from subprocess import run as subprocess_run
import sys
from football_lab.physics import Ball,G,Player,Profile,reserve_step
from football_lab.experiment import load_scenarios,run

class PhysicsTests(unittest.TestCase):
    def test_sprint(self):
        p=Player("p",Profile(max_speed=8,acceleration=5,grip=1))
        for _ in range(2000):
            p.step((1,0),1,.001)
        self.assertLess(abs(p.speed-8*(1-math.exp(-5*2/8))),.01)

    def test_brake(self):
        p=Player("p",Profile(),vx=7)
        old=p.speed
        for _ in range(500):
            p.step((0,0),0,.01)
            self.assertLessEqual(p.speed,old+1e-9)
            self.assertGreaterEqual(p.vx,-1e-9)
            old=p.speed
        self.assertLess(p.speed,.001)

    def test_brake_near_zero_preserves_direction(self):
        for sign in (-1,1):
            p=Player("p",Profile(),vx=sign*5e-10,heading=0)
            for _ in range(100):
                old=p.speed
                p.step((0,0),0,.01)
                self.assertGreaterEqual(sign*p.vx,0)
                self.assertLessEqual(p.speed,old+1e-20)

    def test_turn(self):
        p=Player("p",Profile(),vx=6)
        p.step((0,1),.75,.01)
        self.assertGreater(p.vx,5.8)
        self.assertGreater(p.vy,0)
        self.assertLess(p.vy,.06)

    def test_external_velocity(self):
        p=Player("p",Profile(max_speed=8),vx=12)
        p.step((1,0),1,.01)
        self.assertGreater(p.speed,11.9)
        self.assertLess(p.speed,12)

    def test_kick_reach(self):
        p=Player("p",Profile(),x=10)
        b=Ball()
        self.assertFalse(b.kick(p,0,0,1)["accepted"])
        self.assertEqual(b.speed,0)

    def test_impulse(self):
        p=Player("p",Profile(),x=-.6)
        b=Ball()
        outcome=b.kick(p,0,0,.5)
        self.assertTrue(outcome["accepted"])
        self.assertAlmostEqual(b.vx,outcome["impulse"]/b.mass)
        self.assertAlmostEqual(b.vz,0)

    def test_ballistic(self):
        b=Ball(z=2,vx=3,vz=5)
        for _ in range(50):
            b.step(.01)
        self.assertAlmostEqual(b.x,1.5)
        self.assertAlmostEqual(b.z,2+5*.5-G*.5**2/2)

    def test_passive_energy(self):
        b=Ball(z=2,vx=4,vz=1)
        energy=lambda:.5*b.mass*b.speed**2+b.mass*G*(b.z-b.radius)
        old=energy()
        for _ in range(1000):
            b.step(.01)
            self.assertGreaterEqual(b.z,b.radius-1e-8)
            self.assertLessEqual(energy(),old+1e-7)
            old=energy()
        self.assertGreater(b.bounces,0)

    def test_reserve(self):
        r=reserve_step(1,.2,.3,2)
        self.assertAlmostEqual(r,.4+.6*math.exp(-1))
        for _ in range(1000):
            r=reserve_step(r,0,.3,.1)
            self.assertTrue(0<=r<=1)
        self.assertGreater(reserve_step(r,.1,0,1),r)

class ScenarioTests(unittest.TestCase):
    def test_reproducibility(self):
        for key,c in load_scenarios().items():
            with self.subTest(key=key):
                a,b=run(c),run(c)
                self.assertEqual(a,b)
                self.assertEqual(a["provenance"]["status"],"synthetic")
                self.assertAlmostEqual(a["frames"][-1]["t"],c["duration"])
                json.dumps(a,allow_nan=False)

    def test_kick_scenario(self):
        r=run(load_scenarios()["kick"])
        self.assertEqual([e["accepted"] for e in r["events"]],[False,True])
        self.assertGreater(r["metrics"]["ball"]["max_height_m"],.11)

    def test_convergence(self):
        a=load_scenarios()["sprint"]
        b=deepcopy(a)
        b["dt"]=.005
        self.assertLess(abs(run(a)["metrics"]["players"][0]["distance_m"]-run(b)["metrics"]["players"][0]["distance_m"]),.05)

    def test_fatigue(self):
        a,b=run(load_scenarios()["fatigue"])["frames"][-1]["players"]
        self.assertLess(a["capacity"],1)
        self.assertEqual(b["capacity"],1)

    def test_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess_run([sys.executable,"-m","football_lab","--scenario","kick","--output",tmp],check=True)
            html=(Path(tmp)/"lab.html").read_text(encoding="utf-8")
            self.assertNotIn("__LAB_DATA__",html)
            self.assertIn("central_contact",html)
            self.assertEqual(json.loads((Path(tmp)/"kick.json").read_text(encoding="utf-8"))["id"],"kick")

if __name__=="__main__":
    unittest.main()
