#!/usr/bin/env python3
"""Icepick trains Tinkering to 100 (GM) at the castle forge (see TINKERING.md).

  python3 -I tink.py run [--item NAME]   the loop: craft, put what he made on its pile on the floor, repeat until
                                         Tinkering's base is 100 (the item from the user's table by the displayed
                                         value; --item makes one kind regardless)
  python3 -I tink.py stop                the running loop stops after the craft it is on, and the command waits
  python3 -I tink.py report              totals, skill gained, tools
  python3 -I tink.py rules               put Icepick's tinkering rules into the client

The user, 2026-12-04: "icepick ... is going to get GM tinkering now"; the guide, by the effective (displayed) value:
0-30 the NPC (done), 30-45 clock parts, 45-90 lockpicks, 90-100 heating stands. "Use only the iron ingots for now,
not the colored. I don't want you using any shadow or valorite ingots, those are saved for crafting armor." He stands
where the user put him (946,2324) and never walks. "He has 99.9 meditation available to go down so when he gets to
99.9 tinkering you'll have to point hiding down and leave it pointed down" (bridge 17's /skilllock). Herding is
pointed down too but has 0 real skill, so it gives nothing (checked 2026-12-04). What he makes
goes on the floor next to him, one pile each for clock parts, lockpicks and heating stands (the user, 2026-12-04).

Within his reach: the ingot chest (0x4058C67C, by the forge, top of its column), the chest under it (0x4058B001) with
the user's pouch of tinker's tools (0x40421211, 20 on 2026-12-04), and the three piles. A tool is taken into his pack
one at a time and counted until it wears out (the user: "you need to figure out how long they last and then we have
to buy a lot more"). Full speed.

The crafting menus work like the saw's (carp.py: a category menu, then an item menu, no Make Last); carp.py's menu and
lag handling is used as it is. Logs to ~/claude/uo-agent-work/tink/tink.log; state in state.json there.
"""
import argparse
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import uo  # noqa: E402
import carp as C  # noqa: E402

CHAR = 'Icepick'
HERE = os.path.dirname(os.path.realpath(__file__))
WORK = os.path.expanduser('~/claude/uo-agent-work/tink')
LOG = os.path.join(WORK, 'tink.log')
STATE = os.path.join(WORK, 'state.json')
PID = os.path.join(WORK, 'tink.pid')
STOP_FILE = os.path.join(WORK, 'stop')

# He works on the square the user put him on, 947,2325 ("stand where I have him right now, it's a safe square"),
# next to the new trash barrel the user set down for him (948,2324). The ingot chest and the tools chest are 3 tiles
# from there, so he steps back to 946,2324 (where he started, within reach of both) only to restock.
WORK_STAND = (947, 2325)
STAND = (946, 2324)
BARREL = '0x409003B4'
# the user, 2026-12-04: "Throw clock parts and heating stands in teh trash and put lockpicks on a pile on the ground"
TRASHED = ('clock parts', 'heating stand')
INGOT_CHEST = '0x4058C67C'
TOOL_CHEST = '0x4058B001'
TOOL_GRAPHICS = ('0x1EB8', '0x1EB9', '0x1EBA', '0x1EBB', '0x1EBC')
INGOT = '0x1BF2'
INGOT_WEIGHT = 0.1
PACK_INGOTS = 300
INGOTS_LOW = 30
SKILL = 'Tinkering'
CAP = 100.0                 # GM: the base value
HIDING = 21
HIDING_DOWN_AT = 99.9       # the user: at 99.9 Tinkering, Hiding pointed down and left down (Herding, also down, has
                            # 0 real skill, so it gives nothing: checked 2026-12-04)
SUPPLIES_EVERY = 100
WAIT_LOOK = 60

