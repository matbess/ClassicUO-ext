#!/usr/bin/env python3
"""The vault's inventory for the shared page (the user, 2026-11-10): every chest on the wall with its bags (and the
marker under each), what lies loose in it and what's in the bags, plus the potion crates and the backpacks crate.
Not the smelting crates or the trash barrel (the user). Opens every container, as the client's copy can be stale or
empty after a restart; --known reads only what the client already knows and sends nothing.

  inventory.py --asked [--known] [--all] [--only SERIAL,SERIAL] [--out PATH]

Only when the user asks for it (the user, 2026-11-20: "Change the scripts so that you don't do a full recount and
update the vault page unless I explicitly ask"): it refuses to run without --asked, and nothing runs it on its own.
Also after a change to the layout, for the chests it touched (the user, 2026-11-21: "update the page when you change
the layout"): --asked --only those chests.

In the castle (he's inside it), the castle's chests instead (castle_site.py: east and west storage, the forge, the
user's vault behind their table and the intake chests; never the friend's): every one with something in it at the
last count (layout.json), and every one never counted; --all opens every one. The tower's part of the page stays as
it was last counted, and the other way round.

Writes PATH (default vault/inventory.json here) and, by default, the same data into the page "The Vault"
(vault/index.html), which is then published on its own (skill uo-sort, step 6). Also refreshes layout.json for every
chest it opens.
"""
import importlib.util
import json
import os
import re
import sys
import time

here = os.path.dirname(os.path.realpath(__file__))
for module in ('uo', 'look', 'layout', 'survey'):
    spec = importlib.util.spec_from_file_location(module, os.path.join(here, module + '.py'))
    globals()[module] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(globals()[module])
sys.path.insert(0, here)
import castle_site  # noqa: E402

OUT = os.path.join(here, 'vault', 'inventory.json')  # the data, kept in git
PAGE = os.path.join(here, 'vault', 'index.html')  # the page; the data is written into it (window.VAULT)
ROWS = ('top', '2nd from top', '3rd from top', 'bottom')
# what a jeweler pays for one gem, in gold. The page shows each pile's worth and what all the gems sell for, marker
# included (the user, 2026-11-11). Each recount takes the latest price Clem was quoted for each gem (VISITS, written
# by gems.py on every jeweler visit); these are the fallback (GEMS.md, "Prices", 2026-11-09). Keyed by graphic.
GEM_PRICES = {'0x0F26': 120, '0x0F21': 75, '0x0F19': 60, '0x0F10': 60, '0x0F16': 60, '0x0F13': 45, '0x0F2D': 45,
              '0x0F15': 30, '0x0F25': 30}
GEM_NAMES = {'diamond': '0x0F26', 'star sapphire': '0x0F21', 'sapphire': '0x0F19', 'emerald': '0x0F10',
             'amethyst': '0x0F16', 'ruby': '0x0F13', 'tourmaline': '0x0F2D', 'citrine': '0x0F15',
             'piece of amber': '0x0F25'}  # as gems.py logs them
VISITS = os.path.expanduser('~/claude/uo-agent-work/gems/visits.jsonl')


def gem_prices():
    """GEM_PRICES with the latest price a jeweler quoted Clem for each gem, and when each was quoted."""
    prices, when = dict(GEM_PRICES), {}
    try:
        with open(VISITS, encoding='utf-8') as fh:
            for line in fh:
                try:
                    visit = json.loads(line)
                except ValueError:
                    continue
                for gem, price in (visit.get('prices') or {}).items():
                    if gem in GEM_NAMES and isinstance(price, int) and price > 0:
                        prices[GEM_NAMES[gem]], when[GEM_NAMES[gem]] = price, visit.get('time', '')
    except OSError:
        pass
    return prices, when
