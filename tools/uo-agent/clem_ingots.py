#!/usr/bin/env python3
"""Clem carries the iron ingots from Burgers' bank to the castle's ingot chest (the user, 2026-12-04: "he doesn't have
enough mana. Leave burgers at the bank and use clem. Hand them to clem so he can bring them to the castle, he has more
mana regeneration. Give the courtyard rune to clem so he'll use it and bring it back when he's done").

Burgers stays at the Ocllo bank. Each trip: Clem recalls to the bank (his "Ocllo Bank" rune); Burgers takes from his
ingot bag what Clem can carry and trades it to him (the skara rune with the first); Clem recalls on the skara rune to
the north yard, in by the north door (locked behind him), the ingots into the ingot chest (0x4058C67C, 944,2326 top).
At the end Clem puts the skara rune back in the user's chest (938 top) and waits in the tools room; Burgers hides at
the bank, guard off, his rules put back.

  python3 -I clem_ingots.py run [--trips N]
  python3 -I clem_ingots.py stop        no more trips after this one
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.expanduser('~/claude/uo-agent'))
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import uo  # noqa: E402
import burgers as B  # noqa: E402
import castle  # noqa: E402
import shovels  # noqa: E402
import tools_room  # noqa: E402
import restock  # noqa: E402
import ingots as I  # noqa: E402

LOG = I.LOG
STOP_FILE = I.STOP_FILE
CHEST, CHEST_STAND = I.CHEST, I.CHEST_STAND
MARGIN = 10
I.ALL_COLOURS = True  # the user, 2026-12-04: "bring all the ingots, not just iron"


def say(text):
    I.say('Clem run: ' + text if not text.startswith(('Burgers', 'Clem', '---', 'trip', 'FINAL')) else text)


def clem_pack_ingots():
    return I.ingots_in(shovels.call('GET', '/contents', serial=shovels.status()['backpack']['serial'], depth=1)['items'])


def clem_room():
    st = shovels.status()
    return int((st['weightMax'] - MARGIN - st['weight']) / I.INGOT_STONES)


def recall_regs():
    """Recall's reagents anywhere in his pack (loose ones count: 2026-12-04 the user's bought reagents were loose and
    shovels.recall_reagents, which reads only his reagent bag, said 0)."""
    def flat(items):  # deeper levels come nested under each container's 'items'
        for i in items:
            yield i
            yield from flat(i.get('items') or [])
    items = list(flat(shovels.call('GET', '/contents', serial=shovels.status()['backpack']['serial'], depth=3)['items']))
    return {name: sum(i.get('amount') or 1 for i in items if int(i['graphic'], 16) == g)
            for g, name in shovels.RECALL_REAGENTS.items()}


CHEST_OUT = set()
_restock_say = restock.say


def _say_and_note(text):
    """restock's own log line, and the reagents the entrance chest turned out to have none of while topping him up."""
    if text.startswith('the chest has no '):
        CHEST_OUT.add(text[len('the chest has no '):])
    _restock_say(text)


restock.say = _say_and_note


def entrance_chest_out():
    """The reagents the user's entrance chest (938 2nd) had none of at his last top-up there."""
    out = sorted(CHEST_OUT)
    CHEST_OUT.clear()
    return out


def no_table(e):
    # the user took the lockdown table away for Burgers (2026-12-04): the top-up's finish.py can't lock it down
    return 'table may still be aside' in str(e) or 'table is not on the ground' in str(e)


def refill():
    """Clem's reagents topped up (any below 25), the entrance chest itself from the other chests if it runs short."""
    try:
        shovels.castle_call(shovels.refill_reagents)
    except (shovels.Stop, castle.Stop) as e:
        if not no_table(e):
            raise
        say("the entrance chest top-up is done; only its last step, locking the user's table, had nothing to lock")
        shovels.castle_call(shovels.refill_reagents)


def topup(why):
    try:
        shovels.castle_call(shovels.topup_entrance_chest, why)
    except (shovels.Stop, castle.Stop) as e:
        if not no_table(e):
            raise
        say("the entrance chest top-up is done; only its last step, locking the user's table, had nothing to lock")