# the user's guide (2026-12-04), by Tinkering's displayed value: (below, item)
ITEMS = [
    (45.0, 'clock parts'),
    (90.0, 'lockpick'),
    (1000.0, 'heating stand'),
]
# one pile on the floor each, east of him (the user, 2026-12-04: "a pile on the ground, 1 pile for clock parts,
# lockpicks and heating stands each"; heating stands then went to the barrel instead, see TRASHED)
PILES = {'lockpick': (948, 2326)}
KINDS = list(PILES) + list(TRASHED)
UNLOCK_GRACE = 2.0

Stop, Interrupted = C.Stop, C.Interrupted
say = None
call = None


def setup():
    global say, call
    os.makedirs(WORK, exist_ok=True)
    C.info = info
    C.LOG = LOG
    C.STOP_FILE = STOP_FILE
    C.SKILL = SKILL
    say = C.say
    call = C.call


def load_state():
    try:
        with open(STATE, encoding='utf-8') as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {}


def save_state(state):
    uo.write_json(STATE, state, 1)


def install_rules():
    shutil.copyfile(os.path.join(HERE, 'rules', 'rules-Icepick-tink.json'),
                    os.path.join(uo.AGENT_DIR, 'rules-Icepick.json'))


def skill_row(name):
    for s in call('GET', '/skills', name=name)['skills']:
        if s['name'] == name:
            return s
    raise Stop(f'no {name} skill in /skills')


def amount(i):
    return i.get('amount') or 1


def plain(i):
    return not int(str(i.get('hue') or 0), 0)


def pack():
    return C.pack()


def pack_ingots():
    return [i for i in pack() if i.get('graphic') == INGOT and plain(i)]


# ---- supplies ----

def ingots(state):
    """Plain iron only, from the ingot chest: never a coloured pile (shadow and valorite are kept for armour)."""
    while True:
        mine = pack_ingots()
        have = sum(amount(i) for i in mine)
        if have >= INGOTS_LOW:
            return have
        if INGOT_CHEST not in C.OPENED:
            call('POST', '/open', serial=INGOT_CHEST)
            C.OPENED.add(INGOT_CHEST)
            time.sleep(1)
        piles = [i for i in C.contents(INGOT_CHEST) if i.get('graphic') == INGOT and plain(i)]
        if not piles:
            C.wait_for('iron ingots: none left in the ingot chest', lambda: any(
                i.get('graphic') == INGOT and plain(i) for i in C.contents(INGOT_CHEST)))
            continue
        need = min(PACK_INGOTS - have, C.room_for(INGOT_WEIGHT))
        target = mine[0]['serial'] if mine else C.pack_serial()
        for p in sorted(piles, key=amount):
            if need <= 0:
                break
            n = min(need, amount(p))
            C.move_onto(p['serial'], target, n, (INGOT,))
            need -= n
            mine = pack_ingots()
            target = mine[0]['serial'] if mine else target
        left = sum(amount(i) for i in C.contents(INGOT_CHEST) if i.get('graphic') == INGOT and plain(i))
        say(f'iron ingots: {sum(amount(i) for i in pack_ingots())} in his pack; {left} left in the chest')


# the backpacks Clem fills with the tinker's tools he buys (tinktools.py; the user, 2026-12-04: "put them in some
# backpacks on the ground near you by the forge"), on the floor south-west of his work square
FLOOR_BAGS = (946, 2325)


def floor_bags():
    found = call('GET', '/nearby', range=3, containers=1)
    items = found.get('items', found) if isinstance(found, dict) else found
    return [i for i in items if i.get('graphic') == '0x0E75' and not i.get('parent')
            and (i.get('x'), i.get('y')) == FLOOR_BAGS]


def spare_tools():
    """The tinker's tools in the chest under the ingot chest, loose or in bags (the user's pouch), then those in the
    backpacks on the floor beside him."""
    return chest_tools() + bag_tools()


def bag_tools():
    found = []
    for b in floor_bags():
        inner = C.contents(b['serial'])
        if not inner:  # opened again each time: Clem fills them while he works
            call('POST', '/open', serial=b['serial'])
            time.sleep(1)
            inner = C.contents(b['serial'])
        found += [t for t in inner if t.get('graphic') in TOOL_GRAPHICS]
    return found


