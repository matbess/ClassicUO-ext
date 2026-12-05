#!/usr/bin/env python3
"""Burgers carries iron ingots from his Ocllo bank box to the castle's ingot chest by the forge, where Icepick trains
Tinkering (the user, 2026-12-04: "Burgers will need to bring the ingots to the castle for icepick to use ... I think he
can fit 3000 ingots at a time, He'll need to put them in the ingot chest by the forge where icepick and clem are at").

  python3 -I ingots.py run [--trips N]   trips until the chest is full, the bank is out of ingots, or N trips
  python3 -I ingots.py stop              no more trips after this one (he still ends at the bank, hidden)

A trip: at the Ocllo bank (his "Ocllo Bank" rune), "bank", iron ingots from the ingot bag (0x4045C032) up to what he
can carry (his max less 10 stones) and what the chest still takes; Recall on the courtyard ("skara") rune to the north
yard; in through the north door (the key ring hanging outside), locked and closed behind him; the ingots into the
ingot chest (0x4058C67C, the forge's 944,2326 top). Back to the bank for the next. At the end he takes the skara rune
back to the user's chest (938 top) through the east hall, recalls to the bank and hides there, guard off: where the
mining loop expects him. The skara rune comes from the user's chest (from the entrance room through its window, or
from the user's vault) and is the shovel jobs' too: it always goes back.

His rules: while it runs, his Agent rules get the Ocllo bank, the north yard, the north corridor and forge corner, the
east hall and the south-east rooms as areas, the north door and its key; put back as they were at the end. The
friend's chests are off limits. Only the user hands him back: a takeover stops it and nothing more is sent.
"""
import argparse
import json
import os
import sys
import time

TOOLS = os.path.expanduser('~/claude/uo-agent')
sys.path.insert(0, TOOLS)
import uo  # noqa: E402
import burgers as B  # noqa: E402
import castle  # noqa: E402
import castle_site  # noqa: E402
import shovels  # noqa: E402
import shovels_test  # noqa: E402

WORK = os.path.expanduser('~/claude/uo-agent-work/ingots')
LOG = os.path.join(WORK, 'ingots.log')
STOP_FILE = os.path.join(WORK, 'stop')
RULES_BEFORE = os.path.join(WORK, 'rules-Burgers.before.json')

INGOT = 0x1BF2
INGOT_STONES = 0.1               # checked on the first load (weight before and after)
INGOT_BAG = '0x4045C032'         # "bag: ingots (Burgers' bank)"
CHEST = '0x4058C67C'             # "castle: ingots (forge 2326, top)"
CHEST_STAND = (945, 2325)        # castle_site.stand_spot(944, 2326)
CHEST_STONES = 10 ** 6           # the user, 2026-12-04: "it's a locked down chest, there is no weight limit"
BANK_RUNE = B.BURGERS_BANK_RUNE  # "a recall rune for Ocllo Bank" in his pack
SKARA = shovels.SKARA_RUNE       # lands in the north yard, 935,2328
USER_CHEST = shovels.USER_CHEST  # 938 top, where the skara rune lives
WINDOW_STAND = (936, 2349)       # in the entrance room, the user's chests through the window
FRONT_RUNE = '0x406EAA81'        # "a recall rune for Forest Near Skara Brae" in his pack: the castle front door (the user,
                                 # 2026-12-04), for when he's out without the skara rune (it goes back at each run's end)
FRONT_BOX = (929, 2351, 941, 2362)
MARGIN = 10                      # stones kept free under his max
TRIP_MANA = 22                   # Recall there and back
FRIENDS_CHESTS = [s for s in json.loads(shovels_test.strip_comments(
    open(os.path.join(TOOLS, 'rules', 'rules-Clem.json'), encoding='utf-8').read()))['offLimits']
    if s not in ('0x408558A0', '0x4085588D', '0x4085589F')]  # Clem's own trapped pouches aside