# spell scrolls 0x1F2D-0x1F6C, 8 to a circle (the tiledata names are cut short: "Greater Heal Scrol")
SPELLS = ['Reactive Armor', 'Clumsy', 'Create Food', 'Feeblemind', 'Heal', 'Magic Arrow', 'Night Sight', 'Weaken',
          'Agility', 'Cunning', 'Cure', 'Harm', 'Magic Trap', 'Magic Untrap', 'Protection', 'Strength',
          'Bless', 'Fireball', 'Magic Lock', 'Poison', 'Telekinesis', 'Teleport', 'Unlock', 'Wall of Stone',
          'Arch Cure', 'Arch Protection', 'Curse', 'Fire Field', 'Greater Heal', 'Lightning', 'Mana Drain', 'Recall',
          'Blade Spirits', 'Dispel Field', 'Incognito', 'Magic Reflection', 'Mind Blast', 'Paralyze', 'Poison Field',
          'Summon Creature',
          'Dispel', 'Energy Bolt', 'Explosion', 'Invisibility', 'Mark', 'Mass Curse', 'Paralyze Field', 'Reveal',
          'Chain Lightning', 'Energy Field', 'Flamestrike', 'Gate Travel', 'Mana Vampire', 'Mass Dispel',
          'Meteor Swarm', 'Polymorph',
          'Earthquake', 'Energy Vortex', 'Resurrection', 'Summon Air Elemental', 'Summon Daemon',
          'Summon Earth Elemental', 'Summon Fire Elemental', 'Summon Water Elemental']


def say(text):
    print(time.strftime('%H:%M:%S'), text, flush=True)


def display(item, names):
    """What the page calls an item: the spell for a scroll, the server's name for identified gear, else its type."""
    g = int(item['graphic'], 16)
    if 0x1F2D <= g <= 0x1F6C:
        return f'{SPELLS[g - 0x1F2D]} scroll'
    if 'book' in item.get('type', '') and names.get(item.get('serial', '')):
        # a runebook or spellbook by its name ("Tailors / runebook" -> "Tailors runebook")
        parts = [p.strip() for p in names[item['serial']].split(' / ')]
        return ' '.join(parts[:2]) if len(parts) > 1 and parts[0] not in ('runebook', 'spellbook') else parts[-1]
    if item.get('amount', 1) > 1 or layout.is_bag(item):
        return ' '.join(item.get('type', '?').split())
    name = (names.get(item.get('serial', '')) or '').split(' / ')[0].strip()
    name = re.sub(r'^(an?|the) ', '', name, flags=re.I)
    return name or ' '.join(item.get('type', '?').split())


def entries(items, names):
    """Items merged by what they're called: [{name, amount, graphic}], biggest piles first, then by name."""
    merged = {}
    for i in items:
        n = display(i, names)
        e = merged.setdefault(n, {'name': n, 'amount': 0, 'graphic': i['graphic']})
        e['amount'] += i.get('amount', 1)
        if i['graphic'] in PRICES:
            e['each'] = PRICES[i['graphic']]  # gold a jeweler pays for one
    return sorted(merged.values(), key=lambda e: (-e['amount'] if e['amount'] > 1 else 0, e['name'].lower()))


PRICES, PRICED = gem_prices()