def chest_tools():
    found = []
    # opened once a run only: an /open while the chest is open already clears what the client knows of it until the
    # server sends it again, and the tools looked gone (2026-12-04 23:15)
    if TOOL_CHEST not in C.OPENED:
        call('POST', '/open', serial=TOOL_CHEST)
        C.OPENED.add(TOOL_CHEST)
        time.sleep(1)
    for i in C.contents(TOOL_CHEST):
        if i.get('graphic') in TOOL_GRAPHICS:
            found.append(i)
        elif i.get('container'):
            inner = C.contents(i['serial'])
            if not inner and i['serial'] not in C.OPENED:
                call('POST', '/open', serial=i['serial'])
                C.OPENED.add(i['serial'])
                time.sleep(1)
                inner = C.contents(i['serial'])
            found += [t for t in inner if t.get('graphic') in TOOL_GRAPHICS]
    return found


def tool(state):
    mine = [i for i in pack() if i.get('graphic') in TOOL_GRAPHICS]
    if mine:
        return mine[0]['serial']
    while True:
        spares = spare_tools()
        if spares:
            break
        C.wait_for("tinker's tools: none in his pack, none in the chest under the ingot chest, none in the backpacks "
                   "on the floor",
                   lambda: bool(spare_tools()))
    t = spares[0]
    try:
        uo.call(info, 'POST', '/move', serial=t['serial'], to=C.pack_serial())
    except uo.TakenOver as e:
        raise Stop(f'the user took Icepick over ({e.message}); waiting for them to hand him back')
    except uo.BridgeError as e:
        raise Stop(f"taking tinker's tools {t['serial']}: {e}")
    left = len(spares) - 1
    say(f"took tinker's tools {t['serial']}; {left} spare left (the chest and the floor backpacks)")
    if left < 5:
        say(f"tools low: {left} spare tinker's tools")
    state.setdefault('tools', {})[t['serial']] = 0
    return t['serial']


def supplies_line(state, t):
    ingots_pack = sum(amount(i) for i in pack_ingots())
    worn = state.get('worn', [])
    uses = f', about {sum(worn) // len(worn)} crafts a tool' if worn else ''
    try:
        spare = len(spare_tools())
    except Stop:
        spare = '?'
    return (f"supplies: iron ingots {ingots_pack} in his pack; {spare} spare tinker's tools, {len(worn)} worn "
            f"out{uses}; {t['crafts']} crafts so far ({t['made']} made, {t['failed']} failed)")


def trash(serial, what):
    """Into the barrel next to him. It takes a drop without a word, which stops the bridge as if the server went quiet
    (2026-12-04 23:26): when the item is in the barrel, that's what happened, so resume."""
    try:
        uo.call(info, 'POST', '/move', serial=serial, to=BARREL)
    except uo.TakenOver as e:
        raise Stop(f'the user took Icepick over ({e.message}); waiting for them to hand him back')
    except uo.BridgeError as e:
        if e.code == 423 and 'went quiet' in e.message:
            try:
                where = uo.call(info, 'GET', '/item', serial=serial).get('insideOf') or [{}]
            except uo.BridgeError:
                where = [{'serial': BARREL}]  # gone already: the barrel emptied
            if where[0].get('serial') == BARREL:
                uo.call(info, 'POST', '/resume')
                return
        if uo.resume_after_barrel_emptied(info, e):
            return
        raise Stop(f'throwing {what} {serial} away: {e}')


# ---- his two squares ----

def stand_for(item):
    return WORK_STAND


def go(spot):
    st = C.status()
    if (st['x'], st['y']) == spot:
        return
    call('POST', '/walk', x=spot[0], y=spot[1], distance=0)
    st = C.status()
    if (st['x'], st['y']) != spot:
        raise Stop(f"couldn't step to {spot[0]},{spot[1]}: he's at {st['x']},{st['y']}")


