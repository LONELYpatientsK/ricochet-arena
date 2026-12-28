"""Run from the project directory with python -m unittest discover -s tests."""
import json
from math import pi, sqrt, hypot
from random import Random
import unittest

from game import Game, Tank, Bullet, Item, AMMO, HZ
from maze import Maze, TANK_R


def duel():
    g = Game([0, 1], set(), seed=7)
    g.phase = 'live'
    g.items.clear()
    g.remaining = 0
    g.maze = Maze(6, 4)
    g.tanks = [Tank(0, 1.5, 1.5, 0), Tank(1, 4.5, 1.5, pi)]
    return g


def advance(g, n):
    for _ in range(n):
        g.tick({})


class Mechanics(unittest.TestCase):
    def test_mazes(self):
        for count in range(2, 7):
            for seed in range(20):
                g = Game(list(range(count)), set(), seed=seed)
                cells = {g.maze.cells[0]}
                pending = list(cells)
                while pending:
                    for n in g.maze.neighbors[pending.pop()]:
                        if n not in cells:
                            cells.add(n)
                            pending.append(n)
                self.assertEqual(cells, set(g.maze.cells))
                for t in g.tanks:
                    for other in g.tanks:
                        if t != other:
                            self.assertGreater(hypot(t.x-other.x,t.y-other.y), 1.5)
                json.dumps(g.snapshot(), allow_nan=False)

    def test_countdown_mouse_and_keyboard(self):
        g = duel()
        g.phase, g.remaining = 'countdown', 1
        g.tick({0:{'f':1,'s':True}})
        self.assertFalse(g.bullets)
        self.assertEqual(g.tanks[0].x, 1.5)
        g.tick({0:{'x':1.5,'y':3},1:{'t':1}})
        self.assertAlmostEqual(g.tanks[0].a,g.tanks[1].a-pi)
        for _ in range(120):
            g.tick({0:{'x':1.5,'y':3}})
        self.assertLess(hypot(g.tanks[0].x-1.5,g.tanks[0].y-3),.23)

    def test_tank_collision(self):
        g = duel()
        for _ in range(120):
            g.tick({0:{'f':1},1:{'f':1}})
        self.assertGreaterEqual(g.tanks[1].x-g.tanks[0].x, 2*TANK_R-1e-7)
        for _ in range(200):
            g.tick({0:{'f':-1}})
        self.assertGreaterEqual(g.tanks[0].x,TANK_R)

    def test_corner(self):
        g = duel()
        d,rx,ry=g.maze.sweep(.5,.5,-sqrt(.5),-sqrt(.5),1)
        self.assertTrue(rx and ry)
        self.assertAlmostEqual(d,.425*sqrt(2))

    def test_own_ricochet_and_wall_muzzle(self):
        for x in (.245, 1.5):
            g=duel()
            g.tanks[0].x=x
            g.tanks[0].a=pi
            g.tick({0:{'s':True}})
            # Allow time for the shell to reach the wall and come back.
            from tuning import VELOCITY
            advance(g, int(2*x*HZ/VELOCITY['normal'])+1)
            self.assertFalse(g.tanks[0].alive)
            self.assertTrue(g.tanks[1].alive)

    def test_laser_wall(self):
        g=duel()
        g.maze=Maze(6,4,[(3,0,3,3)])
        t=g.tanks[0]
        t.weapon,t.ammo='laser',2
        g.tick({0:{'s':True}})
        self.assertTrue(g.tanks[1].alive)
        self.assertLess(g.snapshot()['events'][0]['x2'],3)
        g.maze=Maze(6,4)
        advance(g,43)
        g.tick({0:{'s':True}})
        self.assertFalse(g.tanks[1].alive)
        self.assertEqual(t.weapon,'normal')

    def test_weapon_expiry(self):
        for weapon, n in [('spread',5),('rapid',1)]:
            g=duel()
            t=g.tanks[0]
            t.weapon,t.ammo=weapon,1
            g.tick({0:{'s':True}})
            self.assertEqual(len(g.bullets),n)
            self.assertEqual(t.weapon,'normal')

    def test_pickup_race(self):
        g=duel()
        g.items=[Item(3,1.5,'rapid')]
        g.tanks[0].x=2.61
        g.tanks[1].x=3.39
        g.tick({0:{'f':1},1:{'f':1}})
        self.assertFalse(g.items)
        self.assertEqual(sum(t.ammo for t in g.tanks),AMMO['rapid'])
        self.assertEqual(len(g.events),1)

    def test_last_shell_draw(self):
        g=duel()
        g.bullets=[Bullet(1,1,'normal',2.7,1.5,-1,0,60)]
        g.tanks[0].weapon,g.tanks[0].ammo='laser',1
        g.tick({0:{'s':True}})
        self.assertEqual(g.phase,'settle')
        for _ in range(HZ-1):
            g.tick({0:{'s':True}})
        self.assertEqual(g.phase,'settle')
        self.assertFalse(g.bullets)
        g.tick({})
        self.assertEqual(g.phase,'result')
        self.assertIsNone(g.winner)
        self.assertEqual(sum(g.scores.values()),0)

    def test_simultaneous_lasers(self):
        g=duel()
        for t in g.tanks:
            t.weapon,t.ammo='laser',1
        g.tick({0:{'s':True},1:{'s':True}})
        advance(g,HZ)
        self.assertEqual(g.scores,{0:0,1:0})
        self.assertIsNone(g.winner)
        hits=g.snapshot()['replay']
        self.assertEqual({(h['owner'],h['target']) for h in hits},{(0,1),(1,0)})
        self.assertTrue(all(len(h['path'])==2 for h in hits))

    def test_opening_boxes(self):
        for n in range(2,7):
            for seed in range(12):
                g=Game(list(range(n)),set(),seed=seed)
                self.assertEqual(g.remaining,3*HZ)
                self.assertLessEqual(len(g.items),2 if n>=5 else 1)
                self.assertTrue(g.items)
                for item in g.items:
                    cell=int(item.x),int(item.y)
                    dist={cell:0}
                    queue=[cell]
                    for p in queue:
                        for q in g.maze.neighbors[p]:
                            if q not in dist:
                                dist[q]=dist[p]+1
                                queue.append(q)
                    a,b=sorted(dist[int(t.x),int(t.y)] for t in g.tanks)[:2]
                    self.assertGreaterEqual(a,2)
                    self.assertLessEqual(b-a,1)
                    self.assertGreaterEqual(len(g.maze.neighbors[cell]),2)

    def test_replay_and_next_round(self):
        g=duel()
        g.tanks[0].a=pi
        g.tick({0:{'s':1}})
        for _ in range(120):
            if g.phase=='result':break
            self.assertFalse(g.snapshot()['replay'])
            g.tick({})
        h,=g.snapshot()['replay']
        self.assertEqual((h['owner'],h['target']),(0,0))
        self.assertEqual(len(h['path']),3)
        self.assertAlmostEqual(h['path'][1][0],.075)
        self.assertEqual(g.remaining,90)
        advance(g,90)
        self.assertEqual((g.phase,g.remaining),('countdown',90))
        self.assertFalse(g.snapshot()['replay'])
        self.assertFalse(g.deaths)
        advance(g,90)
        self.assertEqual(g.phase,'live')

    def test_scoring_new_map_and_finish(self):
        for score in (0,4):
            g=duel()
            g.scores[0]=score
            g.tick({0:{'s':True}})
            advance(g,110)
            self.assertEqual(g.scores[0],score+1)
            advance(g,120)
            if score:
                self.assertEqual(g.phase,'finished')
                self.assertEqual(g.winner,0)
            else:
                self.assertEqual(g.round,2)
                self.assertEqual(g.phase,'countdown')
                self.assertEqual(g.scores[0],1)

    def test_ai_finds_stationary_player(self):
        for seed in range(20):
            g=Game([0,1],{1},seed=seed)
            for _ in range(2400):
                g.tick({})
                if g.phase=='result':break
            self.assertEqual(g.phase,'result',seed)
