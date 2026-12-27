"""The castle as the sorter sees it: which tiles he can stand on, how to get from one to another in short straight
legs, and where to stand to reach a chest. Pure: nothing here talks to the game (DESIGN.md, "Walking").

Positions are nodes (x, y, f): f is 'g' for the ground floor (z 6), 'u' for the upper floor (z 26), and 's' for a
tile partway up a staircase. The map is castle_map.json (mapgen.py: the castle multi from the game's data, the
furniture), with the tiles the user and Clem really walked laid over it as known-good.
"""
import heapq
import json
import os

HERE = os.path.dirname(os.path.realpath(__file__))
MAP_FILE = os.path.join(HERE, 'castle_map.json')

REACH = 2        # the bridge's reach (AgentBridge.cs REACH): open, lift and drop within 2 tiles
MAX_LEG = 8      # the longest straight leg handed to the client in one ride
TURN = 0.4       # what a change of direction costs when choosing a route: few turns, few legs
UNWALKED = 0.25  # what a tile nobody has walked costs on top: the routes keep to the tiles walked before
UPPER_Z = 24     # furniture at this z and up stands on the upper floor

# the stairs, end to end, as the user walked them (castle_site.STAIRS, 2026-11-19 rec2/walk.jsonl): taken tile by
# tile, to the end on his floor first, then along them (the user, 2026-11-21)
STAIRS = [{'name': 'the great hall stairs', 'tiles': [(933, 2333), (932, 2332), (931, 2332), (930, 2332), (929, 2332),
                                                       (928, 2332)]},
          {'name': 'the west stairs', 'tiles': [(921, 2327), (921, 2326), (921, 2325), (921, 2324), (921, 2323),
                                                 (921, 2322)]}]  # bottom (ground) first, top (upper) last
# the stairs' ends: a ride starting or ending there may take him onto the stairs (2026-12-07 12:26: from the top of
# the west stairs a ride east ended beside the top step, at z 23), so legs there are stepped a tile at a time
STAIR_ENDS = {t for s in STAIRS for t in (s['tiles'][0], s['tiles'][-1])}
# the user's routes from the great hall to the south-east (castle_site.ROUTE, recorded 2026-11-19): every tile on them
# is walkable on its floor, whatever the map says about the stairs' landings
ROUTE = [(934, 2338, 6), (933, 2338, 6), (933, 2333, 6), (928, 2332, 26), (928, 2336, 26), (923, 2336, 26),
         (923, 2327, 26), (925, 2327, 26), (925, 2322, 26), (921, 2322, 26), (921, 2327, 6), (925, 2327, 6),
         (926, 2326, 6), (926, 2323, 6), (947, 2323, 6), (947, 2326, 6), (948, 2326, 6), (948, 2350, 6),
         (939, 2350, 6)]

# places (ground floor)
# no table gate since 2026-12-26 (castle.TABLE_GATE): the user's tables stand in one row along the north corridor's
# north wall (929-942,2322) and the way to the forge is open; nothing below is moved or locked while this is False
TABLE_GATE = False
TABLE = '0x405E7C85'            # the user's table Clem moves (castle.TABLE)
TABLE_OTHER = '0x408793A4'      # the one beside it, never moved
TABLE_HOME, TABLE_ASIDE = (943, 2323), (942, 2324)
TABLE_FRONT, TABLE_BEHIND = (941, 2323), (944, 2323)  # where he works it from (castle.TABLE_STAND, _BEHIND)
PARK = (933, 2336)              # the middle of the great hall (the user, 2026-11-20)
DEPOT = (939, 2349)             # at the dump chests: reaches them, the 938-941 columns (gold, gems, spare backpacks)
# the gap past the tables: the client's path-finder won't ride through it (2026-12-06: a /travel from 941,2323 to
# 944,2323 with the table aside went to 941,2324 and stopped, "no progress", 60 times over); a step at a time works
TABLE_GAP = {(942, 2323), (943, 2323)}
BARREL = '0x409003B4'           # the trash barrel by Icepick's forge square (the user, 2026-12-05: "yes, use that barrel
#                                  for trash"; the one at 949,2322 is gone)
BARREL_AT = (948, 2324)
# Clem's own things in his pack: never sorted, never moved out of it (the user, 2026-12-07: "You should remember the
# IDs for his items like his spellbook, hatchet, scisors, dagger, instrument, boots.. so you know that they are his")
CLEM_OWN = {
    '0x407F88AF': 'his spellbook',
    '0x40942F08': 'his runebook',
    '0x4084BB01': 'his hatchet',
    '0x4084BAFA': 'his scissors',
    '0x4093E519': 'his dagger',
    '0x4093E542': 'his tambourine',
    '0x409680F6': 'his boots of invisibility',
    '0x407660FB': 'his reagents bag (Razor HotBag)',
    '0x408558A0': "the user's trapped pouch", '0x4085588D': "the user's trapped pouch",
    '0x4085589F': "the user's trapped pouch",
}


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def floor_of(z):
    return 'u' if z >= UPPER_Z else 'g'