def restock(state, item):
    """Tools and iron from the chests, which are within reach of STAND only: when he works one tile east (heating
    stands), he steps back for them and returns."""
    mine = [i for i in pack() if i.get('graphic') in TOOL_GRAPHICS]
    if mine and sum(amount(i) for i in pack_ingots()) >= INGOTS_LOW:
        return mine[0]['serial']
    go(STAND)
    tl = tool(state)
    ingots(state)
    go(stand_for(item))
    return tl


# ---- the tools' first question ----

def top_menu(tool_serial):
    """Tinker's tools ask "What materials would you like to work with?" with a target cursor first (2026-12-04): the
    iron ingots in his pack are targeted, then the category menu comes. Replaces carp.top_menu for find_item."""
    for _ in range(3):
        answer = call('POST', '/use', serial=tool_serial)
        d = C.last_menu(answer)
        if not d:
            for _ in range(30):
                if answer.get('targeting') or C.status().get('targeting'):
                    break
                time.sleep(1)
            mine = pack_ingots()
            if not mine:
                raise Stop('no iron ingots in his pack to answer "What materials would you like to work with?"')
            d = C.wait_menu(call('POST', '/target', serial=mine[0]['serial']))
        if d:
            return d
        say(f"no menu after the tools and the ingots ({[m['text'] for m in answer.get('messages', [])]}); again")
    raise Stop("the tinker's tools didn't show their menu three times")


C.top_menu = top_menu


# ---- what he made: onto its pile ----

def kind_of(i):
    name = C.norm(i.get('type') or i.get('name'))
    for k in KINDS:
        if C.same_item(k, name) or C.same_item(k.rstrip('s'), name):
            return k
    return None


def pile_items(kind):
    x, y = PILES[kind]
    return [i for i in call('GET', '/nearby', range=3).get('items', [])
            if i.get('x') == x and i.get('y') == y and kind_of(i) == kind]


# clock parts and lockpicks stack; heating stands don't. A single item shows no amount, so it can't be told from
# that (2026-12-04: the first four clock parts went down as four separate items, the user: "are the clock parts not
# stackable?")
STACKABLE = ('lockpick',)


def to_pile(i, kind):
    x, y = PILES[kind]
    on = pile_items(kind)
    stack = next((p for p in on if p.get('graphic') == i.get('graphic')), None) if kind in STACKABLE else None
    try:
        if stack:
            uo.call(info, 'POST', '/move', serial=i['serial'], to=stack['serial'])  # onto the pile: they merge
        else:
            uo.call(info, 'POST', '/move', serial=i['serial'], ground=1, x=x, y=y)
    except uo.TakenOver as e:
        raise Stop(f'the user took Icepick over ({e.message}); waiting for them to hand him back')
    except uo.BridgeError as e:
        if e.code == 423 and 'went quiet' in e.message and not any(p['serial'] == i['serial'] for p in pack()):
            uo.call(info, 'POST', '/resume')  # merged into the pile without a word
            return
        raise Stop(f"putting {i.get('type')} {i['serial']} on its pile at {x},{y}: {e}")


# ---- the loop ----

def item_for(value):
    for below, name in ITEMS:
        if value < below:
            return name


def item_start(item):
    below = 0.0
    for b, name in ITEMS:
        if name == item:
            return below
        below = b
    return below


def previous_item(item):
    names = [n for _, n in ITEMS]
    i = names.index(item) if item in names else 0
    return names[i - 1] if i > 0 else None


def hiding_down(state):
    if state.get('hiding_down'):
        return
    h = skill_row('Hiding')
    if h.get('lock') != 'down':
        r = call('POST', '/skilllock', id=HIDING, lock='down')
        say(f"Hiding pointed down (Tinkering's base reached {HIDING_DOWN_AT}): {r}")
    state['hiding_down'] = True