AREAS = [
    {'name': 'Ocllo bank (ingots.py)', 'box': json.loads(B.BANK_AREA)['box'], 'z': [-30, 60]},
    {'name': 'castle front (where his Forest Near Skara Brae rune lands)', 'box': [929, 2351, 941, 2362], 'z': [-20, 30]},
    {'name': 'castle entrance room (the window to the user\'s chests)', 'box': [935, 2348, 936, 2350], 'z': [0, 25]},
    {'name': 'castle north yard (the skara rune lands here)', 'box': [930, 2326, 941, 2331], 'z': [-10, 25]},
    {'name': 'castle north corridor and forge corner', 'box': [921, 2321, 950, 2328], 'z': [0, 40]},
    {'name': 'castle east hall', 'box': [946, 2325, 950, 2350], 'z': [0, 40]},
    {'name': 'castle south-east rooms (the user\'s chests)', 'box': [937, 2347, 946, 2350], 'z': [0, 25]},
]
NORTH_DOORS = [shovels.NORTH_DOOR, '0x40913573']

b = None


def say(text):
    line = time.strftime('%Y-%m-%d %H:%M:%S ') + text
    print(line, flush=True)
    os.makedirs(WORK, exist_ok=True)
    with open(LOG, 'a', encoding='utf-8') as fh:
        fh.write(line + '\n')


def texts(r):
    return ' | '.join(m['text'] for m in (r or {}).get('messages', []))


def rules_for_job(text):
    """His rules with the job's areas, doors, key and the friend's chests off limits added."""
    r = json.loads(shovels_test.strip_comments(text))
    names = {a['name'] for a in r.get('areas', [])}
    r['areas'] = [a for a in AREAS if a['name'] not in names] + r.get('areas', [])
    r['doors'] = sorted(set(r.get('doors') or []) | set(NORTH_DOORS) | {castle.FRONT_DOOR, '0x40913568'})
    r['keys'] = sorted(set(r.get('keys') or []) | {shovels.NORTH_KEY, castle.FRONT_KEY})
    r['offLimits'] = sorted(set(r.get('offLimits') or []) | set(FRIENDS_CHESTS))
    r['say'] = sorted(set(r.get('say') or []) | {'bank'})
    r['spells'] = sorted(set(r.get('spells') or []) | {B.RECALL})
    r['skills'] = sorted(set(r.get('skills') or []) | {B.HIDING})
    r['pacing'] = {'gap': [1100, 1100], 'burst': 1000, 'break': [1100, 1100], 'aim': [0, 0]}
    return json.dumps(r, indent=1)


def rules_on():
    path = os.path.join(uo.AGENT_DIR, 'rules-Burgers.json')
    if not os.path.exists(RULES_BEFORE):  # a rerun after a stop: the first saved copy is the real one
        with open(RULES_BEFORE, 'w', encoding='utf-8') as fh:
            fh.write(open(path, encoding='utf-8-sig').read())
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(rules_for_job(open(RULES_BEFORE, encoding='utf-8').read()))
    say("Burgers' rules: the bank, the north yard and door, the forge corner, the east hall and the user's chests")


def rules_back():
    if not os.path.exists(RULES_BEFORE):
        return
    path = os.path.join(uo.AGENT_DIR, 'rules-Burgers.json')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(open(RULES_BEFORE, encoding='utf-8').read())
    os.remove(RULES_BEFORE)
    say("Burgers' rules put back as they were")


def walk_items(items):
    for i in items:
        yield i
        yield from walk_items(i.get('items') or [])


ALL_COLOURS = False  # True: coloured ingots too (clem_ingots.py, the user 2026-12-04: "bring all the ingots, not just iron")


def ingots_in(items):
    return [i for i in walk_items(items) if int(i['graphic'], 16) == INGOT
            and (ALL_COLOURS or not int(str(i.get('hue') or 0), 0))]


def total(piles):
    return sum(i.get('amount') or 1 for i in piles)


def pack_ingots():
    return ingots_in(b.contents(b.pack(), depth=1))


def skara_in_pack():
    return any(i['serial'] == SKARA for i in walk_items(b.contents(b.pack(), depth=3)))