def main():
    if '--asked' not in sys.argv and '--known' not in sys.argv:
        sys.exit('inventory.py counts and rewrites The Vault page only when the user asks for it: '
                 'run it with --asked then (--known, which sends nothing, needs no asking)')
    known = '--known' in sys.argv
    out = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else OUT
    info = uo.find_bridge(None)
    labels, names = uo.load_labels(), uo.load_names()
    try:
        before = json.load(open(out, encoding='utf-8'))
    except (OSError, ValueError):
        before = {}
    mover = castle_site.install(uo, info, say)
    if mover:  # look.py loads its own uo: its walks go the castle's way too
        look.uo.walk_near = mover.walk_near
    if mover:
        try:
            castle = castle_chests(info, labels, names, known, '--all' in sys.argv)
        finally:
            if not known:  # --known sends nothing, not even a walk
                try:
                    mover.leave_to((933, 2336))  # out past the tables, locked as he passes, to the great hall's middle
                except uo.BridgeError as e:  # the count is kept all the same (2026-11-21 18:01: the user took him over
                    say(f'leaving: {e}')     # as he left, and the count was lost)
        data = dict(before, castle=castle, castle_updated=time.strftime('%Y-%m-%dT%H:%M:%S%z'),
                    gem_prices_from=max(PRICED.values(), default=''))
        data.setdefault('wall', [])
        data.setdefault('crates', [])
        data.setdefault('updated', '')
        save(out, data)
        return

    def contents(serial):
        if known:
            return uo.call(info, 'GET', '/contents', serial=serial)['items']
        return look.open_once(info, serial)

    def inside(bag, depth=0):
        """A bag's items, with any container in it opened too (a pouch in a bag)."""
        items = contents(bag)
        out = []
        for i in items:
            if layout.is_bag(i) and depth < 2:
                out.append({'name': labels.get(i['serial'], display(i, names)), 'amount': 1, 'graphic': i['graphic'],
                            'items': entries(inside(i['serial'], depth + 1), names)})
        return out + entries([i for i in items if not layout.is_bag(i)], names)

    chests = [s for s, t in labels.items() if t.startswith('chest: ')]
    spots = {s: uo.on_floor(info, s) for s in chests}
    missing = [labels[s] for s, spot in spots.items() if not spot]
    if missing:
        sys.exit('not in sight: ' + ', '.join(missing))
    place = survey.place(spots)
    wall = []
    for serial in sorted(chests, key=lambda s: (place[s][0], place[s][1])):
        items = contents(serial)
        layout.record(serial, items)
        pairs, loose = layout.pair(items, unmarked={s for s, t in labels.items() if not t.startswith('bag: ')})
        bags = []
        for bag, marker in pairs:
            text = labels.get(bag['serial'], '')
            bags.append({
                'name': text[5:].split(' (')[0] if text.startswith('bag: ') else (text or display(bag, names)),
                'marker': entries([marker], names)[0] if marker else None,
                'items': inside(bag['serial']),
            })
        bags.sort(key=lambda b: [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', b['name'].lower())])
        column, row, _ = place[serial]
        wall.append({'name': labels[serial][7:].split(' (')[0], 'col': column, 'row': ROWS[row],
                     'bags': bags, 'loose': entries(loose, names)})
        say(f"{labels[serial]}: {len(bags)} bags, {len(loose)} loose")

    crates = []
    for serial, text in sorted(labels.items(), key=lambda p: p[1]):
        if text.startswith('potions: ') or text == 'new backpacks':
            items = contents(serial)
            crates.append({'name': text, 'items': entries(items, names)})
            say(f'{text}: {len(items)}')

    data = dict(before, updated=time.strftime('%Y-%m-%dT%H:%M:%S%z'), wall=wall, crates=crates,
                gem_prices_from=max(PRICED.values(), default=''))
    save(out, data)


def save(out, data):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    write(out, json.dumps(data, indent=1))
    if out == OUT:
        embed(data)
    say(f'INVENTORY DONE: {out}' + (f' and {PAGE}' if out == OUT else ''))


def bag_entries(items, labels, names, contents):
    """A chest's bags (each with its marker and what's in it) and what lies loose, as the page shows them."""
    def inside(bag, depth=0):
        found = contents(bag)
        out = []
        # books (runebooks, spellbooks) open a gump, not a container: listed as they are (2026-11-20, the user's own
        # chests from the tower hold runebooks)
        found = [i for i in found if i.get('serial')]
        for i in found:
            if layout.is_bag(i) and depth < 2 and 'book' not in i.get('type', ''):
                out.append({'name': labels.get(i['serial'], display(i, names)), 'amount': 1, 'graphic': i['graphic'],
                            'items': entries(inside(i['serial'], depth + 1), names)})
        return out + entries([i for i in found if not layout.is_bag(i) or 'book' in i.get('type', '')], names)

    pairs, loose = layout.pair(items, unmarked={s for s, t in labels.items() if not t.startswith('bag: ')})
    bags = []
    for bag, marker in pairs:
        text = labels.get(bag['serial'], '')
        bags.append({
            'name': text[5:].split(' (')[0] if text.startswith('bag: ') else (text or display(bag, names)),
            'marker': entries([marker], names)[0] if marker else None,
            'items': inside(bag['serial']),
        })
    bags.sort(key=lambda b: [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', b['name'].lower())])
    return bags, entries(loose, names)


# the west wall waits until it's in use (the user, 2026-11-19: "For now we'll do just the east and southeast and forge")
CASTLE_ORDER = {'east': 0, 'forge': 1, 'vault': 2}


def castle_chests(info, labels, names, known, every):
    """Every castle chest on the user's side, counted: opened when it held something last time (layout.json), was
    never counted, or --all; an empty one is taken as still empty."""
    recorded = layout.load()

    def contents(serial):
        if known:
            return uo.call(info, 'GET', '/contents', serial=serial)['items']
        try:
            if serial not in plan:  # a bag: opened straight, so a bag that never answers isn't waited on as a save
                uo.walk_near(info, serial)
                opened = uo.call(info, 'POST', '/open', serial=serial)
                if 'contents' not in opened:  # 2026-12-26: a bag in the best armour chest came back without them
                    say(f'{serial} opened without its contents ({opened}); counted as unopened')
                    return []
                items = opened['contents']['items']
                uo.call(info, 'POST', '/close', serial=serial)
                return items
            return look.open_once(info, serial)
        except uo.BridgeError as e:
            # some bags inside bags in the user's own chests never answer an open (2026-11-20): counted as unopened
            if e.code == 423 and 'no answer when opening' in e.message and serial not in plan:
                uo.call(info, 'POST', '/resume')
                say(f'{serial} never opened; counted as unopened')
                return []
            raise

    out = []
    plan = castle_site.PLAN
    force = set(sys.argv[sys.argv.index('--open') + 1].split(',')) if '--open' in sys.argv else set()
    # by wall, then along it, so the walks go one way
    only = set(sys.argv[sys.argv.index('--only') + 1].split(',')) if '--only' in sys.argv else None
    kept = {c['serial']: c for c in json.load(open(OUT, encoding='utf-8')).get('castle', [])} if only else {}
    order = sorted((s for s, e in plan.items() if e['side'] in CASTLE_ORDER),
                   key=lambda s: (CASTLE_ORDER[plan[s]['side']], plan[s]['y'], plan[s]['x'], -plan[s]['z']))
    for serial in order:
        e = plan[serial]
        if only is not None and serial not in only and serial in kept:
            # --only: the other chests as at the last count, with today's plan names
            out.append(dict(kept[serial], name=e['what'], place=e['place'], row=e['row'], secure=e['secure']))
            continue
        if castle_site.personal(serial):
            # the user's and the friend's personal chests: theirs to manage, not opened or counted (the user,
            # 2026-11-21: "You don't need to manage that chest ... my friend's personal chest near the forge ... my
            # personal chests over by the frontdoor/southeast room")
            out.append({'serial': serial, 'name': e['what'], 'side': e['side'], 'place': e['place'], 'row': e['row'],
                        'secure': e['secure'], 'personal': True, 'bags': [], 'loose': []})
            continue
        last = recorded.get(serial)
        if every or known or last is None or last.get('items') or serial in force or only:
            items = contents(serial)
            layout.record(serial, items)
            bags, loose = bag_entries(items, labels, names, contents)
        else:
            bags, loose = [], []
        out.append({'serial': serial, 'name': e['what'], 'side': e['side'], 'place': e['place'], 'row': e['row'],
                    'secure': e['secure'], 'bags': bags, 'loose': loose})
        if bags or loose:
            say(f"{castle_site.chest_title(serial, labels)} ({e['row']}): {len(bags)} bags, {len(loose)} loose")
    for serial, (name, where) in castle_site.PLAYER_BAGS.items():  # the players' repair bags: counted, never touched
        if only is not None and serial not in only and serial in kept:
            out.append(kept[serial])
            continue
        try:
            items = contents(serial)
        except uo.BridgeError as e:
            say(f'{name} ({serial}): {e}')
            continue
        bags, loose = bag_entries(items, labels, names, contents)
        out.append({'serial': serial, 'name': name, 'side': 'forge', 'place': where, 'row': 'on the floor',
                    'secure': False, 'player': True, 'bags': bags, 'loose': loose})
        say(f'{name} ({where}): {len(bags)} bags, {len(loose)} loose')
    return out


def write(path, text):
    tmp = f'{path}.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        fh.write(text)
    os.replace(tmp, path)


def embed(data):
    """Write the data into the page itself (the phone app didn't show a page that fetched it, 2026-11-10)."""
    page = open(PAGE, encoding='utf-8').read()
    block = '<script id="vault-data">window.VAULT = ' + json.dumps(data, separators=(',', ':')).replace('</', '<\\/') \
        + ';</script>'
    page, n = re.subn(r'<script id="vault-data">.*?</script>', lambda m: block, page, count=1, flags=re.S)
    if n != 1:
        raise SystemExit(f'no <script id="vault-data"> block in {PAGE}')
    write(PAGE, page)


if __name__ == '__main__':
    try:
        main()
    except uo.BridgeError as e:
        say(f'STOPPED: {e}')
        sys.exit(1)
