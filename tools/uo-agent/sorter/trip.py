#!/usr/bin/env python3
"""One trip behind the user's table: sort the loot in the east dump chests (and the user's loot bag in Clem's pack),
top up the entrance reagent chest, or both, in one walk (DESIGN.md, "A trip").

  python3 -I sorter/trip.py [--sort] [--topup]

The shape of a trip: in past the table once; the backup reagents for a top-up picked up at the forge (where he comes
in); south along the line (a spare ID wand on the way if his is low); at the depot (939,2349) the dump chests and
every bag in them opened where they stand, everything named, the magic ones identified, every item planned, and
whatever goes to a chest in reach of the depot moved straight there; then the rest in loads, each walking the line
outward once, stopping only where its chests are, as few stops as reach them; out from the north end, the table
locked down as he passes it, parked in the great hall. The plan is always made from what he has just seen, so
running it again after a stop carries on from what's there.
"""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
import castle_plan  # noqa: E402
import castle_site  # noqa: E402
from sorter import items as I  # noqa: E402
from sorter import rules as R  # noqa: E402
from sorter import site as S  # noqa: E402
from sorter.bridge import Stop, UserHas  # noqa: E402
from sorter.placement import AREA, BAG_AREA, Layout  # noqa: E402
from sorter.walker import Walker  # noqa: E402

PLAN = castle_plan.plan()
SIDE = 'east'
LIMIT = 125
SECURE_STONES = 395
SPARES = '0x4049D6B8'          # the spare ID wands pouch, in the supplies chest
DROP_SPOT = (90, 120)          # inside a backpack's, a bag's and a chest's gump alike
USER_LOOT_BAG = '0x409167C6'   # the user's loot bag: stays in Clem's pack, emptied (the user, 2026-11-24)
KEEP_IN_PACK = set(S.CLEM_OWN)  # Clem's own things (site.CLEM_OWN): never sorted, never moved
WAND_LOW = 30                  # fewer charges than this in his hand: a spare comes along on the way in
UNIDENTIFIED = re.compile(r'^(an? )?magic ', re.I)
DEPOT = (S.DEPOT[0], S.DEPOT[1], 'g')
BAG_WEIGHT = 3                 # an empty backpack
TOPUP = 250                    # the entrance reagent chest is kept at 250 of each (the user, 2026-11-22)
ENTRANCE = '0x406F2466'        # the user's secure entrance reagent chest, 938 2nd, by the window
BACKUP = '0x4059020A'          # the user's own backup reagents chest by the forge, 2327 2nd: the first source
BAGS_IN_BACKUP = {'0x0E75', '0x0E76'}  # looked in: backpacks and bags, never pouches (trapped) or boxes
# a GM armour set's pieces, by the client's type names (sortbatch.SET_PIECES)
SET_PIECES = {'ringmail gloves': 'gloves', 'ringmail sleeves': 'sleeves', 'chainmail leggings': 'leggings',
              'chainmail tunic': 'tunic', 'platemail gorget': 'gorget', 'plate helm': 'helm', 'close helmet': 'helm',
              'close helm': 'helm', 'helmet': 'helm', 'nose helm': 'helm'}


