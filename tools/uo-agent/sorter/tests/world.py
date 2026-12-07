"""The test castle as it stood on 2026-11-27, from the fixtures: the furniture, every castle chest with what the last
count found in it, the user's table locked down across the corridor, Clem parked in the great hall, and tonight's
loot in the east dump chests."""
import json
import os
import random

import castle_plan
from sorter import items as I
from sorter import site as S
from sorter.fake import FakeCastle, jsonc

HERE = os.path.dirname(os.path.realpath(__file__))
FIX = os.path.join(HERE, 'fixtures')
TOOLS = os.path.dirname(os.path.dirname(HERE))
PLAN = castle_plan.plan()
RULES = jsonc(open(os.path.join(TOOLS, 'rules', 'rules-Clem.json'), encoding='utf-8').read())

TRAPPED = ['0x408558A0', '0x4085588D', '0x4085589F']  # the user's trapped pouches in Clem's pack
HATCHET = '0x4084BB01'                                # his own hatchet
LOOT_BAG = '0x409167C6'                               # the user's loot bag, kept in his pack
HOTBAG = '0x407660FB'                                 # his casting reagents
SPARES = '0x4049D6B8'                                 # the spare ID wands pouch in the supplies chest
WAND = '0x4086096C'                                   # the ID wand in his hand, 8 charges left on 2026-11-27
REPAIR_BAGS = {'0x409397CC': (946, 2323), '0x4098F2E3': (947, 2323)}
SCISSORS = '0x40FFFF01'                               # the pair in the tools chest (his own: CLEM_OWN)
OWN = {'0x407F88AF': ('0x0EFA', 'spellbook', 3), '0x40942F08': ('0x0EFA', 'spellbook', 3),
       '0x4093E519': ('0x0F52', 'dagger', 1), '0x4093E542': ('0x0E9D', 'tambourine', 2),
       '0x409680F6': ('0x170B', 'boots', 3)}
CHEST_NAMES = {s: e['what'] for s, e in PLAN.items()}


def by_name(name):
    """A graphic for an item the count only knows by name (the vault inventory's loose piles have graphics)."""
    return None


def stuff(castle, entry, parent, rng):
    """One item from the fixtures into a container in the test castle (and what's inside it)."""
    gr = entry.get('graphic') or '0x0E75'
    if entry.get('amount', 1) > 1 and not I.stackable(gr) and not entry.get('serial'):
        # the count adds up things that don't pile ("smith's hammer" x32): as many items as it says
        for _ in range(entry['amount']):
            stuff(castle, dict(entry, amount=1), parent, rng)
        return None
    it = {'graphic': gr, 'type': entry.get('type') or entry.get('name', ''), 'amount': entry.get('amount', 1),
          'hue': entry.get('hue', 0), 'art': entry.get('art'),
          'weight': I.unit_weight(gr) * rng.uniform(0.9, 1.15),  # the estimates are never exact
          'stackable': I.stackable(gr),
          'x': entry.get('x', 44), 'y': entry.get('y', 65)}
    for k in ('name', 'true_name'):
        if entry.get(k):
            it[k] = entry[k]
    m = __import__('re').search(r'\((\d+) charges?\)', entry.get('true_name') or entry.get('name') or '')
    if m:
        it['charges'] = int(m.group(1))
        it['true_name'] = it.get('true_name') or entry.get('name')
    s = castle.add(it, parent=parent, serial=entry.get('serial'))
    for c in entry.get('items', []):
        stuff(castle, c, s, rng)
    return s