def clem_to_bank(kit):
    st = shovels.status()
    if B.cheb((st['x'], st['y']), B.CLEM_LANDS) <= B.BANK_NEAR:
        return st
    if st['mana'] < 22:
        shovels.meditate(30)
    st = shovels.castle_call(castle.recall, kit['bank'], 'the Ocllo bank')
    if B.cheb((st['x'], st['y']), B.CLEM_LANDS) > B.BANK_NEAR:
        raise B.Stop(f"Clem's bank rune put him at {st['x']},{st['y']}")
    return st


def clem_drop_in_chest():
    st = shovels.castle_call(castle.recall, shovels.SKARA_RUNE, 'skara (the castle north yard)')
    if not shovels.in_north_yard(st):
        raise B.Stop(f"the skara rune put Clem at {st['x']},{st['y']},{st['z']}, not in the north yard")
    shovels.go_in_north()
    shovels.castle_call(castle.step, CHEST_STAND, 'get to the ingot chest')
    shovels.call('POST', '/open', serial=CHEST)
    before = I.total(I.ingots_in(shovels.call('GET', '/contents', serial=CHEST, depth=1)['items']))
    for p in clem_pack_ingots():
        try:
            shovels.call('POST', '/move', serial=p['serial'], to=CHEST)
        except Exception as e:  # the chest takes a drop without a word: the bridge stops for the silence
            if 'went quiet' not in str(e) or any(i['serial'] == p['serial'] for i in clem_pack_ingots()):
                raise
            uo.call(shovels.info, 'POST', '/resume')
            say('Clem: the chest took the ingots without a word (the bridge stopped for the silence): resumed')
    time.sleep(0.5)
    after = I.total(I.ingots_in(shovels.call('GET', '/contents', serial=CHEST, depth=1)['items']))
    if clem_pack_ingots():
        raise B.Stop(f'ingots stayed in his pack; the chest has {after}')
    return before, after


