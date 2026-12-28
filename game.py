"""Deterministic, fixed-step simulation for local play and LAN hosts."""

from collections import deque
from dataclasses import dataclass, field
from math import atan2, cos, hypot, isfinite, pi, sin, tau
from random import Random

from maze import EPS, SHELL_R, TANK_R, Maze, circle_entry
from bots import Pilot
from rules import MatchRules, MODES, HZ
from tuning import SPEED, REVERSE, VELOCITY


TURN = 3.65
MUZZLE = 0.28
WIN_SCORE = 5
AMMO = {"laser": 2, "spread": 2, "rapid": 14}
COOLDOWN = {"normal": 19, "laser": 42, "spread": 37, "rapid": 6}
CLASSIC = tuple(AMMO)
AMMO.update(missile=1, gravity=1, shield=1, cloak=1, rail=1)
COOLDOWN.update(missile=30, gravity=20, shield=10, cloak=25, rail=24)
LIFE = {"normal": 264, "spread": 76, "rapid": 119, "missile": 210}


@dataclass(slots=True)
class Tank:
    id: int
    x: float
    y: float
    a: float
    alive: bool = True
    weapon: str = "normal"
    ammo: int = 0
    cooldown: int = 0
    shield: int = 0
    cloak: int = 0
    charge: int = 0


@dataclass(slots=True)
class Bullet:
    id: int
    owner: int
    kind: str
    x: float
    y: float
    ux: float
    uy: float
    life: int
    bounced: bool = False
    path: list = field(default_factory=list)
    banks: list = field(default_factory=list)


@dataclass(slots=True)
class Item:
    x: float
    y: float
    kind: str


def clamp(value, low=-1.0, high=1.0):
    return max(low, min(value, high))


def axis(value):
    if not isinstance(value, (int, float)) or not -1e6 <= value <= 1e6:
        return 0.0
    return clamp(value)


