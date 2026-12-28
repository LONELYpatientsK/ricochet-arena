"""Computer driver. Uses the same steering, shot and speed limits as a player."""

from tuning import SPEED, REVERSE, VELOCITY
from math import atan2, cos, sin, pi, tau, hypot
from maze import TANK_R


def angle_delta(angle):
    return (angle + pi) % tau - pi


class Pilot:
    def __init__(self, rng):
        self.rng = rng
        self.next_plan = self.next_shot = self.last_change = 0
        self.previous = None
        self.error = 0
        self.command = {}
        self.escape = 0

    def act(self, game, tank):
        if game.frame < self.next_plan:
            return self.command
        self.next_plan = game.frame + 7
        maze, x, y, a = game.maze, tank.x, tank.y, tank.a
        targets = [t for t in game.tanks if t.alive and game.teams[t.id]!=game.teams[tank.id]
                   and (not t.cloak or hypot(t.x-x,t.y-y)<1.25)]
        if game.mode=='flag' and game.carrier is None:
            tx,ty=maze.waypoint(x,y,*game.flag)
            delta=angle_delta(atan2(ty-y,tx-x)-a)
            self.command={'f':int(abs(delta)<.75),'t':max(-1,min(1,delta*2.3)),
                          's':any(abs(angle_delta(atan2(t.y-y,t.x-x)-a))<.1
                                  and maze.visible(x,y,t.x,t.y) for t in targets)}
            return self.command
        if not targets:
            return {}
        dist = lambda t: hypot(t.x - x, t.y - y)
        enemy = min(targets, key=lambda t:(t.id!=game.carrier,dist(t)))
        missile = next((b for b in game.bullets if b.kind=='missile' and b.owner==tank.id),None)
        if missile:
            tx,ty=maze.waypoint(missile.x,missile.y,enemy.x,enemy.y)
            delta=angle_delta(atan2(ty-missile.y,tx-missile.x)-atan2(missile.uy,missile.ux))
            self.command={'t':max(-1,min(1,delta*2))}
            return self.command
        if self.previous is None or game.frame - self.last_change >= 55:
            if self.previous and hypot(x-self.previous[0], y-self.previous[1]) < .13:
                self.escape = game.frame + 17
            self.previous = x, y
            self.last_change = game.frame
            self.error = self.rng.uniform(-.13, .13)
        visible = maze.visible(x, y, enemy.x, enemy.y)
        if visible:
            tx, ty = enemy.x, enemy.y
        else:
            item = min(game.items, key=dist, default=None)
            goal = item if item and dist(item) < 2.3 and tank.ammo == 0 else enemy
            tx, ty = maze.waypoint(x, y, goal.x, goal.y)
        aim = atan2(ty-y, tx-x) + (self.error if visible else 0)
        if game.experiment=='reverse' and not visible:
            aim+=pi
        turn = max(-1, min(1, angle_delta(aim-a) * 60 / (7*3.65)))
        forward = int(abs(angle_delta(aim-a)) < .79)
        if visible and dist(enemy) < 1.65:
            forward = -1 if dist(enemy) < .94 else 0
        if game.frame < self.escape:
            forward = -1
        # Project nearby rounds through wall bounces. Compare short escape paths.
        danger = []
        for b in game.bullets:
            if dist(b) > 2.55:
                continue
            bx, by, ux, uy = b.x, b.y, b.ux, b.uy
            bounced = b.bounced
            for k in range(1, min(8, b.life//3 + 1)):
                step = VELOCITY[b.kind] * .05
                d, hx, hy = maze.sweep(bx, by, ux, uy, step)
                bx += ux*d
                by += uy*d
                if hx or hy:
                    bounced = True
                    if hx: ux = -ux
                    if hy: uy = -uy
                    bx += ux*(step-d)
                    by += uy*(step-d)
                if bounced or b.owner != tank.id:
                    danger.append((bx, by, k*.05))
        if danger:
            def risk(direction):
                speed = SPEED if direction == 1 else -REVERSE if direction == -1 else 0
                dx, dy = speed*cos(a), speed*sin(a)
                return sum(max(0, .38-hypot(x+dx*s-bx, y+dy*s-by)) / (.25+s)
                           for bx, by, s in danger)
            if risk(forward) > .18:
                forward = min((forward, 1, -1, 0), key=risk)
        fire = (visible and game.frame >= self.next_shot and
                abs(angle_delta(aim-a)) < min(.29, .09+.13/dist(enemy)))
        if game.mode=='teams' and fire:
            fire=not any(t is not tank and t.alive and game.teams[t.id]==game.teams[tank.id]
                         and dist(t)<dist(enemy) and abs(angle_delta(atan2(t.y-y,t.x-x)-a))<.24
                         for t in game.tanks)
        if fire:
            self.next_shot = game.frame + (7 if tank.weapon == 'rapid' else self.rng.randint(26, 47))
        self.command = {'f':forward, 't':turn, 's':fire}
        return self.command
