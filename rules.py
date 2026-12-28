"""Shared match rules. The host is the only clock for timed effects."""
from math import hypot, atan2, cos, sin, pi, tau
from maze import Maze, TANK_R

MODES = ('classic', 'arsenal', 'flag', 'teams', 'sniper', 'lab')
EXPERIMENTS = ('collapse', 'mini', 'reverse', 'eternal')
HZ = 60
FLAG_GOAL = 20 * HZ


class MatchRules:
    def prepare_rules(self):
        self.elapsed = 0
        self.experiment = None
        if self.mode == 'lab':
            if not self.experiments:
                self.experiments = list(EXPERIMENTS)
                self.rng.shuffle(self.experiments)
            self.experiment = self.experiments.pop()
        self.radius = .14 if self.experiment == 'mini' else TANK_R
        self.fields = []
        self.carrier = None
        self.flag = (self.maze.w//2+.5, self.maze.h//2+.5)
        self.held = {i:self.scores[i]*HZ for i in self.ids}
        self.respawns = {}

    def rule_step(self):
        self.elapsed += 1
        if self.experiment == 'collapse' and self.elapsed % (2*HZ) == 0:
            walls = self.maze.walls[4:]
            if walls:
                self.rng.shuffle(walls)
                self.maze = Maze(self.maze.w, self.maze.h, walls[max(1,len(walls)//4):])
        self.fields = [f for f in self.fields if f['until'] > self.frame]
        for t in self.tanks:
            t.shield = max(0,t.shield-1)
            t.cloak = max(0,t.cloak-1)
            if t.id in self.respawns and self.frame >= self.respawns[t.id]:
                del self.respawns[t.id]
                self.deaths.pop(t.id,None)
                # Prefer open junctions away from opponents and the objective.
                avoid = [(p.x,p.y) for p in self.tanks if p.alive] + [self.flag]
                def safety(cell):
                    x,y = cell
                    return min(hypot(x+.5-u,y+.5-v) for u,v in avoid)
                x,y = max(self.maze.cells,key=safety)
                t.x,t.y = x+.5,y+.5
                t.a = atan2(self.flag[1]-t.y,self.flag[0]-t.x)
                t.weapon,t.ammo,t.cooldown = 'normal',0,12
                t.alive,t.shield = True,HZ
                self._event('pickup',t.x,t.y,t.id,weapon='shield')

    def flag_step(self):
        alive = [t for t in self.tanks if t.alive]
        if self.carrier is None:
            near = [(hypot(t.x-self.flag[0],t.y-self.flag[1]),self.rng.random(),t)
                    for t in alive if hypot(t.x-self.flag[0],t.y-self.flag[1]) < .39]
            if near:
                t = min(near,key=lambda a:a[:2])[2]
                self.carrier = t.id
                self._event('pickup',t.x,t.y,t.id,weapon='flag')
        if self.carrier is None:
            return
        t = next(t for t in alive if t.id==self.carrier)
        t.cloak = 0
        self.flag = (t.x,t.y)
        self.held[t.id] += 1
        self.scores[t.id] = self.held[t.id]//HZ
        if self.held[t.id] >= FLAG_GOAL:
            self.winner,self.phase,self.remaining = t.id,'finished',0
            self.bullets.clear()
            self.last_hits.clear()

    def steer(self,b,commands):
        # Guided shots follow steering buttons or the absolute pointer target.
        turn = 0
        if b.kind == 'missile':
            cmd = commands.get(b.owner,{})
            if 'x' in cmd and 'y' in cmd:
                angle = atan2(cmd['y']-b.y,cmd['x']-b.x)
                turn = max(-.065,min(.065,(angle-atan2(b.uy,b.ux)+pi)%tau-pi))
            else:
                turn = .065*cmd.get('t',0)
        for well in self.fields:
            x,y = well['x']-b.x, well['y']-b.y
            distance = hypot(x,y)
            if .001 < distance < 2.6:
                turn += .15*(1-distance/2.6)*(b.ux*y-b.uy*x)/distance
        if abs(turn) > .00001:
            if len(b.path)<2 or hypot(b.x-b.path[-1][0],b.y-b.path[-1][1])>.13:
                b.path.append((b.x,b.y))
            c,s = cos(turn),sin(turn)
            b.ux,b.uy = c*b.ux-s*b.uy,s*b.ux+c*b.uy
