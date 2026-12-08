"""The test castle: answers the agent bridge's requests the way the bridge (AgentBridge.cs) and the UOSA server do, over
a model of the castle, so the sorter runs offline exactly as it runs on Clem (DESIGN.md, "The test castle").

    castle = FakeCastle.from_fixtures()
    castle.call('GET', '/status')   # the same shapes the bridge answers with; errors as uo.BridgeError

What it keeps to, because each one went wrong in the game:
- reach: open, lift, drop and use within 2 tiles of the outermost container on the ground, on his floor;
- what his client knows: a container's contents only once opened, and only while it's within 18 tiles (the view
  range); further off, everything in it is forgotten and a request about it is a 404, as the barrel was from the
  dump chests (2026-11-27);
- weight: a pick-up may take him over his maximum (2026-11-26: 415/390), and then he can't walk;
- 125 items in a container, counting everything inside; 395 stones in a secure;
- the trash barrel: the 50th item empties it, and the bridge stops (no answer to the drop);
- the client's own path-finder is used only when a hop isn't a straight line through free tiles, and every such
  use is logged, so a test can insist there are none.

Nothing here touches the game or the files the live tools write.
"""
import copy
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
import uo  # noqa: E402  (only for its error classes)
from sorter import site as S  # noqa: E402

VIEW = 18          # the client keeps what's within this many tiles
TARGET_REACH = 12  # a wand's target
LIMIT = 125
SECURE_STONES = 395
STEP = 0.2         # seconds a step takes, mounted
ACTION = 1.1       # the bridge's floor between paced actions (full speed)
TRAVEL_STUCK = 6.0
BARREL_FULL = 50
CONTAINERS = {'0x0E75', '0x0E76', '0x0E79', '0x0E43', '0x0E42', '0x0E77', '0x0E7C', '0x0E3D', '0x09B0', '0x0E7D',
              '0x0E80'}


def jsonc(text):
    """JSON with // comments (the rules files)."""
    out, i, n, quoted = [], 0, len(text), False
    while i < n:
        c = text[i]
        if quoted:
            out.append(c)
            if c == '\\':
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                quoted = False
        elif c == '"':
            quoted = True
            out.append(c)
        elif text.startswith('//', i):
            while i < n and text[i] != '\n':
                i += 1
            continue
        else:
            out.append(c)
        i += 1
    return json.loads(''.join(out))


def err(code, message):
    if code == 423 and 'the user took over' in message:
        return uo.TakenOver(code, message)
    return uo.BridgeError(code, message)