class Trip:
    def __init__(self, bridge, site=None, say=print, save_label=None, names=None, estimates=None, state=None,
                 save_state=None, record_chest=None):
        self.b, self.site, self.say = bridge, site or S.Site(), say
        self.w = Walker(bridge, self.site, say)
        self.save_label = save_label or (lambda serial, text: None)
        self.names_cache = names or (lambda: {})
        self.estimates = estimates or {}  # chest -> items it held at the last count
        # the loot he has in his pack, kept across a stop so a run after it knows those are loot, not his own
        self.state = state if state is not None else {}
        self.save_state = save_state or (lambda state: None)
        self.record_chest = record_chest or (lambda chest, items: None)
        self.opened = set()       # containers opened on this trip (his client knows them while they're near)
        self.seen = {}            # container -> its items as last seen
        self.parent_of = {}       # item -> the container he last saw it in
        self.names = {}           # serial -> what a single click said (first line)
        self.full = set()         # chests the server said are full
        self.report = collections.defaultdict(list)
        self.line = {}            # stand -> steps from the depot
        # empty backpacks in his pack, for new bags; kept across a stop (2026-12-06: each run took more)
        self.empties = list(self.state.get('empties', []))
        self.trash_later = []     # empty ID wands, for the barrel
        self.bag_holder = {}      # loot bag -> the dump chest (or his pack) it's in
        self.items = {}
        self.taken = set()        # backpacks taken from the spare backpacks chest
        self.scissors = None      # (serial, chest, x, y) while borrowed
        self.carrying = set()     # what this load carries
        self.carried_bags = []    # loot bags in his pack, to go to the spare backpacks chest once emptied
        self.stowed = set()       # loot bags put away
        self.tools = []           # shovels and axes for the tools room
        self.dests = {}           # serial -> where it goes, for everything still to put away
        self.items_returned = {}  # (reagent, chest) -> amounts put back after a top-up
        self.top = None
        st = self.b.status()
        self.pack = st['backpack']['serial']
        self.spine = self.site.route(DEPOT, (S.TABLE_BEHIND[0], S.TABLE_BEHIND[1], 'g'), self.open_blocked())

    # ---------------------------------------------------------------------------------------------------------
    # what he knows
    def open_blocked(self):
        b = dict(self.site.blocking)
        if not S.TABLE_GATE:  # no gate (2026-12-26): the furniture as it stands
            return b
        b.pop((S.TABLE_HOME[0], S.TABLE_HOME[1], 'g'), None)
        b[(S.TABLE_ASIDE[0], S.TABLE_ASIDE[1], 'g')] = S.TABLE
        return b

    def labels(self):
        return self.b.labels()

    def look(self, serial):
        """What a container holds, opening it if his client doesn't know (never opened, or forgotten since)."""
        c = self.b.contents(serial) if serial in self.opened or serial == self.pack else None
        stale = c is None or (not c['items'] and self.seen.get(serial))
        if serial != self.pack and (serial not in self.opened or stale):
            c = self.b.open(serial)
            self.opened.add(serial)
        elif c is None:
            c = self.b.contents(serial)
        self.seen[serial] = c['items']
        for i in c['items']:
            self.parent_of[i['serial']] = serial
        return c['items']

    def holders(self, serial):
        """The containers a loot item is in, outermost first, as the survey found them."""
        chain = []
        cur = self.items.get(serial, {}).get('bag') or self.bag_holder.get(serial)
        while cur:
            chain.insert(0, cur)
            cur = self.items.get(cur, {}).get('bag') or self.bag_holder.get(cur)
        return chain

    def known(self, serial):
        """His client knows the item now: reopen what holds it, outside in, if it has forgotten (a walk past 18
        tiles: 2026-11-27, the barrel from the dump chests; the bags' contents after a round of the east wall)."""
        if self.b.item(serial):
            return
        for c in self.holders(serial):
            if c == self.pack:
                continue
            if self.carried(c):  # a bag in his pack whose contents his client forgot: open it again
                self.opened.discard(c)
                self.look(c)
                continue
            if not self.b.item(c) or not self.b.contents(c) or not self.b.contents(c)['items']:
                self.opened.discard(c)
            self.look(c)
        if not self.b.item(serial):
            raise Stop(f'{serial} is not where it was ({" > ".join(self.holders(serial))})')

    def where(self, serial):
        """The chain of containers holding serial, outermost first (from his client), or []."""
        it = self.b.item(serial)
        if not it:
            return []
        return [c['serial'] for c in reversed(it.get('insideOf', [])) if 'mobile' not in c]

    def chest_of(self, container):
        """The castle chest (or other container on the ground) a container is in, or the container itself."""
        if container in PLAN or container == S.BARREL:
            return container
        if container == SPARES:  # its label doesn't say (labels.json: "ID wands & staves (spares)")
            return castle_site.targets('supplies', SIDE)[0]
        chain = self.where(container)
        if chain:
            return chain[0]
        up = container  # out of his client's sight now: where he last saw it
        for _ in range(4):
            up = self.parent_of.get(up)
            if up is None or up == self.pack:
                break
            if up in PLAN:
                return up
        # out of his client's sight: a bag's label says which chest it's in ("bag: KIND (WHAT, PLACE chest)")
        m = re.search(r'\(([^()]*), ([^()]*) chest\)$', self.labels().get(container, ''))
        if m:
            found = [s for s, e in PLAN.items() if (e['what'], e['place']) == (m.group(1), m.group(2))]
            if len(found) == 1:
                return found[0]
        return container

    def spot(self, serial):
        if serial in PLAN:
            e = PLAN[serial]
            return (e['x'], e['y'], e['z'])
        if serial == S.BARREL:
            return S.BARREL_AT + (6,)
        it = self.b.item(serial)
        if it and 'distance' in it['item']:
            return (it['item']['x'], it['item']['y'], it['item']['z'])
        raise Stop(f'where is {serial}?')

    def count(self, chest):
        """Items in a chest, counting the bags' contents; from what he saw, else the single click."""
        if chest in self.seen:
            n = 0
            for i in self.seen[chest]:
                n += 1
                if i.get('container'):
                    n += len(self.seen.get(i['serial'], [])) if i['serial'] in self.seen else i.get('knownItems', 0)
            return n
        # not seen yet (far off): the last count recorded (layout.json); the real one is read when he gets there
        return self.estimates.get(chest, 0)

    def has_room(self, chest, n=1):
        return chest not in self.full and self.count(chest) + n <= LIMIT

    def name_of(self, serial):
        return self.names.get(serial) or self.names_cache().get(serial, '').split(' / ')[0]

    # ---------------------------------------------------------------------------------------------------------
    # the line: how far along it from the depot each standing spot is
    def far(self, stand):
        if stand not in self.line:
            d = self.site.distance(DEPOT, stand, self.open_blocked())
            self.line[stand] = 10 ** 6 if d is None else d
        return self.line[stand]

    def stand_for(self, spots):
        """As few standing spots as reach these (x, y, z) spots, the walkway's first."""
        return self.site.cover(spots, self.spine, self.w.blocked())

    def go(self, stand, what='', reach=None):
        """To a standing spot; a tile off will do when everything in `reach` (spots) is still in reach from there."""
        accept = (lambda h: all(self.site.reaches(h, sp) for sp in reach)) if reach else None
        self.w.go(stand, what, accept=accept)

    def reach(self, serial):
        """Walk within reach of a container (and of everything it's in), by the plan's spot for a castle chest."""
        here = self.w.here()
        sp = self.spot(self.chest_of(serial))
        if self.site.reaches(here, sp):
            return
        stands = self.stand_for([sp])
        self.go(stands[0][0], f'to {serial}')

    # ---------------------------------------------------------------------------------------------------------
    # the trip
    def run(self, sort=True, topup=False):
        """The whole trip. A takeover or the bridge stopping (the server quiet) stops it where it is, nothing more
        sent; any other stop still takes him out past the table and locks it (the table always ends locked down),
        then says why."""
        try:
            self.w.enter()
            if topup:
                self.topup_take()  # he comes in at the forge end, where the backup chest is
            if sort:
                self.wand_on_the_way()
            self.go(DEPOT, 'to the dump chests')
            if topup:
                self.topup_put()
            if sort:
                self.sort()
                self.return_empties()
                self.wands_back()
            if self.dests:  # what's still to go (the top-up's surplus, back where it came from) on the way out
                self.walk_out([s for s in self.dests if self.carried(s)])
            if topup:
                self.topup_report()
            self.record()
            self.leave()
        except UserHas:
            raise
        except Stop as e:
            if str(e).startswith('the bridge stopped'):
                raise
            self.report['STOPPED'].append(str(e))
            try:
                self.leave()
            except Stop as e2:
                self.report['STOPPED'].append(f'and on the way out: {e2}')
            raise
        return self.report

    def record(self):
        """What the castle chests hold now, for layout.json (read from his client; nothing is sent)."""
        for c in list(self.seen):
            if c in PLAN:
                got = self.b.contents(c)
                if got is not None:
                    self.record_chest(c, got['items'])

    def leave(self):
        self.w.leave()

    # ---- the entrance reagent chest (the user, 2026-11-22; CASTLE.md "Topping up the entrance reagent chest") ----
    def reagent_piles(self, chest, depth=0):
        """Every reagent pile in a chest and in the backpacks and bags in it (never pouches or boxes)."""
        out = []
        for i in self.look(chest):
            if i['graphic'] in I.REAGENTS:
                out.append(dict(i, bag=chest))
            elif i['graphic'] in BAGS_IN_BACKUP and depth < 2 and i['serial'] not in self.b.rules().get('offLimits', []):
                out += self.reagent_piles(i['serial'], depth + 1)
        return out

    def topup_take(self):
        """At the forge end, where he comes in: up to 250 of each reagent from the user's backup chest, and from
        the main reagents chest on the way south what the backup hasn't got. How much the entrance chest needs is
        only known at the depot, so he takes enough for an empty one; what's over goes back where it came from on
        his next pass north (this trip's way out, or its first load)."""
        self.top = {'taken': {'backup': {}, 'main': {}}, 'held': {}}
        want = {g: TOPUP for g in I.REAGENTS}
        for chest, name in ((BACKUP, 'backup'), (castle_site.targets('reagents', SIDE)[0], 'main')):
            if not any(want.values()):
                break
            self.reach(chest)
            piles = self.reagent_piles(chest)
            self.top['held'][name] = {g: sum(p.get('amount', 1) for p in piles if p['graphic'] == g) for g in I.REAGENTS}
            for g in I.REAGENTS:
                for p in [p for p in piles if p['graphic'] == g]:
                    if want[g] <= 0:
                        break
                    n = min(want[g], p.get('amount', 1))
                    self.known(p['serial']) if p['serial'] in self.items else None
                    self.move(p['serial'], self.pack, amount=n if n < p.get('amount', 1) else None)
                    self.items[p['serial']] = dict(p, amount=n, bag=self.pack)
                    self.top.setdefault('piles', []).append((p['serial'], g, name, p['bag']))
                    self.top['taken'][name][g] = self.top['taken'][name].get(g, 0) + n
                    want[g] -= n

    def topup_put(self):
        """At the depot: the entrance chest topped up to 250 of each, onto its piles; what's over stays in his pack
        to go back."""
        self.top['before'] = {g: 0 for g in I.REAGENTS}
        there = {}
        for i in self.look(ENTRANCE):
            if i['graphic'] in I.REAGENTS:
                self.top['before'][i['graphic']] += i.get('amount', 1)
                there.setdefault(i['graphic'], i['serial'])
        need = {g: max(0, TOPUP - n) for g, n in self.top['before'].items()}
        for serial, g, name, home in list(self.top.get('piles', [])):
            if need[g] <= 0:
                continue
            have = self.items[serial]['amount']
            n = min(need[g], have)
            to = there.get(g)
            if to:
                r = self.move(serial, to, amount=n if n < have else None)
            else:
                x, y = Layout(self.seen[ENTRANCE], AREA).spot({'w': 30, 'h': 30, 'visible': [0, 0, 30, 30]})
                r = self.move(serial, ENTRANCE, x, y, amount=n if n < have else None)
                there[g] = serial
            if r is None:  # a secure: "That container cannot hold more weight."
                self.tell('the entrance reagent chest is full (a secure holds 395 stones): the rest stays short')
                break
            need[g] -= n
            put = self.top.setdefault('put', {}).setdefault(name, {})
            put[g] = put.get(g, 0) + n
            if n < have:  # the part left in his pack is a new pile: find it
                left = [i for i in self.look(self.pack) if i['graphic'] == g and i['serial'] not in
                        {p[0] for p in self.top['piles']}]
                if left:
                    self.items[left[0]['serial']] = dict(left[0], bag=self.pack)
                    self.top['piles'].append((left[0]['serial'], g, name, home))
            self.items.pop(serial, None) if n == have else None
        self.top['after'] = {g: 0 for g in I.REAGENTS}
        for i in self.look(ENTRANCE):
            if i['graphic'] in I.REAGENTS:
                self.top['after'][i['graphic']] += i.get('amount', 1)
        # the surplus: back to the chest it came from, onto its pile there
        for serial, g, name, home in self.top['piles']:
            if serial in self.items and self.carried(serial):
                self.dests[serial] = ('return', home)

    def topup_report(self):
        """Both tables, every reagent (memory reagent-topup-report): the entrance chest, and the backup chest left."""
        rows = []
        put = self.top.get('put', {})
        for g, n in sorted(I.REAGENTS.items(), key=lambda kv: kv[1]):
            rows.append({'reagent': n, 'before': self.top['before'][g],
                         'from backup': put.get('backup', {}).get(g, 0), 'from main': put.get('main', {}).get(g, 0),
                         'now': self.top['after'][g], 'short': max(0, TOPUP - self.top['after'][g]),
                         'backup left': self.top['held'].get('backup', {}).get(g, 0) - put.get('backup', {}).get(g, 0)})
        self.report['reagent top-up'] = rows
        short = [r['reagent'] for r in rows if r['short']]
        if short:
            self.tell('still short in the entrance chest: ' + ', '.join(short))

    # ---- ID wands ----
    def wand(self):
        """The ID wand in his hand and its charges (0 when none)."""
        hands = self.b.status()['hands']
        for h in hands:
            name = h.get('name') or self.name_of(h['serial'])
            if 'identification' not in name:
                name = ' '.join(self.b.name([h['serial']]).get(h['serial'], []))
            if 'identification' in name:
                m = re.search(r'\((\d+) charges?\)', name)
                return h['serial'], int(m.group(1)) if m else 1
        return None, 0

    def spare_wands(self):
        """The ID wands in the spares pouch with charges left, fewest first: [(charges, serial)]."""
        self.reach(SPARES)
        chest = self.chest_of(SPARES)
        self.look(chest)
        out = []
        for i in self.look(SPARES):
            name = i.get('name') or self.name_of(i['serial'])
            m = re.search(r'identification \((\d+) charges?\)', name)
            if m and int(m.group(1)):
                out.append((int(m.group(1)), i['serial']))
        return sorted(out)

    def wand_on_the_way(self):
        """On the way south past the supplies chest: if he holds fewer than WAND_LOW charges, spares come too
        (into his pack, fewest charges first, the way version 1 used them up), till he has WAND_LOW."""
        _, left = self.wand()
        for i in self.look(self.pack):
            m = re.search(r'identification \((\d+) charges?\)', self.name_of(i['serial']))
            if m:
                left += int(m.group(1))
        if left >= WAND_LOW:
            return
        spares = self.spare_wands()
        while left < WAND_LOW and spares:
            charges, serial = spares.pop(0)
            self.move(serial, self.pack)
            left += charges
            self.say(f'a spare ID wand ({charges} charges) into his pack')
        if left < WAND_LOW:
            self.tell(f'only {left} ID wand charges left, spares and all')

    def tell(self, text):
        if text not in self.report['tell the user']:
            self.report['tell the user'].append(text)

    # ---- moves ----
    def move(self, serial, to, x=None, y=None, amount=None):
        if serial in KEEP_IN_PACK and to != self.pack:
            raise Stop(f'{S.CLEM_OWN[serial]} ({serial}) was about to leave his pack')
        if x is None and to != S.BARREL and self.is_container(to):
            # always a spot: dropped with none, the server stacks a scroll or reagent onto a pile of its kind
            # there, the dropped one is gone, and the bridge stops with no answer (2026-12-06 17:21, 17:28)
            x, y = DROP_SPOT
        r = self.b.move(serial, to, x, y, amount, barrel=S.BARREL)
        if not r.get('moved'):
            text = self.b.texts(r)
            if 'cannot hold more' in text.lower():
                return None
            raise Stop(f'{serial} did not go into {to}: {text or "no reason given"}')
        return r

    def is_container(self, serial):
        if serial == self.pack or serial in PLAN or serial in self.seen or serial in self.empties:
            return True
        it = self.items.get(serial) or (self.b.item(serial) or {}).get('item') or {}
        return I.kind(it) == 'container' if it else False

    def pick(self, serial, amount=None):
        """Into his pack, if he can carry it: never over his maximum (2026-11-26: 415/390)."""
        st = self.b.status()
        return self.move(serial, self.pack, amount=amount)

    # ---------------------------------------------------------------------------------------------------------
    # sorting
    def survey(self):
        """At the depot: every dump chest and every bag in them opened where they stand, and the user's loot bag in
        his pack. Returns (bags, items): the loot bags (outermost) and {serial: item with 'bag'}."""
        bags, items = [], {}
        self.bag_holder = {}
        intake = castle_site.intake(SIDE)
        # 2026-12-06: a spellbook of his was in 'carried' and went into the spellbooks bag: his own never count
        mine = (set(self.state.get('carried', [])) | {USER_LOOT_BAG}) - KEEP_IN_PACK
        roots = [(c, i) for c in intake for i in self.look(c)] + \
                [(self.pack, i) for i in self.look(self.pack) if i['serial'] in mine]
        queue = []
        for holder, i in roots:
            if I.kind(i) == 'container':
                bags.append(i['serial'])
                queue.append(i['serial'])
                self.bag_holder[i['serial']] = holder
            else:
                items[i['serial']] = dict(i, bag=holder)
        while queue:
            bag = queue.pop(0)
            for i in self.look(bag):
                items[i['serial']] = dict(i, bag=bag)
                if I.kind(i) == 'container':
                    queue.append(i['serial'])
        return bags, items

    def identify(self, items):
        """Name every piece of gear (one click each), then the ID wand on the magic ones."""
        gear = [s for s, i in items.items() if I.kind(i) == 'gear']
        for s, lines in self.b.name(gear).items():
            self.names[s] = lines[0] if lines else ''
        magic = [s for s in gear if UNIDENTIFIED.match(self.names.get(s, ''))]
        magic.sort(key=lambda s: items[s]['graphic'] not in I.WANDS)  # wands first: ID wands among them help
        wand, left = self.wand()
        for s in magic:
            while not wand or left <= 0:
                wand, left = self.next_wand(wand)
                if not wand:
                    self.tell(f'{len(magic)} magic items and no ID wand charges left')
                    return
            r = self.b.use(wand, s)
            if not r.get('targeted'):
                if 'charges' in self.b.texts(r).lower():
                    left = 0
                    continue
                raise Stop(f'the ID wand on {s} did nothing: {self.b.texts(r)}')
            left -= 1
            name = (r.get('target') or {}).get('name') or self.b.texts(r)
            self.names[s] = name
            self.say(f'{s}  {name}')
        self.report['ID wand'].append(f'{wand} has {left} charges left')

    def wands_back(self):
        """At the end of a sort the ID wands he has (in his hand, spares in his pack) go back in the spares pouch, an
        empty one in the barrel (the user, 2026-12-07: "the sorting is supposed to put the ID wand away at the end")."""
        wand, _ = self.wand()
        if wand:
            self.move(wand, self.pack)
        for i in self.look(self.pack):
            s = i['serial']
            if s in self.dests or s in KEEP_IN_PACK:
                continue
            m = re.search(r'identification \((\d+) charges?\)', i.get('name') or self.name_of(s))
            if m:
                self.items[s] = dict(i, bag=self.pack)
                self.dests[s] = ('spares',) if int(m.group(1)) else ('trash',)

    def next_wand(self, empty):
        """The empty one into his pack (it goes in the barrel with the trash), a spare from his pack in his hand."""
        if empty:
            self.move(empty, self.pack)
            self.trash_later.append(empty)
            self.items[empty] = next((dict(i, bag=self.pack) for i in self.look(self.pack) if i['serial'] == empty),
                                     {'serial': empty, 'graphic': '0x0DF2', 'type': 'wand', 'bag': self.pack})
        spares = []
        for i in self.look(self.pack):
            name = i.get('name') or self.name_of(i['serial'])
            m = re.search(r'identification \((\d+) charges?\)', name)
            if m and int(m.group(1)) and i['serial'] not in self.trash_later:
                spares.append((int(m.group(1)), i['serial']))
        if not spares:
            return None, 0
        charges, serial = min(spares)
        r = self.b.equip(serial)
        if not r.get('equipped'):
            raise Stop(f'could not put the ID wand {serial} in his hand')
        return serial, charges

    def sort(self):
        bags, items = self.survey()
        if not bags and not items:
            self.say('the dump chests are empty')
            return
        self.items = items
        self.identify(items)
        dests = {}
        for s, i in items.items():
            if I.kind(i) == 'container':
                continue
            dests[s] = R.destination(i, self.name_of(s))
            if dests[s][0] == 'tools room':  # the tools room is tools_room.py's: into his pack for it
                del dests[s]
                self.tools.append(s)
                continue
            self.report[dests[s][0]].append(self.name_of(s) or i['type'])
        for s in self.trash_later:
            dests[s] = ('trash',)
        self.dests.update(dests)
        self.at_the_depot(bags)
        self.loads(bags)
        self.state['carried'] = [s for s in self.state.get('carried', []) if s in self.dests or
                                 s in self.carried_bags]
        self.save_state(self.state)

    # ---- at the depot ----
    def depot_reaches(self, dest):
        """A destination whose chests are all in reach of the depot (gold, gems, house deeds)."""
        if dest[0] in ('bag', 'chest', 'pile'):
            kind = dest[2] if dest[0] == 'bag' else dest[1]
            t = castle_site.targets(kind, SIDE)
            return bool(t) and self.site.reaches(DEPOT, self.spot(t[0]))
        return False

    def at_the_depot(self, bags):
        """Everything bound for a chest the depot reaches goes straight there, out of the loot bags where they
        stand: nothing is carried that doesn't have to be."""
        for s, d in list(self.dests.items()):
            if self.depot_reaches(d):
                if self.deliver(s, d):
                    del self.dests[s]
        for s in self.tools:  # for the tools room: into his pack, and tools_room.py puts them away
            self.known(s)
            if self.move(s, self.pack):
                self.report['in his pack for the tools room (tools_room.py put)'].append(self.name_of(s) or s)

    # ---- deliveries ----
    def resolve(self, serial, dest):
        """The container an item goes into now: (container, onto pile or None, new bag kind or None), or None when
        no chest of its kind has room."""
        item = self.items.get(serial) or {}
        kind = dest[0]
        if kind == 'trash':
            return (S.BARREL, None, None)
        if kind == 'smelt':
            dest = ('pile', 'smelting')
        if kind == 'spares':
            return (SPARES, None, None)
        if kind == 'return':  # the top-up's surplus: onto its pile in the chest (or bag) it came from
            pile = self.pile_in(dest[1], item) if dest[1] in self.seen else None
            return (dest[1], pile, None)
        if kind == 'sets':  # a GM set bag in the GM armour sets chest: which one is seen when he's there
            return (castle_site.targets('GM armour sets', SIDE)[0], None, None)
        if kind == 'cut':  # where the scissors are: the tools chest by the forge
            return (castle_site.targets('tools', SIDE)[0], None, None)
        if kind == 'limit':
            dest = ('bag', dest[2], dest[3])
        kind = dest[0]
        if kind in ('chest', 'pile', 'potion'):
            for c in castle_site.targets(dest[1], SIDE):
                if c in self.full:
                    continue
                pile = self.pile_in(c, item) if kind == 'pile' or item.get('amount', 1) > 1 else None
                if pile or self.has_room(c):
                    return (c, pile, None)
            return None
        if kind == 'bag':
            bag_kind, chest_kind = dest[1], dest[2]
            labels = self.labels()
            for c in castle_site.targets(chest_kind, SIDE):
                bag = self.bag_in(c, bag_kind, labels)
                if bag and c not in self.full and self.has_room(c):
                    pile = self.pile_in(bag, item) if bag in self.seen else None
                    return (bag, pile, None)
            for c in castle_site.targets(chest_kind, SIDE):
                if c not in self.full and self.has_room(c, 2):
                    return (c, None, bag_kind)
            return None
        return None

    def bag_in(self, chest, kind, labels):
        prefix = f'bag: {kind} ('
        items = self.seen.get(chest)
        if items is not None:
            return next((i['serial'] for i in items if labels.get(i['serial'], '').startswith(prefix)), None)
        title = castle_site.chest_title(chest, labels)
        return next((s for s, t in labels.items() if t.startswith(prefix) and f'({title} chest)' in t), None)

    def pile_in(self, container, item):
        if not item or container not in self.seen:
            return None
        for i in self.seen[container]:
            if i.get('graphic') == item.get('graphic') and i.get('hue', 0) == item.get('hue', 0) and \
                    i['serial'] != item['serial'] and (i.get('amount', 1) > 1 or item.get('amount', 1) > 1 or
                                                       I.stackable(i.get('graphic', ''))) and \
                    I.kind(i) != 'gear':  # two single gems stack too (2026-12-06: a sapphire beside a sapphire)
                return i['serial']
        return None

    def deliver(self, serial, dest):
        """Put one item where it goes, from wherever he stands (he must be in reach). True when it went."""
        self.known(serial)
        if dest[0] == 'cut':
            return self.cut(serial)
        if dest[0] == 'sets':
            return self.set_piece(serial)
        for _ in range(3):
            r = self.resolve(serial, dest)
            if r is None:
                self.report['NO ROOM'].append(self.name_of(serial) or serial)
                return False
            container, pile, new_bag = r
            chest = self.chest_of(container) if not new_bag else container
            self.look(chest) if chest not in (S.BARREL,) else None
            if new_bag:
                # one bag of a kind to a chest (the user, 2026-12-07: "There should be a single bag with gems in it"):
                # what he sees in the chest now, looked at again if its client may not have had the bags yet
                existing = self.bag_in(chest, new_bag, self.labels())
                if existing is None:
                    self.opened.discard(chest)
                    self.look(chest)
                    existing = self.bag_in(chest, new_bag, self.labels())
                if existing is not None:
                    container, new_bag = existing, None
            if new_bag:
                container = self.make_bag(chest, new_bag, serial)
                if container is None:
                    return False
                if container == serial:  # it became the new bag's marker
                    return True
                pile = None
            elif container not in (S.BARREL, SPARES) and container != chest:
                self.look(container)
                pile = self.pile_in(container, self.items.get(serial))
            elif container == SPARES:
                self.look(container)
            if not new_bag and container not in (S.BARREL, SPARES):
                pile = self.pile_in(container, self.items.get(serial))  # from what he sees now, not before
            # placed where it fits (a pile: onto it)
            to, x, y = (pile, None, None) if pile else (container, None, None)
            if not pile and container != S.BARREL:
                art = (self.items.get(serial) or {}).get('art') or {'w': 30, 'h': 30, 'visible': [0, 0, 30, 30]}
                area = AREA if container in PLAN else BAG_AREA
                x, y = Layout(self.seen.get(container, []), area).spot(art)
            if self.move(serial, to, x, y) is None:
                self.full.add(chest)
                continue
            if container in self.seen and not pile:
                self.seen[container].append(dict(self.items.get(serial) or {'serial': serial}, x=x, y=y))
            self.say(f"{self.name_of(serial) or (self.items.get(serial) or {}).get('type', serial)} -> "
                     f"{self.labels().get(container, container)}")
            return True
        return False

    def cut(self, serial):
        """Cut with the scissors in his pack, or else the pair from the tools chest (borrowed and put back), and what it
        makes (leather, cloth) goes on to cloth & leather."""
        if not self.scissors:  # his own first (2026-12-05: a pair in his pack, none in the tools chest)
            own = next((i for i in self.look(self.pack) if i['graphic'] in I.SCISSORS), None)
            if own:
                self.scissors = (own['serial'], None, None, None)
        if not self.scissors:
            tools = castle_site.targets('tools', SIDE)[0]
            pair = next((i for i in self.look(tools) if i['graphic'] in I.SCISSORS), None)
            if pair is None:
                self.tell('no scissors in the tools chest: the cloth and leather wait')
                return False
            self.move(pair['serial'], self.pack)
            self.scissors = (pair['serial'], tools, pair.get('x'), pair.get('y'))
        before = {i['serial'] for i in self.look(self.pack)}
        last = max((m.get('id', 0) for m in self.b.messages()), default=0)
        r = self.b.use(self.scissors[0], serial)
        if not r.get('targeted'):
            raise Stop(f'the scissors on {serial}: {self.b.texts(r)}')
        said = (self.b.texts(r) + ' ' + ' '.join(m['text'] for m in self.b.messages() if m.get('id', 0) > last)).lower()
        if 'cannot be used on that' in said or 'can not be used on that' in said:
            # 2026-12-06: a robe and a wizard's hat can't be cut here. Only plain clothing comes to the scissors (magic
            # clothing has its bags), so it's trash (the user, 2026-12-07: "Otherwise they should be trashed")
            self.dests[serial] = ('trash',)
            self.say(f"{self.name_of(serial) or serial} can't be cut: trash")
            return False
        self.say(f'cut {self.name_of(serial) or serial}')
        self.items.pop(serial, None)
        for i in self.look(self.pack):
            if i['serial'] not in before and i['serial'] != self.scissors[0]:
                self.items[i['serial']] = dict(i, bag=self.pack)
                self.dests[i['serial']] = R.destination(i)
                self.carrying.add(i['serial'])
        return True

    def set_piece(self, serial):
        """A GM piece into the first GM set bag that hasn't got one like it (sortbatch, "GM armour sets"); none
        missing it: to the user ("needs your decision"), since a new set is theirs to start."""
        chest = castle_site.targets('GM armour sets', SIDE)[0]
        item = self.items.get(serial) or {}
        kind = SET_PIECES.get(' '.join(item.get('type', '').split()).lower())
        labels = self.labels()
        sets = sorted((i for i in self.look(chest) if labels.get(i['serial'], '').startswith('bag: GM set ')),
                      key=lambda i: labels[i['serial']])
        for bag in sets:
            pieces = {SET_PIECES.get(' '.join(i.get('type', '').split()).lower()) for i in self.look(bag['serial'])
                      if 'exceptional' in (i.get('name') or self.name_of(i['serial'])).lower()}
            if kind not in pieces:
                x, y = Layout(self.seen[bag['serial']], BAG_AREA).spot(item.get('art') or
                                                                       {'w': 30, 'h': 30, 'visible': [0, 0, 30, 30]})
                if self.move(serial, bag['serial'], x, y):
                    self.say(f"{self.name_of(serial)} -> {labels[bag['serial']]}")
                    return True
        self.dests[serial] = ('chest', 'needs your decision')
        self.tell(f'a GM {kind or "piece"} no set is missing ({self.name_of(serial)}): in "needs your decision"')
        return self.deliver(serial, self.dests[serial]) if self.site.reaches(
            self.w.here(), self.spot(castle_site.targets('needs your decision', SIDE)[0])) else False

    def scissors_back(self):
        if self.scissors and self.scissors[1] is None:  # his own pair: it stays in his pack
            self.scissors = None
        if self.scissors and not any(d[0] == 'cut' for s, d in self.dests.items() if s in self.carrying):
            s, chest, x, y = self.scissors
            self.move(s, chest, x, y)
            self.scissors = None
            self.say('the scissors back in the tools chest')

    def make_bag(self, chest, kind, first):
        """A new bag of this kind in the chest (an empty backpack from his pack), the item as its marker under it.
        Returns the bag's serial, or `first` when it became the marker and nothing else is waiting."""
        empty = next((i for i in self.look(self.pack) if i['serial'] in self.empties), None)
        if empty is not None:
            self.empties.remove(empty['serial'])
            self.state['empties'] = self.empties
            self.save_state(self.state)
        elif self.site.reaches(self.w.here(), self.spot(self.spare_chest())):
            empty = self.empty_backpack()  # beside the spare backpacks chest (at the depot): one straight from it
        if empty is None:
            self.tell(f'no empty backpack for a new "{kind}" bag')
            return None
        lay = Layout(self.seen.get(chest, []), AREA)
        bx, by = lay.bag_spot(empty['art'])
        self.move(empty['serial'], chest, bx, by)
        item = self.items[first]
        mx, my = lay.marker_spot((bx, by), empty['art'], item['art'])
        self.move(first, chest, mx, my)
        self.seen[chest] += [dict(empty, x=bx, y=by), dict(item, x=mx, y=my)]
        self.seen[empty['serial']] = []
        self.opened.add(empty['serial'])
        label = castle_site.new_bag_label(kind, chest, self.labels())
        self.save_label(empty['serial'], label)
        n = item.get('amount', 1)
        if n > 1 and I.stackable(item.get('graphic', '')):
            # the marker is a single one (the user, 2026-12-07: "a single marker gem"): the rest of the stack goes
            # into the bag (the part moved keeps the serial; the one left behind as the marker gets a new one)
            x, y = Layout([], BAG_AREA).spot(item.get('art') or {'w': 30, 'h': 30, 'visible': [0, 0, 30, 30]})
            self.move(first, empty['serial'], x, y, amount=n - 1)
            self.items[first] = dict(item, amount=n - 1, bag=empty['serial'])
            self.opened.discard(chest)
            self.look(chest)
            self.seen[empty['serial']] = [dict(self.items[first], x=x, y=y)]
        self.say(f'new bag "{kind}" in {self.labels().get(chest, chest)}; its marker: one '
                 f'{self.name_of(first) or item.get("type", "")}')
        return first

    # ---- loads ----
    def loads(self, bags):
        """The rest, carried in loads: each walks the line outward once."""
        for n in range(40):
            if not self.dests:
                break
            before = len(self.dests)
            load = self.load_up(bags)
            if load:
                self.walk_out(load)
            if self.carried_bags and self.dests:
                self.go(DEPOT, 'back to the dump chests')
                self.put_away_bags(self.carried_bags)
            if not load or len(self.dests) == before:  # nothing more he can do anything with: say what's left
                self.report['left where it was'] += [self.name_of(s) or s for s in self.dests]
                break
            if self.dests:
                self.go(DEPOT, 'back to the dump chests')
        self.put_away_bags(bags)

    def inside(self, bag):
        """The loot still to deliver that's in this bag (or the bags in it)."""
        return [x for x in self.dests if bag in self.holders(x)]

    def load_up(self, bags):
        """Into his pack: what's left, as much as he can carry. Whole loot bags where they fit (one move, and the
        bag's things come along without his client losing them), the farthest-bound first; a bag too heavy, piece
        by piece. Room is kept for the empty backpacks the load's new bags need. Never over his maximum: what would
        take him over goes back where it was (2026-11-26: the reagents took him to 415/390). Returns the serials of
        the things now carried."""
        st = self.b.status()
        room = st['weightMax'] - st['weight']

        def target(s):
            return self.resolve(s, self.dests[s])

        def far(s):
            r = target(s)
            if r is None:
                return 0
            stands = self.site.stands_for(self.spot(self.chest_of(r[0]) if not r[2] else r[0]))
            return max((self.far(x) for x in stands), default=0)

        def new_bag(s):
            r = target(s)
            return (r[0], r[2]) if r and r[2] else None
        new = {b for b in map(new_bag, [s for s in self.dests if self.carried(s)]) if b}
        room -= BAG_WEIGHT * 1.2 * max(0, len(new) - len(self.empties))

        def est(serials):
            # no margin: a bag that fits goes whole (the user, 2026-11-27: "each of those loot bags I had in clems
            # inventory just fine"); his real weight is read after every pick, and too much goes straight back
            return sum(I.weight(self.items[x]) for x in serials if x in self.items)

        # whole bags, the ones going farthest first; then single pieces from what's left
        whole, pieces = [], []
        outer = [b for b in bags if b != USER_LOOT_BAG and not self.carried(b) and self.inside(b)]
        for bag in sorted(outer, key=lambda b: max(far(x) for x in self.inside(b)), reverse=True):
            inner = self.inside(bag)
            more = {x for x in map(new_bag, inner) if x} - new
            w = est(inner) + BAG_WEIGHT * (1 + 1.2 * len(more)) + 1  # a stone for the server's rounding
            if w <= room:
                whole.append(bag)
                new |= more
                room -= w
        loose = [x for x in self.dests if not self.carried(x) and not any(h in whole for h in self.holders(x))]
        for x in sorted(loose, key=far, reverse=True):
            more = {new_bag(x)} - {None} - new
            w = est([x]) + BAG_WEIGHT * 1.2 * len(more) + 1
            if w <= room:
                pieces.append(x)
                new |= more
                room -= w
        for _ in range(max(0, len(new) - len(self.empties))):  # the empty backpacks first
            i = self.empty_backpack()
            if i is None:
                break
            self.move(i['serial'], self.pack)
            self.empties.append(i['serial'])
            self.state['empties'] = self.empties
            self.save_state(self.state)
        for bag in whole + pieces:
            self.known(bag)
            if self.move(bag, self.pack) is None:
                break
            st = self.b.status()
            if st['weight'] > st['weightMax']:  # heavier than it looked: back it goes, for the next load
                home = [h for h in self.holders(bag) if h != self.pack and not self.carried(h)]
                self.move(bag, home[-1] if home else castle_site.intake(SIDE)[0])
                break
            if bag in whole:
                self.carried_bags.append(bag)
            self.state.setdefault('carried', []).append(bag)
            self.save_state(self.state)
        return [x for x in self.dests if self.carried(x)]

    def empty_backpack(self):
        """An empty plain backpack from the spare backpacks chest (he's in reach of it), or None."""
        for i in self.look(self.spare_chest()):
            if i['graphic'] in I.BACKPACKS and i['serial'] not in self.taken and not self.look(i['serial']):
                self.taken.add(i['serial'])
                return i
        return None

    def carried(self, serial):
        """In his pack (or a bag in it): his client says it's held by him. Not known means not carried."""
        it = self.b.item(serial)
        return bool(it) and any('mobile' in c for c in it.get('insideOf', []))

    def spare_chest(self):
        return castle_site.targets('new backpacks', SIDE)[0]

    def walk_out(self, load):
        """Along the line outward, stopping where the load's chests are, nearest first; each stop delivers all it
        can reach."""
        self.carrying = {s for s in load if s in self.dests}
        stuck = set()  # tried at their stop and not delivered: reported, not tried again on this walk
        while True:
            pending = [s for s in self.carrying if s in self.dests and s not in stuck]
            spots = {}
            for s in pending:
                r = self.resolve(s, self.dests[s])
                if r is None:
                    self.report['NO ROOM'].append(self.name_of(s) or s)
                    self.dests.pop(s)
                    continue
                spots.setdefault(self.spot(self.chest_of(r[0]) if not r[2] else r[0]), []).append(s)
            if not spots:
                break
            stand, reached = min(self.stand_for(list(spots)), key=lambda c: self.far(c[0]))
            self.go(stand, reach=reached)
            for sp in reached:
                for s in spots[sp]:
                    if s in self.dests and self.deliver(s, self.dests[s]):
                        self.dests.pop(s)
                    elif s in self.dests and self.resolve(s, self.dests[s]) is not None and \
                            self.spot(self.chest_of(self.resolve(s, self.dests[s])[0])) == sp:
                        stuck.add(s)
                        self.report['could not put away'].append(self.name_of(s) or s)
            self.scissors_back()
        self.scissors_back()

    def return_empties(self):
        """The empty backpacks he took for new bags and didn't need: back in the spare backpacks chest."""
        left = [e for e in self.empties if self.carried(e) and not self.look(e)]
        if left:
            self.put_away_bags(left)
        self.empties = []
        self.state['empties'] = []
        self.save_state(self.state)

    def put_away_bags(self, bags):
        """The emptied loot bags (and the empty bags inside them) to the spare backpacks chest, beside the depot, or
        the barrel once it holds 125 (the user, 2026-11-18). The user's own loot bag goes back in his pack, emptied
        (the user, 2026-11-24: "that's my loot bag, leave it alone")."""
        self.go(DEPOT, 'to the spare backpacks', reach=[self.spot(self.spare_chest())] +
                [self.spot(c) for c in castle_site.intake(SIDE)])
        spare = self.spare_chest()
        self.look(spare)

        def away(b):
            if self.has_room(spare):
                self.move(b, spare, *Layout(self.seen[spare], AREA).spot({'w': 30, 'h': 30, 'visible': [0, 0, 30, 30]}))
                self.seen[spare].append({'serial': b})
            else:
                self.move(b, S.BARREL)
        for b in list(bags):
            if b in self.stowed:
                continue
            if not self.carried(b):
                self.known(b)
            inner = [i for i in self.look(b) if I.kind(i) == 'container']
            for i in inner:
                if not self.look(i['serial']):
                    away(i['serial'])
            if b == USER_LOOT_BAG:
                if not self.carried(b):
                    self.move(b, self.pack)
                continue
            if self.look(b):
                self.report['bags still holding things'].append(b)
                continue
            away(b)
            self.stowed.add(b)
            if b in self.carried_bags:
                self.carried_bags.remove(b)