def run(trips):
    bur, _ = B.loops_running()
    if bur:
        raise B.Stop(f"Burgers' loop is running ({', '.join(bur)})")
    B.LOG = LOG
    B.say = say
    st = B.setup_clem()
    b = B.Bur()
    I.b = b
    bst = B.login_resumed(b.info, b.status(), 'Burgers')
    if bst.get('takenOver'):
        raise B.UserHas(f"the user has Burgers ({bst['takenOver']})")
    if not b.at_bank(bst):
        raise B.Stop(f"Burgers isn't at the Ocllo bank ({bst['x']},{bst['y']})")
    say(f"--- clem_ingots.py run: Clem at {st['x']},{st['y']} {st['weight']}/{st['weightMax']} mana {st['mana']}; "
        f"Burgers at the bank")
    kit = shovels.find_kit({})
    if not kit['bank']:
        raise B.Stop('Clem has no "Ocllo Bank" rune')
    B.burgers_rules_for_bank()
    trip, moved, chest, rune_given = 0, 0, None, False
    try:
        b.call('POST', '/guard', on=0)
        held = I.total(clem_pack_ingots())
        if held:  # a run stopped with ingots in his pack (2026-12-04: out of reagents at the bank): those first
            regs = recall_regs()
            if min(regs.values()) < 1:
                raise B.Stop(f'Clem holds {held} ingots but has no Recall reagents: {regs}')
            say(f'Clem holds {held} ingots from the last run: straight to the chest')
            before, chest = clem_drop_in_chest()
            moved += chest - before
            rune_given = True
        st = shovels.status()
        if not rune_given and not shovels.find_kit({})['rune']:
            # a new run with the rune already back in the user's chest: Clem takes it from there
            if not castle.inside((st['x'], st['y'])) and not tools_room.in_room((st['x'], st['y'])):
                raise B.Stop("the skara rune isn't with Clem and he's not in the castle to fetch it")
            shovels.castle_call(shovels.to_user_chest)
            shovels.call('POST', '/move', serial=shovels.SKARA_RUNE, to=shovels.status()['backpack']['serial'])
            if not shovels.find_kit({})['rune']:
                raise B.Stop("the skara rune didn't come out of the user's chest")
            say("Clem took the skara rune from the user's chest")
            rune_given = True
        while trips is None or trip < trips:
            if os.path.exists(STOP_FILE):
                say('asked to stop: no more trips')
                break
            # reagents before every trip out (the user, 2026-12-04: "You're supposed to check for reagents way
            # before you end up running out"): any below 25 topped up at the castle chest while he's inside
            st = shovels.status()
            if castle.inside((st['x'], st['y'])) or tools_room.in_room((st['x'], st['y'])):
                refill()
                out = entrance_chest_out()
                if out:  # the user, 2026-12-04: "you need to look for more bloodmoss if the chest is out"
                    topup('no ' + ', '.join(out))
                    refill()
            regs = recall_regs()
            if min(regs.values()) < 2:
                raise B.Stop(f'Clem has too few Recall reagents for the trip there and back: {regs}')
            b.bank()
            b.open(I.INGOT_BAG)
            in_bank = I.total(I.ingots_in(b.contents(I.INGOT_BAG, depth=1)))
            if not in_bank:
                say('the bank is out of ingots')
                break
            clem_to_bank(kit)
            room = clem_room()
            b.bank()
            b.open(I.INGOT_BAG)
            piles = sorted(I.ingots_in(b.contents(I.INGOT_BAG, depth=1)), key=lambda i: -(i.get('amount') or 1))
            in_bank = I.total(piles)
            bst = b.status()
            bur_room = int((bst['weightMax'] - MARGIN - bst['weight']) / I.INGOT_STONES)
            want = min(room, bur_room, in_bank)
            if want <= 0:
                say(f'nothing to carry: {in_bank} in the bank, Clem has room for {room}')
                break
            got = 0
            for p in piles:
                if got >= want:
                    break
                n = min(p.get('amount') or 1, want - got)
                b.call('POST', '/move', serial=p['serial'], to=b.pack(), amount=n)
                got += n
            time.sleep(0.5)
            give = [p['serial'] for p in I.pack_ingots()]
            if not rune_given and I.skara_in_pack():
                give.append(I.SKARA)
            B.trade(b, give, [])
            rune_given = rune_given or I.SKARA in give
            if I.total(clem_pack_ingots()) < got:
                raise B.Stop(f'after the trade Clem has {I.total(clem_pack_ingots())} ingots of {got}')
            say(f'Burgers gave Clem {got} ingots' + (' and the skara rune' if I.SKARA in give else ''))
            b.hide()
            before, chest = clem_drop_in_chest()
            trip += 1
            moved += chest - before
            say(f'trip {trip}: {chest - before} ingots into the ingot chest (it holds {chest}); {in_bank - got} left '
                f'in the bank')
            if in_bank - got <= 0:
                say('the bank is out of ingots')
                break
        st = shovels.status()
        if not castle.inside((st['x'], st['y'])) and not tools_room.in_room((st['x'], st['y'])):
            if B.cheb((st['x'], st['y']), B.CLEM_LANDS) <= B.BANK_NEAR:
                shovels.castle_call(castle.recall, shovels.SKARA_RUNE, 'skara (the castle north yard)')
                shovels.go_in_north()
        try:
            shovels.cleanup({})  # the skara rune back in the user's chest, then the tools room
        except castle.Stop as e:
            if 'table is not on the ground' not in str(e):
                raise
            # the user took the lockdown table away for Burgers (2026-12-04): nothing to lock behind him
            say("the user's table is gone (taken away for Burgers): Clem stays inside, nothing to lock down")
        b.hide()
        say(f'FINAL: {moved} ingots carried by Clem in {trip} trips; the ingot chest holds {chest}; the skara rune is '
            f"back in the user's chest; Clem in the tools room; Burgers hidden at the Ocllo bank, guard off")
    finally:
        B.burgers_rules_back()
        try:
            os.remove(STOP_FILE)
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=['run', 'stop'])
    ap.add_argument('--trips', type=int)
    a = ap.parse_args()
    if a.command == 'stop':
        open(STOP_FILE, 'w').close()
        print('asked: no more trips after this one')
        return
    try:
        run(a.trips)
    except B.UserHas as e:
        say(f'STOPPED (the user has him): {e}')
        sys.exit(1)
    except (B.Stop, castle.Stop, shovels.Stop, uo.BridgeError) as e:
        say(f'STOPPED: {e}')
        sys.exit(1)


if __name__ == '__main__':
    main()