class FakeCastle:
    def __init__(self, site=None, rules=None):
        self.site = site or S.Site()
        self.rules = rules or {'offLimits': [], 'useFromBackpack': ['0x0F9E', '0x0F9F'], 'dropOnGround': [],
                               'neverTouch': [], 'pauseForPeople': False}
        self.off_limits = set(self.rules.get('offLimits', []))
        self.items = {}
        self.known = set()       # containers whose contents the client knows (opened, still in view)
        self.time = 0.0
        self.actions = 0
        self.log = []            # (time, what, details)
        self.messages = []
        self.halted = None
        self.taken_over = None
        self.faults = []         # (at action count, kind, arg)
        self.people = set()      # tiles someone else stands on
        self.trapped = set()     # pouches with a trap: opening one sets it off (logged)
        self.barrel_count = 0
        self.razor_autosearch = False  # Razor opening every bag that lands in his pack, mid-move
        self.next_serial = 0x50000000
        self.targeting = None
        self.overloaded_walks = 0
        self.version = 18        # the bridge's version: /steps from 18
        self.slow_open = set()   # containers whose first open answers before their items have come
        self.moves = 0            # bumped whenever anything changes container (the children cache)
        self.me = {'serial': '0x0004344A', 'character': 'Clem', 'x': S.PARK[0], 'y': S.PARK[1], 'z': 6, 'f': 'g',
                   'weightMax': 390, 'gear': 85, 'mana': 100, 'hands': None, 'pack': None}
        pack = self.add({'graphic': '0x0E75', 'type': 'backpack', 'parent': self.me['serial']}, serial='0x4093E516')
        self.me['pack'] = pack
        self.known.add(pack)

    # ---------------------------------------------------------------------------------------------------------
    # building it
    def add(self, item, parent=None, serial=None):
        """Put an item into the world: parent (a serial) or on the ground (x, y, z in item)."""
        s = serial or item.get('serial') or self.new_serial()
        it = {'serial': s, 'graphic': item['graphic'].upper().replace('0X', '0x'), 'hue': item.get('hue', 0),
              'type': item.get('type', ''), 'amount': item.get('amount', 1), 'x': item.get('x', 0),
              'y': item.get('y', 0), 'z': item.get('z', 0), 'parent': parent or item.get('parent'),
              'weight': item.get('weight', 1.0), 'name': item.get('name'), 'true_name': item.get('true_name'),
              'charges': item.get('charges'), 'art': item.get('art') or {'w': 30, 'h': 30, 'visible': [0, 0, 30, 30]},
              'container': item.get('container', item['graphic'].upper().replace('0X', '0x') in CONTAINERS),
              'secure': item.get('secure', False), 'locked': item.get('locked', False),
              'stackable': item.get('stackable', item.get('amount', 1) > 1), 'kind': item.get('kind'),
              'blocks': item.get('blocks', False), 'cuts_into': item.get('cuts_into')}
        self.items[s] = it
        self._kids_key = None
        return s

    def new_serial(self):
        self.next_serial += 1
        return f'0x{self.next_serial:08X}'

    def children(self, serial):
        key = (len(self.items), self.moves)
        if getattr(self, '_kids_key', None) != key:
            kids = {}
            for i in self.items.values():
                kids.setdefault(i['parent'], []).append(i)
            self._kids, self._kids_key = kids, key
        return list(self._kids.get(serial, []))

    def count_in(self, serial):
        """Items in a container, counting everything inside the bags in it."""
        return sum(1 + (self.count_in(c['serial']) if c['container'] else 0) for c in self.children(serial))

    def weight_of(self, serial):
        it = self.items[serial]
        w = it['weight'] * it['amount']
        if it['container']:
            w += sum(self.weight_of(c['serial']) for c in self.children(serial))
        return w

    def stones(self, serial):
        return int(self.weight_of(serial))

    # ---------------------------------------------------------------------------------------------------------
    # where things are
    def root(self, serial):
        """The outermost container on the ground (or the item itself), or None when he carries it."""
        cur = self.items[serial]
        while cur['parent'] is not None:
            if cur['parent'] == self.me['serial']:
                return None
            cur = self.items[cur['parent']]
        return cur

    def carried(self, serial):
        return self.root(serial) is None

    def chain(self, serial):
        """The containers holding serial, innermost first."""
        out = []
        cur = self.items[serial]
        while cur['parent'] is not None and cur['parent'] != self.me['serial']:
            cur = self.items[cur['parent']]
            out.append(cur)
        return out

    def here(self):
        return (self.me['x'], self.me['y'])

    def dist(self, item):
        return S.cheb(self.here(), (item['x'], item['y']))

    def visible(self, serial):
        """Whether his client knows the item now."""
        if serial not in self.items:
            return False
        if serial == self.me['pack']:
            return True
        r = self.root(serial)
        if r is not None and self.dist(r) > VIEW:
            return False
        return all(c['serial'] in self.known for c in self.chain(serial))

    def require(self, serial):
        if not self.visible(serial):
            raise err(404, 'no such item nearby')
        return self.items[serial]

    def in_reach(self, serial, reach=S.REACH):
        r = self.root(serial)
        if r is None:
            return
        if self.me['f'] != S.floor_of(r['z']):  # on the stairs, or the other floor
            raise err(409, 'too far away (another floor); walk closer first')
        d = self.dist(r)
        if d > reach:
            raise err(409, f'too far away ({d} tiles, reach is {reach}); walk closer first')

    def forget_far(self):
        for c in list(self.known):
            if c in self.items and not self.carried(c):
                r = self.root(c)
                if r is not None and self.dist(r) > VIEW:
                    self.known.discard(c)
                    self.note('forgot', c)

    def blocked(self):
        b = {}
        for it in self.items.values():
            if it['parent'] is None and it.get('blocks'):
                b[(it['x'], it['y'], S.floor_of(it['z']))] = it['serial']
        for p in self.people:
            b[(p[0], p[1], 'g')] = 'someone'
        return b

    def weight(self):
        return int(self.me['gear'] + self.weight_of(self.me['pack']) +
                   (self.weight_of(self.me['hands']) if self.me['hands'] else 0))

    def note(self, what, *details):
        self.log.append((round(self.time, 1), what) + details)

    # ---------------------------------------------------------------------------------------------------------
    # the bridge's endpoints
    def call(self, method, endpoint, **params):
        params = {k: v for k, v in params.items() if v is not None}
        if method == 'POST' and endpoint not in ('/resume', '/close', '/cancel'):
            self.actions += 1
            self.time += ACTION
            for f in list(self.faults):
                if self.actions >= f[0]:
                    self.faults.remove(f)
                    self.fault(f[1], f[2])
            if self.taken_over:
                raise err(423, f'the user took over ({self.taken_over}); resume when they hand the character back')
            if self.halted:
                raise err(423, f'stopped: {self.halted}')
        self.note('request', method, endpoint, dict(params))
        if method == 'POST':
            self.moves += 1
        handler = getattr(self, ('get' if method == 'GET' else 'post') + endpoint.replace('/', '_'), None)
        if handler is None:
            raise err(404, f'no endpoint {method} {endpoint}')
        return handler(**params)

    def fault(self, kind, arg):
        if kind == 'takeover':
            self.taken_over = arg or 'a step at 12:00:00'
        elif kind == 'quiet':
            self.halted = arg or 'no answer when picking up'
        elif kind == 'forget':  # his client forgets what a bag holds (2026-11-27 01:08)
            self.known.discard(arg)
            self.note('forgot', arg)
        elif kind == 'person':
            self.people.add(tuple(arg))
        elif kind == 'save':
            self.say('The world will save in 10 seconds.')
            self.halted = 'world save'
            self.save_left = 2

    def say(self, text, serial=None):
        self.messages.append({'id': len(self.messages) + 1, 'time': f'{self.time:.1f}', 'type': 'System',
                              'text': text, **({'serial': serial} if serial else {})})

    def item_json(self, it):
        out = {'serial': it['serial'], 'graphic': it['graphic'], 'hue': it['hue'], 'type': it['type']}
        if it['amount'] > 1:
            out['amount'] = it['amount']
        if it.get('named'):
            out['name'] = it['named']
        if it['parent'] is None:
            out.update(x=it['x'], y=it['y'], z=it['z'], dx=it['x'] - self.me['x'], dy=it['y'] - self.me['y'],
                       distance=self.dist(it))
        else:
            out.update(x=it['x'], y=it['y'])
        out['art'] = copy.deepcopy(it['art'])
        if it['container']:
            out.update(container=True, open=it['serial'] in self.known,
                       knownItems=len(self.children(it['serial'])) if it['serial'] in self.known else 0)
        return out

    def stairs_drift(self):
        """The great hall stairs are two tiles wide (y 2332 and 2333): stepping along them, the client may put him
        on the south row (2026-12-06 17:45: at 929,2333 at z 23, and the way on was planned as if on the floor)."""
        return 1 if self.me['f'] == 's' and 929 <= self.me['x'] <= 932 and self.me['y'] == 2332 else 0

    def get_status(self):
        pack = self.items[self.me['pack']]
        return {'bridge': self.version, 'halted': self.halted, 'takenOver': self.taken_over,
                'character': self.me['character'], 'serial': self.me['serial'], 'map': 0,
                'x': self.me['x'] + getattr(self, 'west_drift', 0), 'y': self.me['y'] + self.stairs_drift(), 'z': self.me['z'], 'hits': 100, 'hitsMax': 100,
                'mana': self.me['mana'], 'manaMax': 100, 'weight': self.weight(), 'weightMax': self.me['weightMax'],
                'mounted': True, 'targeting': bool(self.targeting), 'holding': None,
                'backpack': dict(self.item_json(pack), items=len(self.children(pack['serial']))),
                'hands': [self.item_json(self.items[self.me['hands']])] if self.me['hands'] else []}

    def get_rules(self):
        return copy.deepcopy(self.rules)

    def get_messages(self, after=0):
        return {'lastMessageId': len(self.messages), 'messages': [m for m in self.messages if m['id'] > int(after)]}

    def get_item(self, serial):
        it = self.require(serial)
        return {'item': self.item_json(it), 'insideOf': [self.item_json(c) for c in self.chain(serial)] +
                ([{'serial': self.me['serial'], 'mobile': 'Clem'}] if self.carried(serial) and serial != self.me['pack']
                 else [])}

    def get_contents(self, serial, depth=1):
        it = self.require(serial)
        known = serial in self.known or serial == self.me['pack']

        def items(s, level):
            out = []
            for c in self.children(s):
                j = self.item_json(c)
                if c['container'] and level + 1 < int(depth) and c['serial'] in self.known:
                    j['items'] = items(c['serial'], level + 1)
                out.append(j)
            return out
        return {'container': self.item_json(it), 'area': [44, 65, 142, 94], 'items': items(serial, 0) if known else []}

    def get_nearby(self, range=12, containers=0):
        out = [self.item_json(i) for i in self.items.values()
               if i['parent'] is None and self.dist(i) <= int(range)]
        return {'items': out, 'mobiles': []}

    def post_resume(self, handback=None):
        was = bool(self.halted or self.taken_over)
        self.halted = self.taken_over = None
        return {'done': was}

    def post_close(self, serial):
        return {'done': True}

    def post_cancel(self):
        self.targeting = None
        return {'done': True}

    def post_open(self, serial):
        it = self.require(serial)
        if not it['container']:
            raise err(403, 'only containers can be opened')
        self.in_reach(serial)
        if serial in self.trapped:
            self.note('TRAP', serial)
        self.known.add(serial)
        self.note('open', serial)
        if serial in self.slow_open:
            # the chest's window opened before its items came (a second gems bag made beside the first, 2026-12-06)
            self.slow_open.discard(serial)
            return {'opened': True, 'messages': [], 'contents': dict(self.get_contents(serial), items=[])}
        return {'opened': True, 'messages': [], 'contents': self.get_contents(serial)}

    def name_lines(self, it):
        lines = [it['name'] or (('an ' if it['type'][:1] in 'aeiou' else 'a ') + it['type'])]
        if it['container']:
            if it.get('locked'):
                lines.append('(locked down & secure)' if it['secure'] else '(locked down)')
            lines.append(f"({self.count_in(it['serial'])} items, {self.stones(it['serial'])} stones)")
        elif it.get('locked'):
            lines.append('(locked down)')
        return lines

    def post_name(self, serial):
        out = []
        for k, s in enumerate(str(serial).split(',')):
            if k:
                self.actions += 1
                self.time += ACTION
            if s not in self.items or not (self.visible(s) or s == self.me['serial']):
                raise err(404, f'no such item nearby: {s}')
            it = self.items[s]
            lines = self.name_lines(it)
            it['named'] = ' / '.join(lines)
            out.append({'serial': s, 'answered': True, 'lines': lines})
        return out

    # ---- walking ----
    def step_to(self, node):
        self.me['x'], self.me['y'], self.me['f'] = node
        self.west_drift = 0
        if node[2] == 's':
            for st in S.STAIRS:
                if node[:2] in st['tiles']:
                    k = st['tiles'].index(node[:2])
                    self.me['z'] = 6 + round(20 * k / (len(st['tiles']) - 1))
        else:
            self.me['z'] = 6 if node[2] == 'g' else 26
        self.time += STEP
        self.note('step', node)

    def hop(self, target, distance=0):
        """Walk to target (x, y) the way the client would: straight if the straight line is free, else its
        path-finder (logged). Returns True when within distance."""
        here = (self.me['x'], self.me['y'], self.me['f'])
        if S.cheb(here, target) <= distance:
            return True
        if self.weight() > self.me['weightMax']:
            self.overloaded_walks += 1
            self.note('overloaded', self.weight())
            return False
        blocked = self.blocked()
        straight = None
        a, b = here[:2], tuple(target[:2])
        dx, dy = b[0] - a[0], b[1] - a[1]
        f = here[2]
        if f != 's' and (not dx or not dy or abs(dx) == abs(dy)):
            nodes = [(t[0], t[1], f) for t in S.line(a, b)[1:] if S.cheb(t, b) >= distance]
            if all(self.site.free(n, blocked) for n in nodes):
                straight = nodes
        if straight is None:
            # the next step along the stairs stays on them (up to the top, down to the foot)
            goal = next((n for n in self.site.neighbours(here, blocked) if n[:2] == b), None)
            if goal is not None:
                self.step_to(goal)
                self.forget_far()
                return S.cheb(self.here(), b) <= distance
            # the client's own path-finder, on his own floor: to the spot, or the nearest free one within distance
            floor = f if f != 's' else 'g'
            ends = [(b[0] + i, b[1] + j, floor) for i in range(-distance, distance + 1)
                    for j in range(-distance, distance + 1) if self.site.free((b[0] + i, b[1] + j, floor), blocked)]
            paths = [p for p in (self.site.route(here, e, blocked) for e in ends) if p]
            if not paths:
                self.note('no path', target)
                return False
            path = min(paths, key=len)
            self.note('PATHFINDER', here, tuple(target), len(path) - 1)
            straight = path[1:]
        for n in straight:
            if S.cheb(n, b) < distance:
                break
            self.step_to(n)
        self.forget_far()
        return S.cheb(self.here(), b) <= distance

    def post_walk(self, x=None, y=None, to=None, distance=None, run=None, wait=None):
        if to is not None:
            it = self.require(to)
            r = self.root(to)
            if r is None:
                return {'arrived': True, 'walking': False, 'x': self.me['x'], 'y': self.me['y'], 'z': self.me['z']}
            target, distance = (r['x'], r['y']), int(distance if distance is not None else 1)
        else:
            target, distance = (int(x), int(y)), int(distance or 0)
        self.note('walk', target, distance)
        ok = self.hop(target, distance)
        return {'arrived': ok, 'x': self.me['x'], 'y': self.me['y'], 'z': self.me['z'],
                'tilesLeft': S.cheb(self.here(), target)}

    def post_steps(self, path, run=1):
        """Bridge 18: each tile in turn, straight to the client's walking (no path-finder). A step onto anything
        but the next tile isn't taken: he stops there, as the bridge does."""
        if self.version < 18:
            raise err(404, 'no endpoint POST /steps')
        pts = [tuple(int(v) for v in p.split(',')) for p in path.split(';') if p]
        if pts and pts[0] == self.here():
            pts = pts[1:]
        prev = self.here()
        for t in pts:
            if S.cheb(prev, t) != 1:
                raise err(400, f"tile {t[0]},{t[1]} isn't next to {prev[0]},{prev[1]}")
            prev = t
        self.note('steps', pts)
        reached, stopped = -1, None
        blocked = self.blocked()
        for k, t in enumerate(pts):
            if self.weight() > self.me['weightMax']:
                self.overloaded_walks += 1
                self.note('overloaded', self.weight())
                stopped = 'no progress'
                break
            here = (self.me['x'], self.me['y'], self.me['f'])
            n = next((n for n in self.site.neighbours(here, blocked) if n[:2] == t), None)
            if n is None:
                self.note('STEP REFUSED', here, t)
                stopped = 'no progress'
                break
            self.step_to(n)
            reached = k
        self.forget_far()
        out = {'arrived': bool(pts) and self.here() == pts[-1] or not pts, 'x': self.me['x'], 'y': self.me['y'],
               'z': self.me['z'], 'reached': reached, 'tiles': len(pts)}
        if stopped:
            out['stopped'] = stopped
        return out

    def post_travel(self, path):
        pts = [tuple(int(v) for v in p.split(',')) for p in path.split(';') if p]
        if not pts or len(pts) > 200:
            raise err(400, 'give 1 to 200 waypoints as path=x,y;x,y;...')
        self.note('travel', pts)
        end = pts[-1]
        # a ride from the top of the west stairs: the client takes him down onto the stairs beside the top step and
        # stops (2026-12-07 12:26: from 921,2322 z26, a ride to 923,2322 ended at 922,2323 z23, three times over)
        if (self.me['x'], self.me['y'], self.me['f']) == (S.STAIRS[1]['tiles'][-1] + ('u',)):
            self.step_to(S.STAIRS[1]['tiles'][-2] + ('s',))
            self.west_drift = 1
            self.note('STAIRS RIDE', pts)
            return {'arrived': False, 'x': self.me['x'] + 1, 'y': self.me['y'], 'z': self.me['z'], 'reached': 0,
                    'stopped': 'no progress'}
        # the real client's path-finder won't ride through the gap past the tables (2026-12-06): he takes a step off
        # to the side and the ride stops
        here, line = self.here(), []
        for p in pts:
            try:
                line += S.line(here[:2], p)
            except ValueError:  # not straight: the gap only if it ends in it
                line.append(p)
            here = p
        if S.TABLE_GAP & set(line):
            h = self.here()
            blocked = self.blocked()
            off = next((n for n in self.site.neighbours((h[0], h[1], self.me["f"]), blocked) if n[:2] not in S.TABLE_GAP and n[1] != h[1]), None)
            if off:
                self.me['x'], self.me['y'] = off[0], off[1]
            self.note('TABLE GAP', pts)
            return {'arrived': False, 'x': self.me['x'], 'y': self.me['y'], 'z': self.me['z'], 'reached': 0,
                    'stopped': 'no progress'}
        best, since = S.cheb(self.here(), end), 0.0
        stopped = None
        reached = 0
        for k, p in enumerate(pts):
            t0 = self.time
            ok = self.hop(p, 1 if k == len(pts) - 1 else 2)
            d = S.cheb(self.here(), end)
            if d < best:
                best, since = d, 0.0
            else:
                since += self.time - t0 + 0.5
            if ok:
                reached = k
            elif self.weight() > self.me['weightMax'] or since > TRAVEL_STUCK or not ok:
                stopped = 'no progress'
                break
        arrived = S.cheb(self.here(), end) <= 1
        out = {'arrived': arrived, 'x': self.me['x'], 'y': self.me['y'], 'z': self.me['z'], 'reached': reached}
        if not arrived and not stopped:
            stopped = 'no progress'
        if stopped and not arrived:
            out['stopped'] = stopped
        return out

    # ---- moving things ----
    def lift_check(self, it):
        if it['parent'] is None and it['graphic'] in self.rules.get('neverTouch', []):
            raise err(403, 'the agent may never pick up that kind of item on the floor')
        for c in [it] + self.chain(it['serial']):
            if c['serial'] in self.off_limits:
                raise err(403, 'that is in an off-limits container')
        if it.get('locked'):
            raise err(409, 'could not pick it up: That is locked down.')
        self.in_reach(it['serial'])

    def post_move(self, serial, to=None, x=None, y=None, amount=None, ground=None):
        it = self.require(serial)
        self.lift_check(it)
        if to is not None and it['parent'] == to and amount is None and not ground:
            # dropped again where it already is: the server says nothing, and the bridge stops as if it went quiet
            # (2026-12-06 17:21:30, the move sent again after Razor's click)
            self.halted = f'no answer after dropping {serial}'
            raise err(423, f'stopped because the server went quiet ({self.halted})')
        if ground:
            if it['graphic'] not in self.rules.get('dropOnGround', []):
                raise err(403, "the rules don't allow putting that on the ground (dropOnGround)")
            tx, ty = int(x), int(y)
            if S.cheb(self.here(), (tx, ty)) > S.REACH:
                raise err(409, f'{tx},{ty} is too far away to put something down (reach is 2)')
            it.update(parent=None, x=tx, y=ty, z=6)
            self._kids_key = None
            self.note('drop on ground', serial, (tx, ty))
            return {'moved': True, 'weight': self.weight(), 'item': self.item_json(it), 'messages': []}
        target = self.items.get(to)
        if target is None or not self.visible(to):
            raise err(404, 'no such container nearby')
        if to == serial:
            raise err(400, "can't drop an item into itself")
        stack = not target['container'] and target['graphic'] == it['graphic'] and target['hue'] == it['hue'] \
            and target['stackable']
        if not target['container'] and not stack:
            raise err(403, 'items can only go into containers or onto a stack of the same kind')
        for c in [target] + self.chain(to):
            if c['serial'] in self.off_limits:
                raise err(403, 'that is in an off-limits container')
        self.in_reach(to)
        # the part lifted
        moving = it
        n = int(amount) if amount else it['amount']
        if 0 < n < it['amount']:
            if not it['stackable']:
                raise err(400, 'only a stack can be split')
            rest = dict(it, serial=self.new_serial(), amount=it['amount'] - n)
            self.items[rest['serial']] = rest
            it['amount'] = n
        dest = target if target['container'] else self.items[target['parent']] if target['parent'] else None
        messages = []

        def refuse(text):
            messages.append({'text': text})
            self.say(text)
            self.note('refused', serial, to, text)
            return {'moved': False, 'item': self.item_json(it), 'messages': messages}

        carried_before = self.carried(serial)
        if serial == self.me['hands']:
            self.me['hands'] = None
        into_pack = dest is not None and (dest['serial'] == self.me['pack'] or self.carried(dest['serial']))
        if dest is not None and dest['serial'] == S.BARREL:
            return self.into_barrel(it)
        if target['container'] and x is None and it['stackable']:
            pile = next((c for c in self.children(to) if c['serial'] != serial and not c['container'] and
                         c['graphic'] == it['graphic'] and c['hue'] == it['hue'] and c['stackable']), None)
            if pile:
                # dropped with no spot, the server stacks it onto a pile of its kind there and the dropped one is
                # gone: the bridge has no answer for it and stops as if the server went quiet (2026-12-06 17:28:34,
                # a Weaken Scroll into his pack)
                pile['amount'] += it['amount']
                self.delete(serial)
                self.note('merge', serial, pile['serial'])
                self.halted = f'no answer after dropping {serial}'
                raise err(423, f'stopped because the server went quiet ({self.halted})')
        if dest is not None:
            adding = 0 if stack else 1 + (self.count_in(serial) if it['container'] else 0)
            if self.count_in(dest['serial']) + adding > LIMIT and not into_pack:
                return refuse('That container cannot hold more items.')
            if dest.get('secure') and self.weight_of(dest['serial']) + self.weight_of(serial) > SECURE_STONES:
                return refuse('That container cannot hold more weight.')
            if into_pack and not carried_before and self.weight() + self.weight_of(serial) > self.me['weightMax'] + 30:
                return refuse('That container cannot hold more weight.')
        if stack:
            target['amount'] += it['amount']
            del self.items[serial]
            self.note('merge', serial, to)
            return {'moved': True, 'mergedIntoStack': True, 'messages': messages}
        it['parent'] = to
        self._kids_key = None
        it['x'], it['y'] = (int(x) if x is not None else 44, int(y) if y is not None else 65)
        if it['container'] and into_pack:
            self.known.add(serial)  # Razor's AutoSearch opens every bag that lands in his pack
        self.note('move', serial, to)
        if self.weight() > self.me['weightMax']:
            self.note('OVERWEIGHT', self.weight())
        if it['container'] and into_pack and self.razor_autosearch:
            # Razor double-clicks the bag as it lands, before the bridge has its answer: the move is done, and the
            # bridge says the user took over (2026-12-06 17:21:24)
            self.taken_over = f'a double-click at 17:21:{self.actions % 60:02d}'
            raise err(423, f'the user took over ({self.taken_over}); resume when they hand the character back')
        return {'moved': True, 'item': self.item_json(it), 'messages': messages}

    def into_barrel(self, it):
        """The barrel by Icepick's square takes a drop without a word, so the bridge stops as if the server went
        quiet, every time (2026-12-04 23:26 tinkering, 2026-12-06 sorting); what's in it goes after three minutes
        (left there here), and its 50th item empties it at once."""
        self.barrel_count += 1
        self.note('trash', it['serial'], it['type'])
        it['parent'] = S.BARREL
        # his client doesn't see into the closed barrel: the item is unknown to it now (2026-12-06 17:35:54, a 404)
        self._kids_key = None
        if self.barrel_count % BARREL_FULL == 0:
            self.say('The trash is full! Emptying!', S.BARREL)
            for c in list(self.children(S.BARREL)):
                self.delete(c['serial'])
        self.halted = f"no answer after dropping {it['serial']}"
        raise err(423, f"stopped: {self.halted}")

    def delete(self, serial):
        for c in self.children(serial):
            self.delete(c['serial'])
        self.items.pop(serial, None)
        self.known.discard(serial)
        self._kids_key = None

    def post_equip(self, serial):
        it = self.require(serial)
        self.lift_check(it)
        if self.me['hands']:
            self.items[self.me['hands']]['parent'] = self.me['pack']
        it['parent'] = self.me['serial']
        self._kids_key = None
        self.me['hands'] = serial
        self.note('equip', serial)
        return {'equipped': True, 'messages': []}

    def post_use(self, serial, target=None):
        it = self.require(serial)
        if target is None:
            raise err(403, 'not allowed')
        tgt = self.require(target)
        r = self.root(target)
        if r is not None and self.dist(r) > TARGET_REACH:
            raise err(409, f'too far away ({self.dist(r)} tiles, reach is {TARGET_REACH}); walk closer first')
        if it['graphic'] in ('0x0F9E', '0x0F9F'):  # scissors
            return self.cut(it, tgt)
        if self.me['hands'] != serial:
            raise err(409, 'that must be in his hands')
        if not it.get('charges'):
            self.say('This item is out of charges.')
            return {'targeted': False, 'messages': [{'text': 'This item is out of charges.'}]}
        it['charges'] -= 1
        it['true_name'] = re.sub(r'\(\d+ charges?\)', f"({it['charges']} charges)", it['true_name'] or '')
        it['name'] = it['true_name']
        if tgt.get('true_name'):
            tgt['name'] = tgt['true_name']
        self.note('identify', target, tgt['name'])
        return {'targeted': True, 'target': {'serial': target, 'name': tgt['name']},
                'messages': [{'text': tgt['name'] or ''}]}

    def cut(self, scissors, tgt):
        if not self.carried(scissors['serial']) or not self.carried(tgt['serial']):
            raise err(409, 'both must be in his pack')
        made = tgt.get('cuts_into')
        t = tgt['type'].lower()
        if re.search(r"\b(robe|wizard's hat)\b", t):
            made = None  # 2026-12-06 17:35: "Scissors cannot be used on that to produce anything." (a robe, a wizard's hat)
        elif not made and (t.startswith(('leather', 'studded')) or tgt['graphic'] in ('0x1078', '0x1079')):
            made = {'graphic': '0x1081', 'type': 'cut up leather', 'amount': max(1, tgt['amount'] * 4), 'weight': 1}
        elif not made and re.search(r'\b(hat|cap|robe|shirt|tunic|doublet|skirt|kilt|pants|cloak|dress|sash|apron|'
                                    r'surcoat|bandana|bonnet)\b', t):
            made = {'graphic': '0x1766', 'type': 'cut cloth', 'amount': 8, 'weight': 0.1}
        if not made:
            self.say("Scissors cannot be used on that to produce anything.")
            return {'targeted': True, 'messages': [{'text': 'Scissors cannot be used on that to produce anything.'}]}
        self.delete(tgt['serial'])
        self.add(dict(made, stackable=True), parent=self.me['pack'])
        self.note('cut', tgt['serial'])
        return {'targeted': True, 'messages': []}

    def post_say(self, text):
        t = text.lower()
        if t in ('i wish to release this', 'i wish to lock this down'):
            self.targeting = t
        self.note('say', text)
        return {'messages': []}

    def post_target(self, serial):
        it = self.require(serial)
        what, self.targeting = self.targeting, None
        if S.cheb(self.here(), (it['x'], it['y'])) > S.REACH:
            return {'messages': [{'text': 'That is too far away.'}]}
        if what == 'i wish to release this':
            if not it.get('locked'):
                return {'messages': [{'text': "That isn't locked down."}]}
            it['locked'] = False
            text = 'That is no longer locked down.'
        elif what == 'i wish to lock this down':
            it['locked'] = True
            text = 'That is now locked down.'
        else:
            raise err(409, 'no target cursor')
        self.note('house', what, serial)
        return {'messages': [{'text': text}]}

    # ---------------------------------------------------------------------------------------------------------
    # questions the tests ask
    def where(self, serial):
        it = self.items.get(serial)
        return None if it is None else it['parent']

    def events(self, what):
        return [e for e in self.log if e[1] == what]
