#!/usr/bin/env python3
"""Every reagent in the floor crate by the entrance tables (0x40830DE3 at 936,2335, Magery's supply) into the user's
personal reagent chest by the forge (2327 2nd, 0x4059020A), each onto its own pile there (the user, 2026-12-04: "all of
the reagents that are in this crate next to me, I want you to put them away into my reagent chest please" ... "My
personal reagent chest by the forge"). Clem carries as much as he can each walk. The crate's other things stay.

  python3 -I reagent_crate.py
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import uo  # noqa: E402
import castle_site  # noqa: E402
import tools_room  # noqa: E402
import reagents_topup as R  # noqa: E402

CRATE = '0x40830DE3'
CHEST = R.FROM  # the user's personal reagent chest by the forge
STONES = 0.1
MARGIN = 10
LOG = os.path.expanduser('~/claude/uo-agent-work/castle/reagent-crate.log')


def say(text):
    line = time.strftime('%Y-%m-%d %H:%M:%S ') + text
    print(line, flush=True)
    with open(LOG, 'a') as fh:
        fh.write(line + '\n')


def counts(piles):
    have = {g: 0 for g in R.REAGENTS}
    for p in piles:
        have[p['graphic']] += p.get('amount', 1)
    return have


def show(have):
    return ', '.join(f'{R.REAGENTS[g]} {n}' for g, n in have.items() if n) or 'none'


def in_pack(info, serial):
    pack = uo.call(info, 'GET', '/status')['backpack']['serial']
    return any(i['serial'] == serial for i in uo.call(info, 'GET', '/contents', serial=pack, depth=1)['items'])


def move(info, serial, **kw):
    """A drop the server takes without a word stops the bridge for the silence: checked, then resumed."""
    try:
        uo.call(info, 'POST', '/move', serial=serial, **kw)
    except uo.BridgeError as e:
        if 'went quiet' not in e.message:
            raise
        time.sleep(0.5)
        if kw.get('to') != uo.call(info, 'GET', '/status')['backpack']['serial'] and in_pack(info, serial):
            raise
        uo.call(info, 'POST', '/resume')


def main():
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    tools_room.setup(uo.find_bridge('Clem'))
    info = tools_room.info
    tools_room.OFF_LIMITS = set(uo.call(info, 'GET', '/rules').get('offLimits', []))
    R.say = say
    mover = castle_site.install(uo, info, say)
    pack = uo.call(info, 'GET', '/status')['backpack']['serial']
    start = None
    moved = {g: 0 for g in R.REAGENTS}
    walk = 0
    # loose reagent piles in his pack (not in his reagent bag) are a load from a run that stopped: those first
    carried = [(i['serial'], i['graphic'], i.get('amount', 1))
               for i in uo.call(info, 'GET', '/contents', serial=pack, depth=1)['items'] if i['graphic'] in R.REAGENTS]
    if carried:
        say('carrying from the last run: ' + ', '.join(f'{R.REAGENTS[g]} {n}' for _, g, n in carried))
        deliver(info, mover, carried, moved)
    while True:
        mover.walk_near(info, CRATE)
        crate = R.piles(CRATE)
        have = counts(crate)
        if start is None:
            start = dict(have)
            say(f'the crate: {show(have)}')
        if not crate:
            break
        st = uo.call(info, 'GET', '/status')
        room = int((st['weightMax'] - MARGIN - st['weight']) / STONES)
        if room <= 0:
            raise SystemExit(f"STOPPED: Clem can't carry any more ({st['weight']}/{st['weightMax']})")
        carried = []
        for p in sorted(crate, key=lambda p: -p.get('amount', 1)):
            if room <= 0:
                break
            n = min(room, p.get('amount', 1))
            spot = (40 + 14 * (len(carried) % 8), 80 + 10 * (len(carried) // 8))
            move(info, p['serial'], to=pack, x=spot[0], y=spot[1],
                 **({'amount': n} if n < p.get('amount', 1) else {}))
            carried.append((p['serial'], p['graphic'], n))
            room -= n
        walk += 1
        say(f'walk {walk}: carrying ' + ', '.join(f'{R.REAGENTS[g]} {n}' for _, g, n in carried))
        deliver(info, mover, carried, moved)
    after = counts(R.piles(CHEST))
    say(f'FINAL: moved from the crate into the forge chest: {show(moved)}')
    say('the forge chest now: ' + ', '.join(f'{R.REAGENTS[g]} {after[g]}' for g in R.REAGENTS))


def deliver(info, mover, carried, moved):
    mover.walk_near(info, CHEST)
    there = {}
    for p in R.piles(CHEST):
        if p['graphic'] not in there or p.get('amount', 1) > there[p['graphic']].get('amount', 1):
            there[p['graphic']] = p
    for serial, g, n in carried:
        if g in there:
            move(info, serial, to=there[g]['serial'])  # onto its pile (in the backpack inside the chest)
        else:
            move(info, serial, to=CHEST)
            there[g] = {'serial': serial}
            say(f'{R.REAGENTS[g]}: no pile in the chest yet, a new one')
        if in_pack(info, serial):
            raise SystemExit(f"STOPPED: the chest didn't take the {R.REAGENTS[g]} ({n}): still in Clem's pack")
        moved[g] += n


if __name__ == '__main__':
    main()
