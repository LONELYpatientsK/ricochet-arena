import unittest
from math import pi
from game import Game, Bullet, Tank, HZ, Item
from maze import Maze
from rules import EXPERIMENTS


def field(mode='arsenal'):
    g=Game([0,1],set(),seed=17,mode=mode)
    g.maze=Maze(7,4)
    g.tanks=[Tank(0,1.5,1.5,0),Tank(1,5.5,1.5,pi)]
    g.phase='live'
    g.items=[]
    return g


def wait(g,n):
    for _ in range(n):
        g.tick({})


class NewModes(unittest.TestCase):
    def test_arsenal(self):
        g=Game([0,1],set(),mode='arsenal')
        features=set()
        for _ in range(5):
            features.add(g.feature)
            self.assertEqual(g.tanks[0].weapon,g.tanks[1].weapon)
            g._new_round()
        self.assertEqual(features,{'shield','gravity','cloak','rail','missile'})

    def test_missile(self):
        g=field()
        t=g.tanks[0]
        t.weapon,t.ammo='missile',1
        g.tick({0:{'s':True}})
        g.tick({0:{'f':1,'t':1}})
        self.assertEqual(t.x,1.5)
        self.assertGreater(g.bullets[0].uy,0)
        self.assertTrue(g.snapshot()['tanks'][0]['guiding'])

    def test_reflection(self):
        g=field()
        g.tanks[1].shield=150
        g.bullets=[Bullet(1,0,'missile',5.24,1.5,1,0,210)]
        g.tick({})
        b=g.bullets[0]
        self.assertEqual((b.owner,b.ux,b.kind),(1,-1,'normal'))
        wait(g,75)
        self.assertFalse(g.tanks[0].alive)
        self.assertTrue(g.tanks[1].alive)

    def test_rail(self):
        g=field()
        g.maze=Maze(7,4,[(3,0,3,3)])
        t=g.tanks[0]
        t.weapon,t.ammo='rail',1
        g.tanks[1].shield=100
        g.tick({0:{'s':True}})
        wait(g,47)
        self.assertTrue(g.tanks[1].alive)
        g.tick({})
        self.assertFalse(g.tanks[1].alive)
        self.assertEqual(g.last_hits[0]['kind'],'rail')

    def test_cloak(self):
        g=field()
        g.items=[Item(1.5,1.5,'cloak')]
        g.tick({})
        self.assertEqual(g.tanks[0].cloak,240)
        g.tick({0:{'s':True}})
        self.assertFalse(g.tanks[0].cloak)

    def test_gravity(self):
        g=field()
        g.tanks[0].weapon,g.tanks[0].ammo='gravity',1
        g.bullets=[Bullet(1,1,'normal',3,2.5,1,0,200)]
        g.tick({0:{'s':True}})
        self.assertLess(g.bullets[0].uy,0)
        wait(g,180)
        self.assertFalse(g.fields)

    def test_fair_flag_spawns(self):
        for n in range(2,7):
            for seed in range(20):
                g=Game(list(range(n)),set(),mode='flag',seed=seed)
                cell=tuple(map(int,g.flag))
                self.assertGreaterEqual(len(g.maze.neighbors[cell]),2)
                for t in g.tanks:
                    self.assertGreaterEqual(abs(t.x-g.flag[0])+abs(t.y-g.flag[1]),2)
                self.assertNotIn(g.flag,[(box.x,box.y) for box in g.items])

    def test_flag(self):
        g=field('flag')
        g.flag=(1.5,1.5)
        wait(g,60)
        self.assertEqual(g.scores[0],1)
        g.tanks[1].weapon,g.tanks[1].ammo='laser',1
        g.tick({1:{'s':True}})
        self.assertIsNone(g.carrier)
        wait(g,119)
        self.assertFalse(g.tanks[0].alive)
        g.tick({})
        self.assertTrue(g.tanks[0].alive)
        g.flag=(5.5,1.5)
        wait(g,20*HZ)
        self.assertEqual((g.phase,g.winner,g.scores[1]),('finished',1,20))

    def test_teams(self):
        g=Game(list(range(6)),set(),mode='teams')
        g.phase='live'
        for t in g.tanks:
            t.alive=t.id in (2,4)
        wait(g,61)
        self.assertEqual(g.scores,{0:1,1:0,2:1,3:0,4:1,5:0})

    def test_sniper(self):
        g=field('sniper')
        for _ in range(45):
            g.tick({0:{'s':True}})
        self.assertEqual(g.bullet_id,1)
        self.assertFalse(g.items)

    def test_lab(self):
        g=Game([0,1],set(),mode='lab',seed=0)
        seen=set()
        for _ in range(4):
            seen.add(g.experiment)
            g.phase='live'
            walls=len(g.maze.walls)
            wait(g,120)
            if g.experiment=='collapse':
                self.assertLess(len(g.maze.walls),walls)
            if g.experiment=='mini':
                self.assertEqual(g.radius,.14)
            if g.experiment=='eternal':
                g.tick({0:{'s':True}})
                self.assertEqual(g.bullets[0].life,264)
            if g.experiment=='reverse':
                g.tanks[0].x,g.tanks[0].a=1.5,0
                g.tick({0:{'f':1}})
                self.assertLess(g.tanks[0].x,1.5)
            g._new_round()
        self.assertEqual(seen,set(EXPERIMENTS))
