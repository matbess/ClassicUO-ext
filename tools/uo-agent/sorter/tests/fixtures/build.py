#!/usr/bin/env python3
"""Make the test castle's fixtures from what the live tools recorded (run by hand; the tests only read the JSON).

  python3 -I sorter/tests/fixtures/build.py

- sorter/weights.json (the sorter's own, live too): each graphic's weight in stones from tiledata.mul (1 when not listed), with the server's own for piles: reagents and
  gems a tenth of a stone each, gold a fiftieth. Checked against the loot bags' single-click weights of 2026-11-27
  (batches 34-43): within a few stones of every one.
- sorter/stackable.json: the graphics that pile up (tiledata's flag).
- castle.json: what every castle chest held at the last count (vault/inventory.json, 2026-11-27), with the bags'
  serials and labels from layout.json and labels.json.
- loot-2026-11-27.json: the loot of batches 34-43 (2026-11-27 00:51-01:27, ~/claude/uo-agent-work/batchN/inv.json):
  every bag and what was in it, each item's name before and after the ID wand (batchN.id.out, names.json).
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, TOOLS)
import uomap  # noqa: E402

WORK = os.path.expanduser('~/claude/uo-agent-work')
REAGENTS = {0x0F7A, 0x0F7B, 0x0F84, 0x0F85, 0x0F86, 0x0F88, 0x0F8C, 0x0F8D}
GEMS = range(0x0F0F, 0x0F31)
GOLD = {0x0EED, 0x0EEE, 0x0EEF}
CONTAINER_TYPES = ('backpack', 'bag', 'pouch')


def weights():
    m = uomap.Map()
    raw = open(os.path.join(m.data, 'tiledata.mul'), 'rb').read()
    pos = 512 * (4 + 32 * 26)
    out = []
    while pos + 4 + 32 * 37 <= len(raw):
        pos += 4
        for _ in range(32):
            out.append(raw[pos + 4])
            pos += 37
    w = {}
    for g, v in enumerate(out):
        if g in REAGENTS or g in GEMS:
            v = 0.1
        elif g in GOLD:
            v = 0.02
        elif v in (0, 255):  # walls and the like: never moved
            continue
        if v != 1:
            w[f'0x{g:04X}'] = v
    return w


def stackable():
    """The graphics tiledata marks as piling up (its 0x800 flag): reagents, food, ingots, scrolls ... not gear, potions
    or tools."""
    m = uomap.Map()
    return sorted(f'0x{g:04X}' for g, f in enumerate(m.static_flags) if f & 0x800 and g < 0x4000)


def castle():
    inv = json.load(open(os.path.join(TOOLS, 'vault', 'inventory.json')))['castle']
    layout = json.load(open(os.path.join(TOOLS, 'layout.json')))
    labels = json.load(open(os.path.join(TOOLS, 'labels.json')))
    out = {}
    for c in inv:
        lay = layout.get(c['serial'], {})
        bags = []
        for b in c.get('bags', []):
            serial = next((x['serial'] for x in lay.get('bags', []) if x.get('kind') == b['name']), None)
            serial = serial or next((s for s, t in labels.items() if t.startswith(f"bag: {b['name']} (")
                                     and c['name'].split(',')[0] in t), None)
            bags.append({'serial': serial, 'kind': b['name'], 'label': labels.get(serial) if serial else None,
                         'marker': b.get('marker'), 'items': b.get('items', [])})
        out[c['serial']] = {'name': c['name'], 'bags': bags, 'loose': c.get('loose', [])}
    return out


def loot():
    names = json.load(open(os.path.join(TOOLS, 'names.json')))
    bags, seen = [], set()
    for n in range(34, 44):
        d = os.path.join(WORK, f'batch{n}')
        if not os.path.exists(os.path.join(d, 'inv.json')):
            continue
        inv = json.load(open(os.path.join(d, 'inv.json')))
        top = json.load(open(os.path.join(d, 'loot.json')))
        identified = {}
        for line in open(os.path.join(WORK, f'batch{n}.id.out')) if os.path.exists(os.path.join(WORK, f'batch{n}.id.out')) else []:
            m = re.match(r'\S+ (0x[0-9A-F]+)\s+(.*)$', line.strip())
            if m and not m.group(2).endswith('no charge needed') and not m.group(2).startswith('('):
                identified[m.group(1)] = m.group(2)
        gear = set(open(os.path.join(d, 'targets.txt')).read().split())
        stones = {}
        for line in open(os.path.join(WORK, f'batch{n}.look.out')):
            m = re.search(r'(0x[0-9A-F]+) \w+ \((\d+) stones\)', line)
            if m:
                stones[m.group(1)] = int(m.group(2))
        outer = [b for b in top if inv.get(b, {}).get('bag') not in top]

        def item(i):
            s = i['serial']
            out = {k: i[k] for k in ('serial', 'graphic', 'hue', 'type', 'art') if k in i}
            out['amount'] = i.get('amount', 1)
            if s in identified:
                out['true_name'] = identified[s]
                out['name'] = 'a magic ' + i['type']
            elif s in gear and names.get(s):
                out['name'] = names[s].split(' / ')[0]
            if i['type'] in CONTAINER_TYPES:
                out['items'] = [item(c) for c in inv.values() if c['bag'] == s]
            return out
        for b in outer:
            if b in seen:
                continue
            seen.add(b)
            bags.append({'batch': n, 'serial': b, 'type': 'backpack', 'stones': stones.get(b),
                         'items': [item(c) for c in inv.values() if c['bag'] == b]})
    return bags


def main():
    sorter = os.path.dirname(os.path.dirname(HERE))
    for path, data in ((os.path.join(sorter, 'weights.json'), weights()),
                       (os.path.join(sorter, 'stackable.json'), stackable()), (os.path.join(HERE, 'castle.json'), castle()),
                       (os.path.join(HERE, 'loot-2026-11-27.json'), loot())):
        name = os.path.basename(path)
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump(data, fh, indent=0, sort_keys=True)
            fh.write('\n')
        print(name, len(data))


if __name__ == '__main__':
    main()