STATE = os.path.expanduser('~/claude/uo-agent-work/castle/trip-state.json')
LOGS = os.path.expanduser('~/claude/uo-agent-work/castle')


def show(report):
    """The report for the session to pass on (it leads with anything the user must hear)."""
    lines = []
    for k in ('STOPPED', 'tell the user', 'NO ROOM', 'could not put away', 'left where it was',
              'bags still holding things', 'needs your decision'):
        if report.get(k):
            lines.append(f"{k.upper()}: " + '; '.join(map(str, report[k])))
    for k, v in report.items():
        if k == 'reagent top-up':
            lines.append('REAGENT TOP-UP (entrance chest, and the backup chest left):')
            lines.append(f"  {'reagent':15} {'before':>6} {'backup':>6} {'main':>6} {'now':>6} {'short':>6} {'backup left':>12}")
            for r in v:
                lines.append(f"  {r['reagent']:15} {r['before']:6} {r['from backup']:6} {r['from main']:6} {r['now']:6} "
                             f"{r['short']:6} {r['backup left']:12}")
        elif k not in ('STOPPED', 'tell the user'):
            lines.append(f'{k}: {len(v)}' + (': ' + '; '.join(map(str, v)) if k in ('trash', 'chest', 'ID wand',
                                                                                    'in his pack for the tools room (tools_room.py put)') else ''))
    return '\n'.join(lines)


