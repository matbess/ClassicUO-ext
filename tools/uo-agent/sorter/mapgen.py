#!/usr/bin/env python3
"""Make sorter/castle_map.json: the castle's floor plan from the game's own data, and its furniture.

  python3 -I sorter/mapgen.py [SEEN.json]

The walls, floors, doors and stairs come from the castle multi (0x7E in multi.mul, 31 x 32 tiles), centred at
935,2336: its doors fall exactly on the real central door (935,2341) and front door (935,2351), its floors at z 6
(ground) and z 26 (upper). A tile is walkable on a floor if a floor piece is there and nothing impassable stands
between that floor and 16 above it (tiledata's flags). Nothing here is sent to the game; the tests read only the
JSON this writes, so they don't need the game files.

The furniture (what blocks a tile, from tiledata's impassable flag) comes from everything Clem's client had seen in
the castle (SEEN, default ~/claude/uo-agent-work/castle/seen.json, recorded 2026-11-18 to 11-21), corrected for what has
moved since (the user's two tables, now across the corridor at 943,2323 and 943,2324, CASTLE.md "The tables"), and
every chest in castle/chests.json.
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
import uomap  # noqa: E402

CASTLE_MULTI = 0x7E
CENTRE = (935, 2336)
FLOORS = {'ground': 6, 'upper': 26}
ORIGIN, SIZE = (920, 2320), (31, 34)  # x 920-950, y 2320-2353
OUT = os.path.join(HERE, 'castle_map.json')
SEEN = os.path.expanduser('~/claude/uo-agent-work/castle/seen.json')
# the tiles the user and Clem really stood on (the user's walks, 2026-11-18 and 2026-11-19 20:28-20:33): kept with the
# map, and the tests check every one is walkable on it
WALKS = [os.path.expanduser('~/claude/uo-agent-work/castle/route.jsonl'),
         os.path.expanduser('~/claude/uo-agent-work/castle/rec2/walk.jsonl')]
# what has moved since the snapshot (serial -> x, y): the user's tables (2026-11-20, CASTLE.md "The tables")
MOVED = {'0x405E7C85': (943, 2323), '0x408793A4': (943, 2324)}


def components(data):
    idx = open(os.path.join(data, 'multi.idx'), 'rb').read()
    lookup, length, _ = struct.unpack_from('<iii', idx, CASTLE_MULTI * 12)
    with open(os.path.join(data, 'multi.mul'), 'rb') as fh:
        fh.seek(lookup)
        raw = fh.read(length)
    return [struct.unpack_from('<Hhhh', raw, i) for i in range(0, length, 12)]


def main():
    m = uomap.Map()
    parts = components(m.data)
    cells = {}
    for tile, dx, dy, z in parts:
        cells.setdefault((CENTRE[0] + dx, CENTRE[1] + dy), []).append((tile, z))

    def kind(x, y, fz):
        here = cells.get((x, y), [])
        blocking = [(t, z) for t, z in here if m.impassable_static(t) and z + m.static_heights[t] > fz and z < fz + 16]
        if any('door' in m.static_name(t) for t, _ in blocking):
            return 'D'
        if blocking:
            return '#'
        stairs = [t for t, z in here if 'stair' in m.static_name(t) and fz - 20 < z + m.static_heights[t] <= fz + 18]
        if stairs:
            return 's'
        floor = [t for t, z in here if not m.impassable_static(t) and m.static_flags[t] & 0x200 and z == fz]
        return '.' if floor else ' '

    grid = {name: [''.join(kind(x, y, fz) for x in range(ORIGIN[0], ORIGIN[0] + SIZE[0]))
                   for y in range(ORIGIN[1], ORIGIN[1] + SIZE[1])] for name, fz in FLOORS.items()}

    seen = json.load(open(sys.argv[1] if len(sys.argv) > 1 else SEEN))
    chests = json.load(open(os.path.join(TOOLS, 'castle', 'chests.json')))
    x1, y1 = ORIGIN
    x2, y2 = x1 + SIZE[0] - 1, y1 + SIZE[1] - 1
    furniture = []
    for s, i in sorted(seen.items()):
        if not (x1 <= i['x'] <= x2 and y1 <= i['y'] <= y2) or s in chests:
            continue
        g = int(i['graphic'], 16)
        x, y = MOVED.get(s, (i['x'], i['y']))
        furniture.append({'serial': s, 'type': i['type'], 'graphic': i['graphic'], 'x': x, 'y': y, 'z': i['z'],
                          'blocks': m.impassable_static(g), 'height': m.static_heights[g]})
    for s, c in sorted(chests.items()):
        furniture.append({'serial': s, 'type': 'wooden chest', 'graphic': '0x0E43', 'x': c['x'], 'y': c['y'],
                          'z': c['z'], 'blocks': True, 'height': 4})
    walked = set()
    for path in WALKS:
        for line in open(path, encoding='utf-8'):
            p = json.loads(line)
            if x1 <= p['x'] <= x2 and y1 <= p['y'] <= y2:
                walked.add((p['x'], p['y'], p['z']))
    out = {'about': __doc__.split('\n')[0], 'origin': list(ORIGIN), 'size': list(SIZE), 'floors': FLOORS,
           'legend': {'.': 'floor', '#': 'wall or blocked', 'D': 'door', 's': 'stairs', ' ': 'no floor'},
           'grid': grid, 'furniture': furniture,
           'walked': sorted(walked)}
    with open(OUT, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, indent=0)
        fh.write('\n')
    print(f'{OUT}: {len(furniture)} pieces of furniture')
    for name in FLOORS:
        print(name)
        for y, row in zip(range(y1, y2 + 1), grid[name]):
            print(y, row)


if __name__ == '__main__':
    main()
