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
SPOT = (946, 2326)              # the floor south-west of Icepick (he works at 947,2325, restocks at 946,2324)
FORGE_STAND = (945, 2325)       # Clem's spot by the ingot chest (clem_ingots): SPOT is one tile from it
BAG_MAX = 50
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


def put_away(state):
    """Into the backpacks on the floor next to Icepick; more empty backpacks from the spare chest when they're full."""
    mine = carried()
    if not mine:
        stay_in_tools_room()
        return 0
    need = 0
    bags = {}
    to_forge('to the forge, next to Icepick')
    for b in forge_bags():
        bags[b['serial']] = len(bag_tools(b['serial']))
    room = sum(max(0, BAG_MAX - n) for n in bags.values())
    if room < len(mine):
        need = -(-(len(mine) - room) // BAG_MAX)
        tools_room.MOVER = None
        got = S.castle_call(tools_room.fetch_backpacks, need, S.status()['backpack']['serial'])
        if len(got) < need:
            raise S.Stop(f'the spare backpacks chest had {len(got)} empty backpacks, {need} needed')
        to_forge('back to the forge')
        for serial in got:
            S.call('POST', '/move', serial=serial, ground=1, x=SPOT[0], y=SPOT[1])
            it = S.call('GET', '/item', serial=serial)
            if it.get('insideOf') or (it['item'].get('x'), it['item'].get('y')) != SPOT:
                raise S.Stop(f"the backpack {serial} didn't go down next to Icepick")
            bags[serial] = 0
    put = 0
    for t in mine:
        target = next((s for s, n in bags.items() if n < BAG_MAX), None)
        if not target:
            break
        S.call('POST', '/move', serial=t['serial'], to=target)
        bags[target] += 1
        put += 1
    left = len(carried())
    total = sum(len(bag_tools(s)) for s in bags)
    state['room_total'] = total
    tot = state.setdefault('totals', {})
    tot['put_away'] = tot.get('put_away', 0) + put
    S.save_state(state)
    say(f"put {put} tinker's tools in the backpacks next to Icepick; THE FORGE BAGS: {total} tinker's tools in "
        f"{len(bags)} backpacks" + (f'; {left} still in his pack' if left else ''))
    if left:
        raise S.Stop(f"{left} tinker's tools did not go into the backpacks by the forge")
    stay_in_tools_room()
    return put


def count_room(state):
    if carried():
        put_away(state)
    else:
        to_forge('to the forge to count the tools bags')
        n = count_forge(state, near=True)
        say(f"THE FORGE BAGS: {n} tinker's tools (counted at the start of the run; TARGET {TARGET})")
        stay_in_tools_room()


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