def fetch_skara():
    """The skara rune from the user's chest (938 top) into his pack: through the window from the entrance room, or
    from the user's vault."""
    if skara_in_pack():
        return
    st = b.status()
    if not castle.inside((st['x'], st['y'])) and not (935 <= st['x'] <= 936 and 2348 <= st['y'] <= 2350):
        # out (at the bank): to the castle front by his own rune, in through the front door to the entrance room
        mana_for(11)
        st = b.recall(FRONT_RUNE, 'Forest Near Skara Brae (the castle front)')
        x1, y1, x2, y2 = FRONT_BOX
        if not (x1 <= st['x'] <= x2 and y1 <= st['y'] <= y2):
            raise B.Stop(f"the front rune put Burgers at {st['x']},{st['y']},{st['z']}, not at the castle front")
        castle.through(castle.FRONT_DOOR, castle.FRONT_KEY, castle.FRONT_SHUT, castle.FRONT_OUT, castle.FRONT_IN,
                       'front door')
        if castle.spot(castle.FRONT_DOOR) != castle.FRONT_SHUT:
            raise B.Stop('the front door is not shut behind him')
        st = b.status()
    if 935 <= st['x'] <= 936 and 2348 <= st['y'] <= 2350:
        castle.to_window()  # (castle.WINDOW_SPOTS: 936,2349 can be taken; 21:09 he stopped a tile short)
    else:
        castle_site.Mover(uo, b.info, say).walk_near(b.info, USER_CHEST)
    items = b.open(USER_CHEST)
    if not any(i['serial'] == SKARA for i in items):
        raise B.Stop("the skara rune (0x406EAA74) isn't in the user's chest (938 top)")
    b.call('POST', '/move', serial=SKARA, to=b.pack())
    b.call('POST', '/close', serial=USER_CHEST)
    if not skara_in_pack():
        raise B.Stop("the skara rune didn't come into his pack")
    say("Burgers: the skara rune from the user's chest")


def rune_back():
    """From the forge corner along the east hall to the user's vault: the skara rune into the user's chest."""
    if not skara_in_pack():
        return
    castle_site.Mover(uo, b.info, say).walk_near(b.info, USER_CHEST)
    b.open(USER_CHEST)
    b.call('POST', '/move', serial=SKARA, to=USER_CHEST)
    b.call('POST', '/close', serial=USER_CHEST)
    if skara_in_pack():
        raise B.Stop("the skara rune didn't go into the user's chest")
    say("Burgers: the skara rune is back in the user's chest (938 top)")


def mana_for(need):
    """Wait (hidden at the bank, or inside the castle) until he has the mana."""
    last = 0
    while b.status()['mana'] < need:
        if time.time() - last > 120:
            say(f"Burgers: waiting for mana ({b.status()['mana']}/{need})")
            last = time.time()
        if os.path.exists(STOP_FILE):
            raise B.Stop('asked to stop')
        time.sleep(10)


def reagents_ok():
    have = B.reagent_piles(b.contents(b.pack(), depth=3))
    tot = B.total(have)
    for g in ('0x0F7A', '0x0F7B', '0x0F86'):  # Recall: black pearl, blood moss, mandrake root
        if tot[g] < 4:
            raise B.Stop(f'Burgers is low on {B.REAGENTS[g]} for Recall ({tot[g]})')


def to_bank():
    st = b.status()
    if not b.at_bank(st):
        mana_for(11)
        st = b.recall(BANK_RUNE, 'the Ocllo bank')
        if not b.at_bank(st):
            raise B.Stop(f"Burgers' bank rune put him at {st['x']},{st['y']}")
    return st


def load(chest_room):
    """At the bank: iron ingots from the ingot bag into his pack, up to what he carries and the chest takes."""
    b.bank()
    b.open(INGOT_BAG)
    piles = sorted(ingots_in(b.contents(INGOT_BAG, depth=1)), key=lambda i: -(i.get('amount') or 1))
    in_bank = total(piles)
    have = total(pack_ingots())
    st = b.status()
    can = int((st['weightMax'] - MARGIN - st['weight']) / INGOT_STONES)
    want = max(0, min(can, chest_room - have, in_bank))
    say(f'Burgers at the bank: {in_bank} iron ingots in the ingot bag; he carries {have}, room for {can} more, the '
        f'chest takes {chest_room}: takes {want}')
    w0, got = st['weight'], 0
    for p in piles:
        if got >= want:
            break
        n = min(p.get('amount') or 1, want - got)
        b.call('POST', '/move', serial=p['serial'], to=b.pack(), amount=n)
        got += n
    time.sleep(0.5)
    w1 = b.status()['weight']
    say(f'Burgers took {got} ingots: weight {w0} -> {w1}')
    if got and (w1 - w0) > got * INGOT_STONES + 2:
        raise B.Stop(f'the ingots weigh more than {INGOT_STONES} each ({w1 - w0} stones for {got})')
    return got, in_bank - got