def main():
    import time
    import uo
    import layout as layout_mod
    args = sys.argv[1:]
    sort, topup = '--sort' in args or not args, '--topup' in args
    info = uo.find_bridge('Clem')
    st = uo.call(info, 'GET', '/status')
    if st.get('takenOver') or st.get('halted'):
        sys.exit(f"Clem isn't ours to drive: {st.get('takenOver') or st.get('halted')} (the user hands him back: "
                 "uo --char Clem handback)")
    import castle
    if not castle.inside((st['x'], st['y'])):
        sys.exit(f"Clem isn't inside the castle ({st['x']},{st['y']}): castle.py in first")
    # Razor's clicks are handled by the Bridge (not razor.install, which sends a move again after a click mid-move)
    import castle_move
    castle_move.info, castle_move.say = info, print
    log = open(os.path.join(LOGS, time.strftime('trip-%Y%m%d-%H%M.log')), 'a', encoding='utf-8')

    def say(text):
        line = time.strftime('%H:%M:%S ') + text
        print(line, flush=True)
        log.write(line + '\n')
        log.flush()
    try:
        state = json.load(open(STATE, encoding='utf-8'))
    except (OSError, ValueError):
        state = {}

    def save_state(st):
        with open(STATE, 'w', encoding='utf-8') as fh:
            json.dump(st, fh)
    from sorter.bridge import Bridge
    b = Bridge(lambda m, e, **p: uo.call(info, m, e, **p), labels=uo.load_labels, say=say,
               razor=castle_move.razor_opened)
    layout = json.load(open(os.path.join(TOOLS, 'layout.json'), encoding='utf-8'))
    trip = Trip(b, say=say, save_label=uo.save_label, names=uo.load_names,
                estimates={s: e.get('items', 0) for s, e in layout.items()}, state=state, save_state=save_state,
                record_chest=layout_mod.record)
    try:
        report = trip.run(sort=sort, topup=topup)
    except Stop as e:
        say(f'STOPPED: {e}')
        say(show(trip.report))
        sys.exit(1)
    say('TRIP DONE')
    say(show(report))


if __name__ == '__main__':
    main()