def run(forced_item):
    if os.path.exists(STOP_FILE):
        os.remove(STOP_FILE)
    state = load_state()
    t = state.setdefault('totals', {'crafts': 0, 'made': 0, 'failed': 0, 'piled': 0})
    st = C.status()
    if st.get('takenOver'):
        raise Stop(f"the user has Icepick ({st['takenOver']}); waiting for them to hand him back")
    if (st['x'], st['y']) not in (STAND, WORK_STAND):
        raise Stop(f"Icepick is at {st['x']},{st['y']}, not on his square {STAND[0]},{STAND[1]} where the user put him")
    C.BARREL = BARREL
    C.cancel_open_menus()
    if C.status().get('targeting'):
        call('POST', '/target', cancel=1)
    call('POST', '/open', serial=C.pack_serial())
    row = skill_row(SKILL)
    value, base = row['value'], row['base']
    state.setdefault('start_skill', {'value': value, 'base': base})
    med = skill_row('Meditation')
    say(f"start: {SKILL} {value} (base {base}); Meditation {med['base']} lock {med['lock']}"
        + (f'; making {forced_item} (--item)' if forced_item else ''))
    if med.get('lock') != 'down':
        say('Meditation is not pointed down: Tinkering stops gaining at the skill cap until it is')
    # the clock parts made before they went to the trash (a pile of 5 the user moved to 946,2325) go in the barrel
    for i in call('GET', '/nearby', range=2).get('items', []):
        if kind_of(i) in TRASHED and i.get('x') is not None and not i.get('container'):
            trash(i['serial'], kind_of(i))
            say(f"threw the {kind_of(i)} on the floor ({amount(i)}) in the trash barrel")
    for kind in STACKABLE:  # a pile left in pieces (before the fix above) merged into one
        on = pile_items(kind)
        for extra in on[1:]:
            if extra.get('graphic') == on[0].get('graphic'):
                to_pile(extra, kind)
    keep = {i['serial'] for i in pack()}
    say(supplies_line(state, t))
    since = 0
    since_gain = state.get('since_gain', {'crafts': 0, 'made': 0, 'failed': 0})
    interrupted = 0
    while True:
        if os.path.exists(STOP_FILE):
            os.remove(STOP_FILE)
            say('STOPPED: asked to stop')
            break
        if base >= CAP:
            say(f'STOPPED: {SKILL} reached {base}, GM. Done.')
            break
        if HIDING_DOWN_AT is not None and base >= HIDING_DOWN_AT:
            hiding_down(state)
        item = forced_item or item_for(value)
        if item != state.get('item'):
            say(f'now making {item} ({SKILL} {value})')
            state['item'] = item
        try:
            go(stand_for(item))
            tl = restock(state, item)
            before = {i['serial'] for i in pack()}
            start = item_start(item)
            waiting = state.get('waiting_for') == item and state.get('waiting_at') == value
            sub, index = (None, None) if waiting else C.find_item(state, tl, item)
            if sub is None:
                before_it = previous_item(item)
                if not before_it or value >= start + UNLOCK_GRACE:
                    raise Stop(f"{item} is on none of the tinker's tools' menus at {SKILL} {value} (the guide starts "
                               f'it at {start})')
                if state.get('waiting_for') != item:
                    say(f'{item} is not on the menus yet at {SKILL} {value}: {before_it} until it turns up')
                state['waiting_for'], state['waiting_at'] = item, value
                sub, index = C.find_item(state, tl, before_it)
                if sub is None:
                    raise Stop(f'neither {item} nor {before_it} is on the menus at {SKILL} {value}')
                item = before_it
            elif state.get('waiting_for') == item:
                state.pop('waiting_for', None)
                state.pop('waiting_at', None)
                say(f'{item} is on the menus now ({SKILL} {value})')
            text = C.craft_result(C.choose(sub, index))
            interrupted = 0
            state['save_waits'] = 0
        except Interrupted as e:
            if 'world save' in str(e):  # a save holds the server a few seconds: wait it out, not counted
                # (2026-12-05 13:27: five retries in 12 s during one save stopped the loop)
                saves = state.get('save_waits', 0) + 1
                state['save_waits'] = saves
                if saves > 6:  # 3 minutes of silence is no save: his connection hung (2026-12-05 13:26, the user
                    # reconnected the clients)
                    state['save_waits'] = 0
                    raise Stop("the server hasn't answered Icepick for 3 minutes: his connection seems hung "
                               "(reconnect the client)")
                say(f'craft interrupted by a world save; waiting 30 s')
                time.sleep(30)
                continue
            interrupted += 1
            if interrupted >= 5:
                raise Stop(f'interrupted five times in a row ({e}): is someone playing Icepick?')
            say(f'craft interrupted ({e}); again')
            continue
        low = text.lower()
        if 'must wait' in low:
            time.sleep(1)
            continue
        if 'do not have' in low or "don't have" in low or 'not enough' in low or 'lack' in low:
            raise Stop(f'not enough materials for {item}: {text}')
        t['crafts'] += 1
        since_gain['crafts'] += 1
        since += 1
        state['tools'][tl] = state.setdefault('tools', {}).get(tl, 0) + 1
        if 'you create' in low:
            t['made'] += 1
            since_gain['made'] += 1
        else:
            t['failed'] += 1
            since_gain['failed'] += 1
        after = pack()
        if not any(i['serial'] == tl for i in after):
            uses = state['tools'].get(tl, 0)
            state.setdefault('worn', []).append(uses)
            say(f"tinker's tools {tl} wore out after {uses} crafts")
        for i in after:
            if i['serial'] in before or i['serial'] in keep or i.get('graphic') in TOOL_GRAPHICS + (INGOT,):
                continue
            kind = kind_of(i)
            if not kind:
                raise Stop(f"something new in his pack that isn't clock parts, a lockpick or a heating stand: "
                           f"{i.get('type')} {i['serial']} ({i.get('graphic')})")
            if kind in TRASHED:
                trash(i['serial'], kind)
                t['trashed'] = t.get('trashed', 0) + 1
            else:
                to_pile(i, kind)
                t['piled'] += 1
        row = skill_row(SKILL)
        if row['value'] != value or row['base'] != base:
            say(f"{SKILL} {value} -> {row['value']} (base {base} -> {row['base']}) after {since_gain['crafts']} "
                f"crafts ({since_gain['made']} made, {since_gain['failed']} failed) of {item}")
            since_gain = {'crafts': 0, 'made': 0, 'failed': 0}
            value, base = row['value'], row['base']
        state['since_gain'] = since_gain
        state['skill'] = {'value': value, 'base': base}
        save_state(state)
        if since >= SUPPLIES_EVERY:
            since = 0
            say(supplies_line(state, t))


def report():
    state = load_state()
    print(json.dumps({k: state.get(k) for k in ('totals', 'item', 'places', 'start_skill', 'skill', 'worn',
                                                 'hiding_down')}, indent=1))


def main():
    global info
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run')
    r.add_argument('--item')
    sub.add_parser('stop')
    sub.add_parser('report')
    sub.add_parser('rules')
    args = p.parse_args()
    os.makedirs(WORK, exist_ok=True)
    C.PID, C.STOP_FILE = PID, STOP_FILE
    if args.cmd == 'stop':
        return C.stop()
    if args.cmd == 'report':
        return report()
    info = uo.find_bridge(CHAR)
    setup()
    install_rules()
    if args.cmd == 'rules':
        return
    try:
        if os.path.exists(PID):
            try:
                with open(PID) as fh:
                    os.kill(int(fh.read().strip()), 0)
                sys.exit('a loop is already running')
            except (OSError, ValueError):
                pass
        with open(PID, 'w') as fh:
            fh.write(str(os.getpid()))
        try:
            run(args.item)
        finally:
            os.remove(PID)
    except Stop as e:
        say(f'STOPPED: {e}')
        sys.exit(1)


if __name__ == '__main__':
    main()