def to_chest():
    """Recall to the north yard, in through the north door, the ingots into the forge's ingot chest. The chest's
    ingot count before and after."""
    mana_for(11)
    st = b.recall(SKARA, 'skara (the castle north yard)')
    if not shovels.in_north_yard(st):
        raise B.Stop(f"the skara rune put Burgers at {st['x']},{st['y']},{st['z']}, not in the north yard")
    castle.through(shovels.NORTH_DOOR, shovels.NORTH_KEY, shovels.NORTH_SHUT, shovels.NORTH_OUT, shovels.NORTH_IN,
                   'north door')
    if castle.spot(shovels.NORTH_DOOR) != shovels.NORTH_SHUT:
        raise B.Stop('the north door is not shut behind him')
    castle.step(CHEST_STAND, 'get to the ingot chest')
    before = total(ingots_in(b.open(CHEST)))
    for p in pack_ingots():
        try:
            r = b.call('POST', '/move', serial=p['serial'], to=CHEST)
        except B.Stop as e:
            # the chest takes a drop without a word, and the bridge stops for the silence (2026-12-04 21:10:35:
            # "the server went quiet"): if the ingots left his pack, it went in; resumed
            if 'went quiet' not in str(e) or any(i['serial'] == p['serial'] for i in pack_ingots()):
                raise
            b.call('POST', '/resume')
            say('Burgers: the chest took the ingots without a word (the bridge stopped for the silence): resumed')
            continue
        if r.get('moved') is False:
            raise B.Stop(f"the ingot chest didn't take the ingots: {texts(r) or r}")
    time.sleep(0.5)
    after = total(ingots_in(b.contents(CHEST, depth=1)))
    left = total(pack_ingots())
    if left:
        raise B.Stop(f'{left} ingots stayed in his pack (the chest full?); the chest has {after}')
    return before, after


def chest_room_from(count):
    return int(CHEST_STONES / INGOT_STONES) - count


def run(trips):
    global b
    bur, _ = B.loops_running()
    if bur:
        raise B.Stop(f"Burgers' loop is running ({', '.join(bur)}): the mining agent stops and parks him first")
    B.LOG = LOG
    B.say = say
    b = B.Bur()
    castle.info = b.info
    castle.LOG = LOG
    st = B.login_resumed(b.info, b.status(), 'Burgers')
    if st.get('takenOver'):
        raise B.UserHas(f"the user has Burgers ({st['takenOver']})")
    say(f"--- ingots.py run: Burgers at {st['x']},{st['y']},{st['z']} {st['weight']}/{st['weightMax']}, mana "
        f"{st['mana']}")
    rules_on()
    moved, trip, chest = 0, 0, None
    try:
        b.call('POST', '/guard', on=0)
        reagents_ok()
        fetch_skara()
        while trips is None or trip < trips:
            if os.path.exists(STOP_FILE):
                say('asked to stop: no more trips')
                break
            to_bank()
            mana_for(TRIP_MANA)
            room = chest_room_from(chest) if chest is not None else int(CHEST_STONES / INGOT_STONES)
            got, bank_left = load(room)
            if not total(pack_ingots()):
                say('nothing to carry (the chest full, or the bank out of ingots)')
                break
            before, chest = to_chest()
            trip += 1
            moved += chest - before
            say(f'trip {trip}: {chest - before} ingots into the ingot chest (it holds {chest}); {bank_left} left in '
                f'the bank')
            if not bank_left:
                say('the bank is out of iron ingots')
                break
        if b.status()['x'] < 3000:  # in the castle: the rune back on the way out
            rune_back()
        to_bank()
        b.hide()
        say(f'FINAL: {moved} ingots carried in {trip} trips; the ingot chest holds {chest}; Burgers hidden at the '
            f'Ocllo bank, guard off')
    finally:
        rules_back()
        try:
            os.remove(STOP_FILE)
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=['run', 'stop'])
    ap.add_argument('--trips', type=int)
    a = ap.parse_args()
    os.makedirs(WORK, exist_ok=True)
    if a.command == 'stop':
        open(STOP_FILE, 'w').close()
        print('asked: no more trips after this one')
        return
    try:
        run(a.trips)
    except B.UserHas as e:
        say(f'STOPPED (the user has him): {e}')
        sys.exit(1)
    except (B.Stop, castle.Stop, uo.BridgeError) as e:
        say(f'STOPPED: {e}')
        sys.exit(1)


if __name__ == '__main__':
    main()
