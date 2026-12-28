"""Grid generation, collision queries and routing in tile units."""

from collections import defaultdict, deque
from math import floor, hypot, sqrt


TANK_R = 0.21
SHELL_R = 0.04
HALF_WALL = 0.035
EPS = 1e-8


def circle_entry(x, y, ux, uy, distance, cx, cy, radius):
    """First contact of a unit ray with a disk, including initial overlap."""
    dx, dy = cx - x, cy - y
    c = dx * dx + dy * dy - radius * radius
    if c <= 0:
        return 0.0
    dot = dx * ux + dy * uy
    if dot <= 0 or dot * dot < c:
        return None
    enter = dot - sqrt(dot * dot - c)
    return enter if enter <= distance else None


def _merge(edges):
    """Coalesce straight sections, avoiding false bounces at tile seams."""
    lines = defaultdict(list)
    for x1, y1, x2, y2 in edges:
        if x1 == x2:
            lines[True, x1].append(y1)
        else:
            lines[False, y1].append(x1)
    walls = []
    for (vertical, fixed), offsets in sorted(lines.items()):
        offsets.sort()
        start = prev = offsets[0]
        for n in offsets[1:] + [offsets[-1] + 2]:
            if n > prev + 1:
                end = prev + 1
                walls.append([fixed, start, fixed, end] if vertical
                             else [start, fixed, end, fixed])
                start = n
            prev = n
    return walls


class Maze:
    def __init__(self, width, height, interior=()):
        self.w, self.h = width, height
        self.walls = [[0, 0, width, 0], [0, 0, 0, height],
                      [width, 0, width, height], [0, height, width, height]]
        self.walls.extend(interior)
        self.cells = [(x, y) for x in range(width) for y in range(height)]
        self.neighbors = {cell: [] for cell in self.cells}
        # A short sweep in the current cell can only touch these walls.
        self.local = defaultdict(list)
        barrier = set()
        for wall in self.walls:
            x, y, x2, y2 = wall
            for i in range(x - 1, x2 + 1):
                for j in range(y - 1, y2 + 1):
                    self.local[i, j].append(wall)
            if x == x2:
                barrier.update((x, j, 1) for j in range(y, y2))
            else:
                barrier.update((i, y, 0) for i in range(x, x2))
        for x, y in self.cells:
            for i, j, d in ((x + 1, y, 1), (x, y + 1, 0)):
                if i < width and j < height and (i, j, d) not in barrier:
                    self.neighbors[x, y].append((i, j))
                    self.neighbors[i, j].append((x, y))

    @classmethod
    def generate(cls, count, rng):
        w, h = (10, 6) if count == 2 else (11, 7) if count <= 4 else (13, 8)
        edges = []
        for y in range(h):
            for x in range(w):
                i = x + y * w
                if x:
                    edges.append((i - 1, i, [x, y, x, y + 1]))
                if y:
                    edges.append((i - w, i, [x, y, x + 1, y]))
        rng.shuffle(edges)
        parent = list(range(w * h))

        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        # A spanning tree guarantees connectivity. Extra openings make loops
        # for flanking instead of forcing everyone down a single corridor.
        closed = []
        for a, b, wall in edges:
            a, b = root(a), root(b)
            if a != b:
                parent[a] = b
            elif rng.random() < 0.68:
                closed.append(wall)
        return cls(w, h, _merge(closed))

    def spawns(self, count, rng):
        candidates = [(x + 0.5, y + 0.5) for x, y in self.cells
                      if len(self.neighbors[x, y]) >= 2]
        rng.shuffle(candidates)
        chosen = [candidates.pop()]

        def separation(pos):
            x, y = pos
            return min(hypot(x - px, y - py) -
                       (2.5 if self.visible(x, y, px, py) else 0.0)
                       for px, py in chosen)

        while len(chosen) < count:
            selected = max(candidates, key=separation)
            chosen.append(selected)
            candidates.remove(selected)
        rng.shuffle(chosen)
        return chosen

    def sweep(self, x, y, ux, uy, length, radius=SHELL_R):
        """Sweep along a unit ray against padded wall boxes.

        Return distance and reflected axes. Corner ties reflect both axes
        exactly once even when they belong to two distinct walls.
        """
        pad = HALF_WALL + radius
        walls = self.local[int(x), int(y)] if length + pad < 1 else self.walls
        nearest = length
        hit_x = hit_y = False
        vx = 1 / ux if abs(ux) > EPS else None
        vy = 1 / uy if abs(uy) > EPS else None
        for x0, y0, x1, y1 in walls:
            x0, x1 = x0 - pad, x1 + pad
            y0, y1 = y0 - pad, y1 + pad
            if vx is None:
                if not x0 < x < x1:
                    continue
                nx, fx = -1e9, 1e9
            else:
                nx, fx = (x0 - x) * vx, (x1 - x) * vx
                if vx < 0:
                    nx, fx = fx, nx
                if nx > nearest + EPS or fx < -EPS:
                    continue
            if vy is None:
                if not y0 < y < y1:
                    continue
                ny, fy = -1e9, 1e9
            else:
                ny, fy = (y0 - y) * vy, (y1 - y) * vy
                if vy < 0:
                    ny, fy = fy, ny
            entry = max(nx, ny)
            if entry < -EPS or entry > nearest + EPS or entry > min(fx, fy) + EPS:
                continue
            if entry < nearest - EPS:
                hit_x = hit_y = False
            nearest = max(0.0, min(nearest, entry))
            hit_x |= nx >= ny - EPS
            hit_y |= ny >= nx - EPS
        return nearest, hit_x, hit_y

    def visible(self, x, y, tx, ty, radius=SHELL_R):
        d = hypot(tx - x, ty - y)
        if d < EPS:
            return True
        _, hx, hy = self.sweep(x, y, (tx - x) / d, (ty - y) / d, d, radius)
        return not (hx or hy)

    def slide(self, x, y, radius=TANK_R):
        """Depenetrate a tank disk; rounded tips allow smooth cornering."""
        clearance = radius + HALF_WALL
        for x0, y0, x1, y1 in self.local[floor(x), floor(y)]:
            dx = x - max(x0, min(x, x1))
            dy = y - max(y0, min(y, y1))
            d2 = dx * dx + dy * dy
            if 0 < d2 < clearance * clearance:
                f = clearance / sqrt(d2) - 1
                x += dx * f
                y += dy * f
        return x, y

    def waypoint(self, x, y, tx, ty):
        """Breadth-first route, then aim at the furthest clear waypoint."""
        start, end = (int(x), int(y)), (int(tx), int(ty))
        if start == end or self.visible(x, y, tx, ty, TANK_R):
            return tx, ty
        q = deque([start])
        via = {start: None}
        while q and end not in via:
            cell = q.popleft()
            for adj in self.neighbors[cell]:
                if adj not in via:
                    via[adj] = cell
                    q.append(adj)
        cell = end
        while cell != start:
            px, py = cell[0] + 0.5, cell[1] + 0.5
            if self.visible(x, y, px, py, TANK_R + 0.025):
                return px, py
            cell = via[cell]
        return start[0] + 0.5, start[1] + 0.5
