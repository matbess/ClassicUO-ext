#!/usr/bin/env python3
"""Clem buys tinker's tools from the tinkers for Icepick's Tinkering (TINKERING.md; the user, 2026-12-04: "have Clem
buy tinker's tools from the tinkers" ... "put them in some backpacks on the ground near you by the forge").

It is shovels.py with the goods changed: the same Tinkers runebook, Ocllo bank gold, skara rune home by the north
door, the same per-tinker hourly clocks (kept apart from the shovels' in its own state), and Clem waiting in the tools
room between rounds. What changes:

- it buys tinker's tools (0x1EB8, 0x1EBC; 8 gold at Kimberly in Britain, 20 in her list), 1 stone each;
- they go into backpacks on the floor next to Icepick at the forge (SPOT, one tile from where he works and from where
  he restocks), BAG_MAX to a bag; empty backpacks come from the spare backpacks chest;
- it stops (the rune and the book back in the user's chest) once the forge bags hold TARGET tools.

  python3 -I tinktools.py run [--now]     (run_in_background)
  python3 -I tinktools.py stop | pause | resume | status | cleanup
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import uo  # noqa: E402
import castle  # noqa: E402
import castle_site  # noqa: E402
import shovels as S  # noqa: E402
import tools_room  # noqa: E402

TOOLS = {0x1EB8, 0x1EBC}
SPOT = (946, 2325)              # where the user put the first backpack (2026-12-04): beside Icepick, by Clem's spot
FORGE_STAND = (945, 2325)       # Clem's spot by the ingot chest (clem_ingots): SPOT is one tile from it
BAG_MAX = 50
SPARE_PLACES = 4                # places kept free in his pack, for the empty backpacks
LOAD = 110                      # about a full load (his pack's 125 items less what he keeps)
# about 64 crafts a tool (the first one, 2026-12-04); Tinkering 32 -> 100 is some 10,000-20,000 crafts
TARGET = int(os.environ.get('TINKTOOLS_TARGET', 300))

S.SHOVELS = TOOLS
S.SHOVEL_STONES = 1
S.GUESS_STOCK, S.GUESS_PRICE = 20, 8
S.GROWTH = 20
S.WORK = os.path.expanduser('~/claude/uo-agent-work/tinktools')
S.LOG = os.path.join(S.WORK, 'tinktools.log')
S.STATE = os.path.join(S.WORK, 'state.json')
S.VISITS = os.path.join(S.WORK, 'visits.jsonl')
S.STOP_FILE = os.path.join(S.WORK, 'stop')
S.PAUSE_FILE = os.path.join(S.WORK, 'paused')
say = S.say


def no_table(e):
    # the user took the lockdown table away for Burgers (2026-12-04): nothing to lock behind him (clem_ingots)
    return 'table may still be aside' in str(e) or 'table is not on the ground' in str(e)


def stay_in_tools_room():
    try:
        S.castle_call(S_stay)
    except (S.Stop, castle.Stop) as e:
        if not no_table(e):
            raise
        tools_room.walk_to(tools_room.STAND, 'into the tools room (the table is gone: nothing to lock)')
        tools_room.MOVER = None


S_stay = S.stay_in_tools_room
S.stay_in_tools_room_safe = stay_in_tools_room


def to_forge(what):
    """Along the castle's routes (castle_site.Mover) to Clem's spot by the ingot chest."""
    def go():
        mover = tools_room.MOVER or castle_site.Mover(uo, S.info, say)
        tools_room.MOVER = mover
        mover.go(FORGE_STAND, what)
    try:
        S.castle_call(go)
    except (S.Stop, castle.Stop) as e:
        if not no_table(e):
            raise
        tools_room.MOVER = None
        S.castle_call(castle.step, FORGE_STAND, what)
    st = S.status()
    if (st['x'], st['y']) != FORGE_STAND:
        raise S.Stop(f"{what}: Clem is at {st['x']},{st['y']}, not by the ingot chest")


def forge_bags():
    found = S.call('GET', '/nearby', range=3, containers=1)
    items = found.get('items', found) if isinstance(found, dict) else found
    return [i for i in items if i.get('graphic') == tools_room.BACKPACK and not i.get('parent')
            and (i.get('x'), i.get('y')) == SPOT]


def bag_tools(serial):
    S.call('POST', '/open', serial=serial)
    time.sleep(0.5)
    return [i for i in S.call('GET', '/contents', serial=serial, depth=1)['items']
            if int(i['graphic'], 16) in TOOLS]


def count_forge(state, near=False):
    if not near:
        return state.get('room_total', 0)
    n = sum(len(bag_tools(b['serial'])) for b in forge_bags())
    state['room_total'] = n
    S.save_state(state)
    return n


def carried():
    _, items = S.pack_items()
    return [i for i in S.trips.walk_items(items) if int(i['graphic'], 16) in TOOLS]


TOOL_CHEST = '0x4058B001'   # the chest under the ingot chest (Icepick's tools chest), in reach of FORGE_STAND


def place_bags(n, bags):
    """n empty backpacks from the spare backpacks chest onto SPOT. His pack needs n free places for that: when it's
    full (125 items) a few of the tools he carries wait in the tools chest under the ingot chest meanwhile and come
    back out into the bags (2026-12-04 23:42: "That container cannot hold more items." and the bags stayed put)."""
    staged = []
    _, items = S.pack_items()
    free = S.carto.PACK_LIMIT - S.trips.count_items(items) - 1
    if free < n:
        S.call('POST', '/open', serial=TOOL_CHEST)
        for t in carried()[:n - free]:
            S.call('POST', '/move', serial=t['serial'], to=TOOL_CHEST)
            staged.append(t['serial'])
        say(f"{len(staged)} tinker's tools wait in the tools chest under the ingot chest while he fetches backpacks")
    tools_room.MOVER = None
    got = S.castle_call(tools_room.fetch_backpacks, n, S.status()['backpack']['serial'])
    if len(got) < n:
        raise S.Stop(f'the spare backpacks chest had {len(got)} empty backpacks, {n} needed')
    to_forge('back to the forge with the backpacks')
    for serial in got:
        S.call('POST', '/move', serial=serial, ground=1, x=SPOT[0], y=SPOT[1])
        it = S.call('GET', '/item', serial=serial)
        if it.get('insideOf') or (it['item'].get('x'), it['item'].get('y')) != SPOT:
            raise S.Stop(f"the backpack {serial} didn't go down next to Icepick")
        bags[serial] = 0
    for serial in staged:
        target = next(s for s, k in bags.items() if k < BAG_MAX)
        S.call('POST', '/move', serial=serial, to=target)
        bags[target] += 1
    return len(staged)


def put_away(state):
    """Into the backpacks on the floor next to Icepick; then enough empty room there for the next full load
    (backpacks fetched while his pack has room)."""
    mine = carried()
    to_forge('to the forge, next to Icepick')
    bags = {b['serial']: len(bag_tools(b['serial'])) for b in forge_bags()}
    room = sum(max(0, BAG_MAX - n) for n in bags.values())
    put = 0
    if room < len(mine):
        put += place_bags(-(-(len(mine) - room) // BAG_MAX), bags)
    for t in carried():
        target = next((s for s, n in bags.items() if n < BAG_MAX), None)
        if not target:
            break
        S.call('POST', '/move', serial=t['serial'], to=target)
        bags[target] += 1
        put += 1
    left = len(carried())
    if left:
        raise S.Stop(f"{left} tinker's tools did not go into the backpacks by the forge")
    total = sum(len(bag_tools(s)) for s in bags)
    if total < TARGET:  # room for the next load, set out now while his pack is empty of tools
        room = sum(max(0, BAG_MAX - n) for n in bags.values())
        want = min(LOAD, TARGET - total)
        if room < want:
            place_bags(-(-(want - room) // BAG_MAX), bags)
    state['room_total'] = total
    tot = state.setdefault('totals', {})
    tot['put_away'] = tot.get('put_away', 0) + put
    S.save_state(state)
    say(f"put {put} tinker's tools in the backpacks next to Icepick; THE FORGE BAGS: {total} tinker's tools in "
        f"{len(bags)} backpacks")
    stay_in_tools_room()
    return put


def count_room(state):
    """At the start: the forge bags counted, anything he carries put in, and room set out for the next load."""
    put_away(state)


_room = S.shovel_room


def shovel_room():
    """What more fits, less SPARE_PLACES: he never fills his pack to the 125 items, so the backpacks still fit
    (the user, 2026-12-04: "he's at 125 already and can't carry any more. you're supposed to watch that")."""
    return max(0, _room() - SPARE_PLACES)


S.shovel_room = shovel_room
S.put_away = put_away
S.count_room = count_room
S.room_shovels = lambda: S.load_state().get('room_total', 0)
_check = S.check_stop_file


def check_stop_file():
    if not S.stopping['flag'] and S.load_state().get('room_total', 0) >= TARGET:
        S.stopping['flag'] = True
        say(f"TARGET reached: the forge bags hold {TARGET} or more tinker's tools: home, the rune and book back")
    return _check()


S.check_stop_file = check_stop_file

if __name__ == '__main__':
    os.makedirs(S.WORK, exist_ok=True)
    S.main()