class Game(MatchRules):
    """Advance only through tick(). Rendering never mutates the simulation."""

    def __init__(self, ids: list[int], bots: set[int],
                 scores: dict[int, int] | None = None, seed: int | None = None, mode="classic"):
        if mode not in MODES:
            raise ValueError("Unknown ruleset")
        self.mode = mode
        self.experiments = []
        self.specials = []
        self.pool = CLASSIC if mode=="classic" else tuple(AMMO)
        self.teams = {pid:i%2 if mode=="teams" else pid for i,pid in enumerate(ids)}
        if not 2 <= len(ids) <= 6 or len(set(ids)) != len(ids):
            raise ValueError("对局需要 2 至 6 名独立玩家")
        self.ids = list(ids)
        self.bots = set(bots)
        self.rng = Random(seed)
        self.scores = {i: (scores or {}).get(i, 0) for i in ids}
        self.round = 0
        self.frame = 0
        self.event_id = 0
        self.bullet_id = 0
        self._new_round()

    def _new_round(self):
        self.round += 1
        self.phase = "countdown"
        self.remaining = 3 * HZ if self.round == 1 else 3 * HZ // 2
        self.winner = None
        self.maze = Maze.generate(len(self.ids), self.rng)
        positions = self.maze.spawns(len(self.ids), self.rng)
        self.tanks = []
        self.pilots = {}
        for tid, (x, y) in zip(self.ids, positions):
            # Point down an open passage to avoid spawning aimed into a wall.
            neighbors = self.maze.neighbors[int(x), int(y)]
            i, j = self.rng.choice(neighbors)
            self.tanks.append(Tank(tid, x, y, atan2(j + 0.5 - y, i + 0.5 - x)))
            if tid in self.bots:
                self.pilots[tid] = Pilot(self.rng)
        self.events = []
        self.bullets = []
        self.items = []
        self.item_in = 3 * HZ
        self.item_bag = []
        self.last_hits = []
        self.deaths = {}
        self.prepare_rules()
        self.feature = None
        if self.mode == 'arsenal':
            # Everyone gets the same equipment. Show all five before repeating.
            if not self.specials:
                self.specials = ['missile','rail','gravity','shield','cloak']
                self.rng.shuffle(self.specials)
            self.feature = self.specials.pop()
            for t in self.tanks:
                if self.feature=='shield':
                    t.shield = 150
                elif self.feature=='cloak':
                    t.cloak = 240
                else:
                    t.weapon,t.ammo = self.feature,1
        if self.mode != "sniper":
            self._opening_boxes()

    def _opening_boxes(self):
        # Walking distances account for walls, including winding dead ends.
        routes = []
        for t in self.tanks:
            start = (int(t.x), int(t.y))
            dist = {start: 0}
            queue = deque([start])
            while queue:
                cell = queue.popleft()
                for nxt in self.maze.neighbors[cell]:
                    if nxt not in dist:
                        dist[nxt] = dist[cell] + 1
                        queue.append(nxt)
            routes.append(dist)
        if self.mode=='flag':
            # A reachable central junction, never an instant pickup or a dead end.
            def flag_cost(cell):
                steps=sorted(dist[cell] for dist in routes)
                center=hypot(cell[0]+.5-self.maze.w/2,cell[1]+.5-self.maze.h/2)
                return (steps[0]<2, center+.47*(steps[1]-steps[0])+
                        .17*(steps[-1]-steps[0])-.26*len(self.maze.neighbors[cell]))
            x,y=min((p for p in self.maze.cells if len(self.maze.neighbors[p])>=2),key=flag_cost)
            self.flag=(x+.5,y+.5)
        choices = []
        for cell, exits in self.maze.neighbors.items():
            if self.mode=='flag' and hypot(cell[0]+.5-self.flag[0],cell[1]+.5-self.flag[1])<1.6:
                continue
            if len(exits) < 2:
                continue
            (a, i), (b, j) = sorted((d[cell], k) for k, d in enumerate(routes))[:2]
            if a >= 2 and b-a <= 1:
                choices.append((b+1.5*(b-a)-.2*len(exits), cell, {i,j}))
        self.rng.shuffle(choices)
        used = set()
        bag = list(self.pool)
        self.rng.shuffle(bag)
        for _, (x,y), pair in sorted(choices, key=lambda row: row[0]):
            if used & pair or any(abs(i.x-x-.5)+abs(i.y-y-.5)<4 for i in self.items):
                continue
            self.items.append(Item(x+.5, y+.5, bag.pop()))
            used.update(pair)
            if len(self.items) == (2 if len(self.ids)>=5 else 1):
                break

    def _event(self, kind, x, y, owner, **extra):
        self.event_id += 1
        self.events.append((self.frame, dict(
            id=self.event_id, kind=kind, x=round(x, 4), y=round(y, 4),
            owner=owner, **extra)))

    def _drive(self, tank, command):
        if tank.cooldown:
            tank.cooldown -= 1
        if tank.charge or tank.id in self.guiding:
            return
        f, turn = axis(command.get("f", 0)), axis(command.get("t", 0))
        tx, ty = command.get("x"), command.get("y")
        if (isinstance(tx, (float, int)) and isinstance(ty, (float, int)) and
                -1e6 <= tx <= 1e6 and -1e6 <= ty <= 1e6):
            dx, dy = tx - tank.x, ty - tank.y
            d = hypot(dx, dy)
            if self.experiment == 'reverse':
                dx,dy = -dx,-dy
            delta = (atan2(dy, dx) - tank.a + pi) % tau - pi
            turn = clamp(delta * HZ / TURN) if d > 0.075 else 0
            f = clamp((d - 0.18) * 3, 0) * max(0.0, cos(delta))
        tank.a = (tank.a + turn * TURN / HZ) % tau
        if not f:
            return
        if self.experiment == 'reverse':
            f = -abs(f)
        step = f * (SPEED if f > 0 else REVERSE) / HZ
        x, y = self.maze.slide(tank.x + cos(tank.a) * step, tank.y + sin(tank.a) * step, self.radius)
        # Do not push another player, but let the driver slide past them.
        for other in self.tanks:
            if other is tank or not other.alive:
                continue
            dx, dy = x - other.x, y - other.y
            d = hypot(dx, dy)
            if d < 2 * self.radius:
                f = 2 * self.radius / max(d, EPS) - 1
                x, y = self.maze.slide(x + dx * f, y + dy * f, self.radius)
        # Crowded corners can block the slide entirely.
        if not any(t is not tank and t.alive and hypot(x - t.x, y - t.y) < 2 * self.radius - EPS
                   for t in self.tanks):
            tank.x, tank.y = x, y

    def _spawn_item(self):
        if len(self.items) >= min(5, 1 + len(self.ids)):
            self.item_in = HZ
            return
        occupied = [(i.x, i.y) for i in self.items]
        occupied.extend((t.x, t.y) for t in self.tanks if t.alive)
        if self.mode == "flag":
            occupied.append(self.flag)
        options = [(x + 0.5, y + 0.5) for x, y in self.maze.cells
                   if all(hypot(x + 0.5 - i, y + 0.5 - j) > 1.1 for i, j in occupied)]
        if options:
            if not self.item_bag:
                self.item_bag = list(self.pool)
                self.rng.shuffle(self.item_bag)
            self.items.append(Item(*self.rng.choice(options), self.item_bag.pop()))
        self.item_in = self.rng.randint(190, 290)

    def _collect(self, before):
        for item in self.items[:]:
            touches = []
            for t in self.tanks:
                if not t.alive or t.charge or t.id in self.guiding:
                    continue
                x, y = before[t.id]
                dx, dy = t.x - x, t.y - y
                d = hypot(dx, dy)
                scale = max(d, EPS)
                hit = circle_entry(x, y, dx / scale, dy / scale, d,
                                   item.x, item.y, self.radius + 0.16)
                if hit is not None:
                    touches.append((hit / scale, t))
            if touches:
                first = min(time for time, _ in touches)
                taker = self.rng.choice([t for time, t in touches if time <= first + EPS])
                if item.kind == 'shield':
                    taker.shield = 150
                elif item.kind == 'cloak':
                    taker.cloak = 240
                else:
                    taker.weapon, taker.ammo = item.kind, AMMO[item.kind]
                self.items.remove(item)
                self._event("pickup", item.x, item.y, taker.id, weapon=item.kind)

    def _advance(self, b, distance, victims):
        """Traverse one step continuously, including any post-bounce remainder."""
        if not b.path:
            b.path.append((b.x,b.y))
        for _ in range(4):
            reach, reflect_x, reflect_y = self.maze.sweep(
                b.x, b.y, b.ux, b.uy, distance)
            victim = None
            for t in self.tanks:
                if not t.alive or (t.id == b.owner and not b.bounced):
                    continue
                hit = circle_entry(b.x, b.y, b.ux, b.uy, reach,
                                   t.x, t.y, self.radius + SHELL_R)
                if hit is not None:
                    victim, reach = t, hit
            if victim is not None:
                if victim.shield:
                    b.x += b.ux*reach
                    b.y += b.uy*reach
                    # A reflected missile loses its controls so it cannot immobilize the defender.
                    if b.kind=='missile':
                        b.kind='normal'
                    b.owner,b.bounced = victim.id,False
                    b.ux,b.uy = -b.ux,-b.uy
                    b.path,b.banks = [(b.x,b.y)],[]
                    self._event("bounce",b.x,b.y,victim.id)
                    return True
                victims.add(victim.id)
                self.hits.append(dict(owner=b.owner, target=victim.id, kind=b.kind, banks=b.banks.copy(),
                    path=b.path+[(b.x+b.ux*reach,b.y+b.uy*reach)]))
                return False
            b.x += b.ux * reach
            b.y += b.uy * reach
            if not (reflect_x or reflect_y):
                return True
            if reflect_x:
                b.ux *= -1
            if reflect_y:
                b.uy *= -1
            b.bounced = True
            if len(b.path)>192:
                del b.path[:64]
                b.banks=[i-64 for i in b.banks if i>64]
            b.banks.append(len(b.path))
            b.path.append((b.x,b.y))
            self._event("bounce", b.x, b.y, b.owner)
            b.x += b.ux * EPS
            b.y += b.uy * EPS
            distance -= reach
            if distance <= EPS:
                return True
        return False

    def _fire(self, t, victims):
        kind = t.weapon
        if kind == "normal" and sum(b.owner == t.id and b.kind == "normal"
                                    for b in self.bullets) >= (1 if self.mode=='sniper' else 6):
            return
        t.cloak = 0
        t.cooldown = COOLDOWN[kind]
        if kind != "normal":
            t.ammo -= 1
            if t.ammo == 0:
                t.weapon = "normal"
        ux, uy = cos(t.a), sin(t.a)
        if kind == "rail":
            self._event("charge",t.x,t.y,t.id)
            t.charge = 48
            return
        if kind == "gravity":
            d = self.maze.sweep(t.x,t.y,ux,uy,1.65)[0]
            self.fields.append(dict(x=t.x+d*ux,y=t.y+d*uy,until=self.frame+180))
            self._event("gravity",t.x,t.y,t.id,weapon=kind)
            return
        if kind == "laser":
            d, _, _ = self.maze.sweep(t.x, t.y, ux, uy, self.maze.w + self.maze.h, 0.02)
            for other in self.tanks:
                if other is t or not other.alive or other.shield:
                    continue
                hit = circle_entry(t.x, t.y, ux, uy, d, other.x, other.y, self.radius + 0.02)
                if hit is not None:
                    victims.add(other.id)
                    self.hits.append(dict(owner=t.id, target=other.id, kind=kind,
                        path=[(t.x,t.y),(t.x+ux*hit,t.y+uy*hit)]))
            self._event("laser", t.x, t.y, t.id,
                        x2=round(t.x + ux * d, 4), y2=round(t.y + uy * d, 4))
            return
        self._event("shot", t.x + ux * MUZZLE, t.y + uy * MUZZLE, t.id, weapon=kind)
        angles = (-0.33, -0.16, 0, 0.16, 0.33) if kind == "spread" else (0,)
        for offset in angles:
            a = t.a + offset
            self.bullet_id += 1
            b = Bullet(self.bullet_id, t.id, kind, t.x, t.y,
                       cos(a), sin(a), LIFE[kind])
            # Sweep from the centre, so a barrel touching a wall cannot
            # create a bullet on the opposite side or inside another tank.
            if self._advance(b, MUZZLE, victims):
                self.bullets.append(b)

    def _rail(self,t,victims):
        dx,dy = cos(t.a),sin(t.a)
        length = min((self.maze.w-t.x)/dx if dx>EPS else -t.x/dx if dx<-EPS else 999,
                     (self.maze.h-t.y)/dy if dy>EPS else -t.y/dy if dy<-EPS else 999)
        for other in self.tanks:
            if other is t or not other.alive:
                continue
            d = circle_entry(t.x,t.y,dx,dy,length,other.x,other.y,self.radius+.045)
            if d is not None:
                victims.add(other.id)
                self.hits.append(dict(owner=t.id,target=other.id,kind='rail',
                                      path=[(t.x,t.y),(t.x+d*dx,t.y+d*dy)]))
        self._event('laser',t.x,t.y,t.id,x2=t.x+length*dx,y2=t.y+length*dy,weapon='rail')
        t.cooldown = 24

    def _finish_round(self):
        self.winner = next((t.id for t in self.tanks if t.alive), None)
        self.items.clear()
        self.bullets.clear()
        if self.winner is not None:
            for i in self.ids:
                if self.teams[i]==self.teams[self.winner]:
                    self.scores[i] += 1
            if self.scores[self.winner] >= WIN_SCORE:
                self.phase, self.remaining = "finished", 0
                return
        self.phase, self.remaining = "result", 3 * HZ // 2

    def tick(self, inputs):
        if self.phase == "finished":
            return
        self.frame += 1
        self.events = [(f, e) for f, e in self.events if self.frame - f < 27]
        if self.phase in ("countdown", "result"):
            self.remaining -= 1
            if self.remaining == 0:
                if self.phase == "countdown":
                    self.phase = "live"
                else:
                    self._new_round()
            return

        live = self.phase == "live"
        if live:
            self.rule_step()
        self.guiding = {b.owner for b in self.bullets if b.kind=='missile'}
        active = [t for t in self.tanks if t.alive]
        commands = {t.id: (self.pilots[t.id].act(self, t) if t.id in self.pilots
                           else inputs.get(t.id, {})) for t in active}
        before = {t.id: (t.x, t.y) for t in active}
        for t in active if self.frame % 2 else reversed(active):
            self._drive(t, commands[t.id])
        if live and self.mode!="sniper":
            self.item_in -= 1
            if self.item_in <= 0:
                self._spawn_item()
            self._collect(before)

        # All players alive at the start of this step get to fire. Apply
        # damage together so simultaneous hits do not depend on player IDs.
        victims = set()
        self.hits = []
        if live:
            for t in active:
                if t.charge:
                    t.charge -= 1
                    if t.charge == 0:
                        self._rail(t,victims)
                elif t.id not in self.guiding and not t.cooldown and commands[t.id].get("s"):
                    self._fire(t, victims)
        survivors = []
        for b in self.bullets:
            if self.experiment != 'eternal' or b.kind!='normal':
                b.life -= 1
            if b.kind=='missile' or self.fields:
                self.steer(b,commands)
            if self._advance(b, VELOCITY[b.kind] / HZ, victims) and b.life > 0:
                survivors.append(b)
        self.bullets = survivors
        if self.hits:
            self.last_hits = self.hits
            for hit in self.hits:
                self.deaths[hit["target"]] = dict(owner=hit["owner"], bounces=len(hit.get("banks",[])))
        for t in active:
            if t.id in victims:
                t.alive = False
                t.shield = t.cloak = t.charge = 0
                for b in self.bullets:
                    if b.owner==t.id and b.kind=='missile':
                        b.kind='normal'
                if self.mode=='flag':
                    self.respawns[t.id] = self.frame+2*HZ
                    if self.carrier==t.id:
                        self.flag = (t.x,t.y)
                        self.carrier = None
                self._event("explosion", t.x, t.y, t.id)

        if live:
            if self.mode=='flag':
                self.flag_step()
            elif len({self.teams[t.id] for t in active if t.alive})<=1:
                self.phase, self.remaining = "settle", HZ
                for tank in active:
                    tank.charge = 0
        else:
            self.remaining -= 1
            if not self.remaining:
                self._finish_round()

    def snapshot(self):
        return dict(
            mode=self.mode, feature=self.feature, experiment=self.experiment, fields=self.fields,
            flag=dict(x=self.flag[0],y=self.flag[1],carrier=self.carrier) if self.mode=="flag" else None,
            phase=self.phase, round=self.round, time=round(self.remaining / HZ, 3),
            winner=self.winner, w=self.maze.w, h=self.maze.h, walls=self.maze.walls,
            replay=self.last_hits if self.phase in ("result","finished") else [],
            tanks=[dict(id=t.id, x=round(t.x, 4), y=round(t.y, 4), a=round(t.a, 4),
                        alive=t.alive, weapon=t.weapon, ammo=t.ammo, score=self.scores[t.id],
                        death=self.deaths.get(t.id), team=self.teams[t.id],
                        shield=t.shield, cloak=t.cloak, charge=t.charge,
                        respawn=max(0,self.respawns.get(t.id,0)-self.frame),
                        guiding=any(b.kind=='missile' and b.owner==t.id for b in self.bullets),
                        cooldown=round(t.cooldown / HZ, 3)) for t in self.tanks],
            bullets=[dict(id=b.id, owner=b.owner, kind=b.kind, x=round(b.x, 4),
                          y=round(b.y, 4), a=round(atan2(b.uy, b.ux), 4)) for b in self.bullets],
            items=[dict(x=i.x, y=i.y, kind=i.kind) for i in self.items],
            events=[dict(e, age=round((self.frame - f) / HZ, 3)) for f, e in self.events],
        )