def build(loot=True, seed=7, loot_bag_contents=None, dump=None):
    """The castle, Clem in the great hall. loot: tonight's ten loot bags across the three east dump chests."""
    rng = random.Random(seed)
    castle = FakeCastle(rules=RULES)
    castle.labels = {}
    # furniture and chests
    for f in castle.site.data['furniture']:
        s = f['serial']
        if s == '0x407EECC7':  # the old barrel in the snapshot; the one there now is castle_site.BARREL
            s = S.BARREL
        e = PLAN.get(s)
        castle.add({'graphic': f['graphic'], 'type': f['type'], 'x': f['x'], 'y': f['y'], 'z': f['z'],
                    'container': f['type'] in ('wooden chest', 'barrel') or s == S.BARREL,
                    'locked': f['type'] in ('wooden chest', 'table'), 'secure': bool(e and e['secure']),
                    'weight': 0}, serial=s)
        castle.items[s]['blocks'] = f['blocks']
        if e:
            castle.labels[s] = f"castle: {e['what']} ({e['place']}, {e['row']})" + (' [secure]' if e['secure'] else '')
    castle.labels[S.BARREL] = 'castle: trash barrel'
    for s, (x, y) in REPAIR_BAGS.items():
        castle.add({'graphic': '0x0E75', 'type': 'backpack', 'x': x, 'y': y, 'z': 6, 'hue': 33}, serial=s)
        castle.add({'graphic': '0x1415', 'type': 'platemail', 'weight': 10}, parent=s)
    # what's in the chests
    contents = json.load(open(os.path.join(FIX, 'castle.json'), encoding='utf-8'))
    for chest, c in contents.items():
        if chest not in castle.items:
            continue
        for b in c['bags']:
            bag = stuff(castle, {'graphic': '0x0E75', 'type': 'backpack', 'serial': b['serial'],
                                 'items': b['items']}, chest, rng)
            title = f"{PLAN[chest]['what']}, {PLAN[chest]['place']}" if chest in PLAN else c['name']
            castle.labels[bag] = b['label'] or f"bag: {b['kind']} ({title} chest)"
            if b.get('marker'):
                stuff(castle, b['marker'], chest, rng)
        for i in c['loose']:
            stuff(castle, i, chest, rng)
    # the scissors Clem borrows (sortbatch: "the scissors borrowed from the tools chest")
    tools = next(x for x, e in PLAN.items() if e['what'] == 'tools')
    castle.add({'graphic': '0x0F9F', 'type': 'scissors', 'weight': 1, 'x': 90, 'y': 140}, parent=tools,
               serial=SCISSORS)
    # Clem: his pack as it was (2026-11-28: 25 items, 64 stones), the ID wand in his hand
    pack = castle.me['pack']
    castle.me['gear'] = 18
    for s in TRAPPED:
        castle.add({'graphic': '0x0E79', 'type': 'pouch', 'weight': 1}, parent=pack, serial=s)
        castle.trapped.add(s)
    castle.add({'graphic': '0x0F43', 'type': 'hatchet', 'weight': 4, 'name': 'a hatchet'}, parent=pack, serial=HATCHET)
    hot = castle.add({'graphic': '0x0E76', 'type': 'bag', 'hue': 33, 'weight': 1}, parent=pack, serial=HOTBAG)
    for gr in I.REAGENTS:
        castle.add({'graphic': gr, 'type': I.REAGENTS[gr], 'amount': 40, 'weight': 0.1, 'stackable': True}, parent=hot)
    # his own things (site.CLEM_OWN, 2026-12-07), the scissors aside: the tools chest pair gets borrowed here
    for s, (gr, t, w) in OWN.items():
        castle.add({'graphic': gr, 'type': t, 'weight': w, 'hue': 1121 if t == 'runebook' else 0}, parent=pack,
                   serial=s)
    bags = json.load(open(os.path.join(FIX, 'loot-2026-11-27.json'), encoding='utf-8')) if loot else []
    if dump is not None:
        bags = [b for b in bags if b['serial'] in dump]
    if LOOT_BAG not in {b['serial'] for b in bags}:  # on 2026-11-27 it came in full, through a dump chest
        castle.add({'graphic': '0x0E75', 'type': 'backpack', 'weight': 3}, parent=pack, serial=LOOT_BAG)
        castle.known.add(LOOT_BAG)
    castle.known.add(hot)
    for entry in loot_bag_contents or []:
        stuff(castle, entry, LOOT_BAG, rng)
    wand = castle.add({'graphic': '0x0DF2', 'type': 'wand', 'weight': 1, 'charges': 8,
                       'true_name': 'wand of identification (8 charges)', 'name': 'wand of identification (8 charges)'},
                      parent=castle.me['serial'], serial=WAND)
    castle.me['hands'] = wand
    # tonight's loot, across the three east dump chests
    intake = sorted(s for s, e in PLAN.items() if e['what'] == 'intake (east)')
    if loot:
        for k, b in enumerate(bags):
            stuff(castle, dict(b, graphic='0x0E75', type='backpack'), intake[k % len(intake)], rng)
    castle.intake = intake
    return castle