def line(a, b):
    """The tiles of a straight (row, column or diagonal) stretch from a to b, both included."""
    n = cheb(a, b)
    if n == 0:
        return [tuple(a[:2])]
    dx, dy = b[0] - a[0], b[1] - a[1]
    if dx and dy and abs(dx) != abs(dy):
        raise ValueError(f'{a} to {b} is not straight')
    sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
    return [(a[0] + sx * k, a[1] + sy * k) for k in range(n + 1)]


class Leg:
    """One straight stretch on one floor ('ride': one /travel), or one step on the stairs ('stairs': one /walk)."""

    def __init__(self, kind, tiles, floor):
        self.kind, self.tiles, self.floor = kind, [tuple(t) for t in tiles], floor

    @property
    def start(self):
        return self.tiles[0]

    @property
    def end(self):
        return self.tiles[-1]

    def waypoints(self, every=2):
        """The points handed to /travel: every 2 tiles along the leg, its end always last."""
        pts = self.tiles[every::every]
        if not pts or pts[-1] != self.end:
            pts.append(self.end)
        return pts

    def __repr__(self):
        return f'Leg({self.kind} {self.start}->{self.end} {self.floor})'


class Site:
    def __init__(self, data=None):
        self.data = data or json.load(open(MAP_FILE, encoding='utf-8'))
        self.x0, self.y0 = self.data['origin']
        self.w, self.h = self.data['size']
        self.grid = {'g': self.data['grid']['ground'], 'u': self.data['grid']['upper']}
        self.furniture = {f['serial']: dict(f) for f in self.data['furniture']}
        self.walked = {(x, y, floor_of(z)) for x, y, z in self.data['walked'] if z in (6, 26)}
        for a, b in zip(ROUTE, ROUTE[1:]):
            if a[2] == b[2] and (a[0] == b[0] or a[1] == b[1] or abs(a[0] - b[0]) == abs(a[1] - b[1])):
                self.walked |= {(x, y, floor_of(a[2])) for x, y in line(a, b)}
        self.stairs = {}
        for s in STAIRS:
            t = s['tiles']
            for k, tile in enumerate(t):
                node = (tile[0], tile[1], 'g' if k == 0 else 'u' if k == len(t) - 1 else 's')
                self.stairs[node] = s
        self.stair_nodes = {n for n in self.stairs if n[2] == 's'}
        self.blocking = {}  # (x, y, f) -> serial
        for f in self.furniture.values():
            if f['blocks']:
                self.blocking.setdefault((f['x'], f['y'], floor_of(f['z'])), f['serial'])

    # ---- tiles ----
    def char(self, x, y, f):
        if not (self.x0 <= x < self.x0 + self.w and self.y0 <= y < self.y0 + self.h) or f == 's':
            return ' '
        return self.grid[f][y - self.y0][x - self.x0]

    def floor_tile(self, x, y, f):
        """A floor on that level, from the map or a walk, before any furniture."""
        if f == 's':
            return (x, y, f) in self.stair_nodes
        return self.char(x, y, f) == '.' or (x, y, f) in self.walked or (x, y, f) in self.stairs

    def free(self, node, blocked=None):
        """Free to stand on: a floor, nothing blocking on it. `blocked`: {(x, y, f): why} to use instead of the
        furniture as recorded (the test castle's own, with the table where it is now)."""
        x, y, f = node
        if not self.floor_tile(x, y, f):
            return False
        b = self.blocking if blocked is None else blocked
        return (x, y, f) not in b

    def neighbours(self, node, blocked=None):
        x, y, f = node
        out = []
        if node in self.stairs:  # along the stairs, one tile at a time
            t = self.stairs[node]['tiles']
            k = t.index((x, y))
            for j in (k - 1, k + 1):
                if 0 <= j < len(t):
                    out.append((t[j][0], t[j][1], 'g' if j == 0 else 'u' if j == len(t) - 1 else 's'))
            if f == 's':
                return [n for n in out if self.free(n, blocked)]
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if not dx and not dy:
                    continue
                n = (x + dx, y + dy, f)
                if n in self.stair_nodes or not self.free(n, blocked):
                    continue
                # no cutting corners: a diagonal step needs both tiles beside it free
                if dx and dy and not (self.free((x + dx, y, f), blocked) and self.free((x, y + dy, f), blocked)):
                    continue
                out.append(n)
        return [n for n in out if self.free(n, blocked)]

    # ---- routes ----
    def route(self, a, b, blocked=None):
        """The tiles from a to b (nodes), the fewest steps with few turns (A*); None when there's no way."""
        a, b = tuple(a), tuple(b)
        if a == b:
            return [a]

        def h(n):
            return cheb(n, b) + (0 if n[2] == b[2] else 4)

        start = (a, None)
        best = {start: 0}
        came = {}
        heap = [(h(a), 0, 0, start)]
        count = 0
        while heap:
            _, cost, _, state = heapq.heappop(heap)
            node, d = state
            if node == b:
                path = [node]
                while state in came:
                    state = came[state]
                    path.append(state[0])
                return path[::-1]
            if cost > best.get(state, 1e9):
                continue
            for n in self.neighbours(node, blocked):
                nd = (n[0] - node[0], n[1] - node[1], n[2] != node[2])
                c = cost + 1 + (TURN if d is not None and nd != d else 0) + (0 if n in self.walked else UNWALKED)
                s = (n, nd)
                if c < best.get(s, 1e9):
                    best[s] = c
                    came[s] = state
                    count += 1
                    heapq.heappush(heap, (c + h(n), c, count, s))
        return None

    def legs(self, path):
        """A route cut into legs: straight runs on one floor, at most MAX_LEG tiles, and the stairs tile by tile."""
        out = []
        cur = [path[0]]
        d = None
        for p, n in zip(path, path[1:]):
            on_stairs = p in self.stair_nodes or n in self.stair_nodes or p[2] != n[2]
            if on_stairs:
                if len(cur) > 1:
                    out.append(Leg('ride', [c[:2] for c in cur], cur[0][2]))
                out.append(Leg('stairs', [p[:2], n[:2]], n[2]))
                cur, d = [n], None
                continue
            nd = (n[0] - p[0], n[1] - p[1])
            if d is not None and (nd != d or len(cur) > MAX_LEG):
                out.append(Leg('ride', [c[:2] for c in cur], cur[0][2]))
                cur = [p]
            d = nd
            cur.append(n)
        if len(cur) > 1:
            out.append(Leg('ride', [c[:2] for c in cur], cur[0][2]))
        return out

    def way(self, a, b, blocked=None):
        """The legs from a to b, or None."""
        path = self.route(a, b, blocked)
        return None if path is None else self.legs(path)

    def distance(self, a, b, blocked=None):
        path = self.route(a, b, blocked)
        return None if path is None else len(path) - 1

    # ---- reach ----
    def reaches(self, stand, spot):
        """Whether standing on `stand` (a ground node) reaches a container on the ground at `spot` (x, y[, z])."""
        z = spot[2] if len(spot) > 2 else 6
        return stand[2] == floor_of(z) and cheb(stand, spot) <= REACH

    def stands_for(self, spot, blocked=None):
        """Every free tile on the item's floor that reaches it."""
        z = spot[2] if len(spot) > 2 else 6
        f = floor_of(z)
        out = []
        for dx in range(-REACH, REACH + 1):
            for dy in range(-REACH, REACH + 1):
                n = (spot[0] + dx, spot[1] + dy, f)
                if self.free(n, blocked) and n not in self.stair_nodes:
                    out.append(n)
        return out

    def cover(self, spots, prefer, blocked=None):
        """As few standing spots as reach every one of `spots` (greedy set cover). `prefer`: a list of nodes (the
        walkway); among spots covering as many, the one on it, then the nearest to it. Returns [(stand, [spots])]."""
        left = [tuple(s) for s in spots]
        order = {tuple(p): k for k, p in enumerate(prefer)}
        chosen = []
        while left:
            cands = {}
            for s in left:
                for st in self.stands_for(s, blocked):
                    cands.setdefault(st, []).append(s)

            def rank(item):
                st, got = item
                off = 0 if st in order else min((cheb(st, p) for p in prefer), default=99)
                return (-len(got), off, order.get(st, 0))
            if not cands:
                raise ValueError(f'nowhere to stand to reach {left}')
            st, got = min(cands.items(), key=rank)
            chosen.append((st, got))
            left = [s for s in left if s not in got]
        return chosen
