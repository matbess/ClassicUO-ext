#!/usr/bin/env python3
"""Three characters train together at the castle (MAGERY.md): Icepick raises Magery by casting at Bananas, Bananas
raises Resisting Spells from being hit, Eval Int on Machete and (until his Dex is 35) Snooping on Machete's pack,
and Machete bandages Bananas. Needs bridge 16 (build cuo-agent35): spells and skills aimed at the user's own
characters ("aimAt"), and stats with their locks.

  python3 -I magery.py run [--to 100] [--scrolls tested|ordered|useful] [--heal-at 60] [--stop-at 45] [--meditate-to 55]
  python3 -I magery.py stop      everyone stops after the action they are on; the command waits
  python3 -I magery.py report    casts, results, damage per spell, gains
  python3 -I magery.py rules     put the three rules files into the client

The user's plan (2026-11-28; their Razor macro magery-leveling.macro): below 62.7 Magery Lightning (mandrake root,
sulfurous ash), below 82.9 Energy Bolt (black pearl, nightshade), then Flamestrike (sulfurous ash, spider's silk), one
of each reagent loaded from the crate on the floor (936,2335) before each cast, like Razor's restock agents; the scroll
piles on the floor next to him first. Icepick never casts while Bananas has `--stop-at` hits or fewer; Machete starts
a bandage on Bananas at `--heal-at` hits or fewer. Bananas alternates Eval Int on Machete and snooping Machete's pack
until his Dex is 35, then his Dex is locked and the snooping stops.

Scrolls (the user: a scroll counts two circles lower, so it succeeds more and teaches less): `useful` uses a pile
only while Icepick's Magery is inside the range where that scroll can still fail (Energy Bolt below 62.9,
Flamestrike from 37.1 to 77.1; Lightning only below 34.3), Energy Bolt first; `ordered` uses Lightning, Energy Bolt,
then Flamestrike piles to the end, as the user first said. Then the spells.

Everyone stops when: Magery reaches --to; any of the three is taken over by the user (nothing more is sent to
anyone); Bananas dies or goes out of reach; Machete's loop stops (Icepick never casts without a healer); the
reagents for the spell run out. A world save is waited out; the nightly reboot (about 04:15) is waited out and the
loop carries on when all three are back. Logs to ~/claude/uo-agent-work/magery/magery.log, state in state.json.
"""
import argparse
import json
import os
import shutil
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import uo  # noqa: E402

HERE = os.path.dirname(os.path.realpath(__file__))
WORK = os.path.expanduser('~/claude/uo-agent-work/magery')
LOG = os.path.join(WORK, 'magery.log')
STATE = os.path.join(WORK, 'state.json')
PID = os.path.join(WORK, 'magery.pid')
STOP_FILE = os.path.join(WORK, 'stop')

CASTER, TARGET, HEALER = 'Icepick', 'Bananas', 'Machete'
CRATE = '0x40830DE3'        # the reagent crate on the floor at 936,2335, a tile north of Icepick
BRIDGE = 16

MAGERY, RESIST, EVAL, SNOOP, MEDITATION, HEALING = 25, 26, 16, 28, 46, 17
DEX_TO = 35                 # the user, 2026-11-28: snooping until Dex 35, then lock Dex there
SKILL_CAP = 700.0            # the skills total on this server (Icepick at 700.0, 2026-11-29)
INT_TO = 90                 # the user, 2026-11-28: "When int gets to 90 lock it" (Bananas, from Eval Int)

REAGENTS = {'mandrake root': 0x0F86, 'sulfurous ash': 0x0F8C, 'black pearl': 0x0F7A, 'nightshade': 0x0F88,
            "spider's silk": 0x0F8D}
# name: (spell number, mana, reagents, scroll graphic, scroll circle as a scroll (two lower), the macro's top)
SPELLS = {
    'Lightning': (30, 11, ('mandrake root', 'sulfurous ash'), 0x1F4A),
    'Energy Bolt': (42, 20, ('black pearl', 'nightshade'), 0x1F56),
    'Flamestrike': (51, 40, ('sulfurous ash', "spider's silk"), 0x1F5F),
}
# the macro's levels: Lightning below 62.7, Energy Bolt below 82.9, then Flamestrike
SPELL_BY_LEVEL = ((62.7, 'Lightning'), (82.9, 'Energy Bolt'), (999, 'Flamestrike'))
# where a scroll can still fail, so it can teach (the standard T2A difficulty: circle c, 0-based, as c-2 for a
# scroll; chance from 100/7*c - 20 to 100/7*c + 20): Lightning (4th) as 2nd, Energy Bolt (6th) as 4th, Flamestrike
# (7th) as 5th
SCROLL_RANGE = {'Lightning': (-5.7, 34.3), 'Energy Bolt': (22.9, 62.9), 'Flamestrike': (37.1, 77.1)}
# 'none': spells only (the user, 2026-11-28, putting the rest down: "I want to save them for spellbooks")
SCROLL_ORDER = {'none': (), 'useful': ('Energy Bolt', 'Flamestrike', 'Lightning'),
                'ordered': ('Lightning', 'Energy Bolt', 'Flamestrike'),
                'tested': ('Lightning', 'Energy Bolt', 'Flamestrike')}
# the user, 2026-11-28: "test out 20 lightning scrolls first so we learn if there's any gains. If there are gains then
# just use them all, if not then skip to energy bolt" (--scrolls tested, the default; then every pile in order)
LIGHTNING_TEST = 20

FIZZLE = 'fizzles'
NOT_NOW = ('already casting', 'must wait', 'not yet recovered',
           'not damaged',  # he healed to full between the look and the bandage (2026-11-28)
           'world save')  # a world save began as the bandage went on (2026-11-30 17:29)
TOO_FAR = ('too far', 'walk closer', 'cannot be seen', 'out of sight')
CAST_RANGE = 10  # Bananas within this of Icepick (the bridge's /target and /cast allow 12)
EVAL_DELAY = 10.0  # s between Eval Int uses (measured 2026-11-28)
MUST_BE_IN_PACK = ('must be in your pack', 'must be in your backpack')
NO_MANA = 'insufficient mana'
NO_REAGENTS = 'more reagents'
BANDAGE_BEGUN = 'you begin applying the bandages'
BANDAGE_ENDED = ('you finish applying the bandages', 'barely help', 'that being is not damaged',
                 'did not stay close enough', 'you heal what little damage', 'too far away', 'cannot be seen',
                 'bandages can not be used', 'bandages cannot be used', 'you cannot heal', 'you cannot use',
                 'you have cured', 'failed to cure', 'you apply the bandages', 'healed')
BANDAGE_TIMEOUT = 20
SNOOP_FAILED = 'failed to peek'

LOCK = threading.Lock()
STOPPING = threading.Event()
# set while Icepick holds his casts for Bananas to be healed back up: Machete bandages until then, not only at --heal-at
HOLDING = threading.Event()
WHY = []                    # the first reason anyone stopped


class Stop(Exception):
    pass


class Lost(Exception):
    """A bridge stopped answering (the nightly reboot logs everyone out for about four minutes)."""


def say(text):
    line = time.strftime('%Y-%m-%d %H:%M:%S ') + text
    with LOCK:
        print(line, flush=True)
        with open(LOG, 'a', encoding='utf-8') as fh:
            fh.write(line + '\n')


def stop_all(why, lost=False):
    with LOCK:
        if not WHY:
            WHY.append((why, lost))
    STOPPING.set()


def load_state():
    try:
        with open(STATE, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_state(state):
    with LOCK:
        with open(STATE + '.tmp', 'w', encoding='utf-8') as fh:
            json.dump(state, fh, indent=1)
        os.replace(STATE + '.tmp', STATE)


def install_rules():
    for char in (CASTER, TARGET, HEALER):
        shutil.copyfile(os.path.join(HERE, 'rules', f'rules-{char}-magery.json'),
                        os.path.join(uo.AGENT_DIR, f'rules-{char}.json'))


def restore_rules():
    """Each character's usual rules back, where he has some (Icepick: mining's; mine.py writes them anyway)."""
    for char in (CASTER, TARGET, HEALER):
        usual = os.path.join(HERE, 'rules', f'rules-{char}.json')
        if os.path.exists(usual):
            shutil.copyfile(usual, os.path.join(uo.AGENT_DIR, f'rules-{char}.json'))


class Char:
    """One character's bridge, with the stops every tool makes: the user taking over, a lost bridge, a world save."""

    def __init__(self, name):
        self.name = name
        self.info = uo.find_bridge(name)

    def call(self, method, endpoint, **params):
        for _ in range(3):
            if method == 'POST' and STOPPING.is_set():
                raise Stop('stopping')
            try:
                return uo.call(self.info, method, endpoint, **params)
            except uo.TakenOver as e:
                stop_all(f'the user took {self.name} over ({e.message}); only they hand him back')
                raise Stop(e.message)
            except uo.BridgeError as e:
                if e.code == 0:
                    stop_all(f'lost {self.name}\'s bridge ({e.message})', lost=True)
                    raise Lost(e.message)
                if e.code == 503:
                    # the game didn't answer the bridge for a moment (2026-11-30 19:45: all three fine 5 s later)
                    say(f'{self.name}: the game did not respond ({e.message}); trying again in 5 s')
                    time.sleep(5)
                    continue
                if e.code == 423 and uo.wait_out_world_save(self.info, e):
                    say(f'{self.name}: waited out a world save')
                    continue
                raise
        raise Stop(f'{self.name}: {endpoint} refused three times')

    def status(self):
        return self.call('GET', '/status')

    def skill(self, sid):
        for s in self.call('GET', '/skills')['skills']:
            if s.get('id') == sid:
                return s
        raise Stop(f'{self.name} has no skill {sid}')

    def capped(self, sid):
        """Why this skill can't gain now, or None: its lock isn't up, or the skills total 700 (this server's cap) and
        none set to go down has points to give (the user, 2026-11-29: Magery locked at 700 for 58 minutes until they
        set Hiding down; "make it stop if that ever happens so we don't just waste reagents")."""
        skills = self.call('GET', '/skills')['skills']
        me = next((x for x in skills if x.get('id') == sid), None)
        if me is None:
            raise Stop(f'{self.name} has no skill {sid}')
        if me.get('lock') != 'up':
            return f'{self.name}: {me["name"]} is set to {me.get("lock")}, not up'
        total = round(sum(x.get('base', 0) for x in skills), 1)
        if total >= SKILL_CAP and not any(x.get('lock') == 'down' and x.get('base', 0) > 0 for x in skills):
            return (f'{self.name}: skills total {total} (the cap is {SKILL_CAP}) and none is set to go down, '
                    f'so {me["name"]} can\'t gain: set a skill down')
        return None

    def messages_after(self, after):
        return self.call('GET', '/messages', after=after)['messages']


def aim_with_cursor(char, start, target, **params):
    """Bring the cursor up (a scroll double-clicked, a skill used), then aim it at `target` with /target.

    A /use or /skill with target= checks a character as a bandage patient, 2 tiles; /target checks the rules'
    "aimAt" at spell range (12) and never halts the bridge when the answer is only the target's own words (Eval
    Int: Machete says "You cannot quite judge his mental abilities", which halted Bananas' bridge twice on
    2026-11-28). Returns one answer with the messages of both steps; no cursor means the server said why."""
    r = char.call('POST', start, **params)
    if not r.get('targeting'):
        # a scroll answers with the spell's words first and its cursor about 1.2 s later (2026-11-28: the next
        # double-click cancelled it): wait for the cursor (reads, unpaced) while the words say it's coming
        # his own spell words only: Bananas' Eval Int answer once held Icepick's "Corp Por" (2026-11-29 20:27)
        if not any(m.get('type') == 'Spell' and m.get('from') == char.name for m in r.get('messages', [])):
            return r
        end = time.time() + 4
        while time.time() < end and not char.status().get('targeting'):
            time.sleep(0.1)
        if not char.status().get('targeting'):
            raise Stop(f'{char.name}: the spell words came but no target cursor within 4 s')
    r2 = char.call('POST', '/target', serial=target)
    r2['messages'] = r.get('messages', []) + r2.get('messages', [])
    return r2


def texts(answer):
    return ' | '.join(m['text'] for m in answer.get('messages', []))


# ---------------------------------------------------------------- Machete: bandages on Bananas

def healer(machete, bananas, heal_at, state):
    target = bananas.status()['serial']
    while not STOPPING.is_set():
        hits = bananas.status()
        if hits['dead']:
            stop_all(f'{TARGET} died')
            return
        if hits['hits'] > heal_at and not (HOLDING.is_set() and hits['hits'] < hits['hitsMax']):
            time.sleep(0.2)
            continue
        bandages = find_bandages(machete)
        if not bandages:
            stop_all(f'{HEALER} has no bandages left (pack or within reach)')
            return
        try:
            r = machete.call('POST', '/use', serial=bandages, target=target)
        except uo.BridgeError as e:
            stop_all(f'{HEALER} could not bandage: {e}')
            return
        said = texts(r)
        if BANDAGE_BEGUN not in said.lower():
            if any(w in said.lower() for w in NOT_NOW):
                time.sleep(0.5)
                continue
            stop_all(f'{HEALER}: the bandage did not start ({said or "no answer"})')
            return
        start, before = time.time(), hits['hits']
        after = max([m['id'] for m in r.get('messages', [])] or [0])
        end = ''
        while not end and time.time() - start < BANDAGE_TIMEOUT:
            time.sleep(0.25)
            for m in machete.messages_after(after):
                after = max(after, m['id'])
                if any(w in m['text'].lower() for w in BANDAGE_ENDED):
                    end = m['text']
        # never a second bandage on top of one that hasn't ended (the user, 2026-11-28: "make sure he doesn't try to
        # bandage again until the previous bandage attempt is complete"); a bandage is long over 20 s on, so with no
        # end message he just carries on (the user: "I want this to keep going so I don't have to intervene")
        now = bananas.status()['hits']
        state['bandages'] = state.get('bandages', 0) + 1
        say(f'{HEALER}: bandage {state["bandages"]} on {TARGET} at {before} hits: {end or "no end message"} '
            f'after {time.time() - start:.1f} s; {TARGET} now {now}')


def find_bandages(machete):
    st = machete.status()
    for it in machete.call('GET', '/contents', serial=st['backpack']['serial'], depth=1).get('items', []):
        if it['graphic'].lower() == '0x0e21':
            return it['serial']
    for it in machete.call('GET', '/nearby', range=2).get('items', []):
        if it.get('graphic', '').lower() == '0x0e21' and it.get('distance', 9) <= 2:
            return it['serial']
    return None


# ---------------------------------------------------------------- Bananas: Eval Int and snooping on Machete

def trainee(bananas, machete, state, snoop=True):
    """Eval Int on Machete whenever the server's skill delay allows it; Snooping his pack in between (Dex < 35).

    Eval Int can only be used about every 10 s (2026-11-28: "You must wait a few moments to use another skill" for
    the tries 2.5, 5 and 7.5 s after one, a cursor again at 10 s). Retrying it sooner is wasted, and once the server
    didn't answer a too-early try at all, which halted Bananas' bridge ("the server went quiet"). So the next Eval Int
    waits for the delay, and the snoops (opening a container is no skill use) fill the gap."""
    target = machete.status()['serial']
    pack = machete.status()['backpack']['serial']
    eval_at = 0.0
    while not STOPPING.is_set():
        st = bananas.status()
        snooping = snoop and st['dex'] < DEX_TO
        if st['dex'] >= DEX_TO and st.get('dexLock') != 'locked' and 'dexLocked' not in state:
            r = bananas.call('POST', '/statlock', stat='dex', lock='locked')
            state['dexLocked'] = r.get('set')
            say(f'{TARGET}: Dex {st["dex"]}: snooping stopped; Dex lock ' +
                ('set to locked' if r.get('set') else f'NOT confirmed by the server (shows {r.get("lock")}): '
                 'the user should lock it'))
        if st['int'] >= INT_TO and st.get('intLock') != 'locked' and 'intLocked' not in state:
            r = bananas.call('POST', '/statlock', stat='int', lock='locked')
            if not r.get('set'):
                # the user, 2026-11-28: "if the server doesn't allow it then stop. I want it locked at 90"
                stop_all(f'{TARGET}: Int {st["int"]}: the server did not confirm the Int lock (shows {r.get("lock")})')
                return
            state['intLocked'] = True
            say(f'{TARGET}: Int {st["int"]}: Int lock set to locked')
        try:
            if time.time() >= eval_at:
                r = aim_with_cursor(bananas, '/skill', target, id=EVAL, cursor=1)
                if 'must wait' in texts(r).lower():
                    eval_at = time.time() + 2
                else:
                    eval_at = time.time() + EVAL_DELAY
                    state['evals'] = state.get('evals', 0) + 1
            elif snooping:
                r = bananas.call('POST', '/open', serial=pack)
                key = 'failed' if SNOOP_FAILED in texts(r).lower() else 'peeked'
                state.setdefault('snoops', {})[key] = state.setdefault('snoops', {}).get(key, 0) + 1
            else:
                STOPPING.wait(max(0.0, eval_at - time.time()))
        except uo.BridgeError as e:
            if e.code == 409 and not any(w in str(e).lower() for w in TOO_FAR):
                time.sleep(0.5)
                continue
            stop_all(f'{TARGET}: {e}')
            return


# ---------------------------------------------------------------- Icepick: the casting

def lightning_scrolls_teach(state):
    """--scrolls tested: True while the test is under way or it found a gain, False once 20 gave none."""
    c = state.get('casts', {}).get('Lightning scroll', {})
    return c.get('n', 0) < LIGHTNING_TEST or c.get('gains', 0) > 0


def choose(magery, piles, plan, state):
    """(spell name, scroll serial or None) for this Magery value."""
    for name in SCROLL_ORDER[plan]:
        serial = piles.get(name)
        if not serial:
            continue
        if plan == 'tested' and name == 'Lightning' and not lightning_scrolls_teach(state):
            continue
        lo, hi = SCROLL_RANGE[name]
        if plan in ('ordered', 'tested') or lo < magery < hi:
            return name, serial
    for top, name in SPELL_BY_LEVEL:
        if magery < top:
            return name, None


def scroll_piles(icepick):
    """The scrolls by spell: (serial, in_pack). Those in his pack first, else a pile lying within reach.

    A scroll is used from his pack (the user, 2026-11-28: "I picked up all 75 lightning scrolls because I guess they
    have to be in my backpack to use scrolls"); a pile still on the floor is moved into it when its turn comes."""
    piles = {}
    for it in pack_items(icepick)[1]:
        for name, (_, _, _, graphic) in SPELLS.items():
            if int(it.get('graphic', '0x0'), 16) == graphic:
                piles[name] = (it['serial'], True)
    for it in icepick.call('GET', '/nearby', range=2).get('items', []):
        for name, (_, _, _, graphic) in SPELLS.items():
            if int(it.get('graphic', '0x0'), 16) == graphic and it.get('distance', 9) <= 2 and name not in piles:
                piles[name] = (it['serial'], False)
    return piles


def pack_items(icepick):
    st = icepick.status()
    return st['backpack']['serial'], icepick.call('GET', '/contents', serial=st['backpack']['serial'], depth=1).get('items', [])


def load_reagents(icepick, names, quiet=0):
    """One of each reagent in his pack, from the crate (Razor's restock agent with amount 1)."""
    pack, items = pack_items(icepick)
    have = {int(it['graphic'], 16) for it in items}
    for name in names:
        graphic = REAGENTS[name]
        if graphic in have:
            continue
        crate = icepick.call('GET', '/contents', serial=CRATE, depth=1).get('items', [])
        if not crate:
            # the client only knows what's inside once it has been opened since logging in
            icepick.call('POST', '/open', serial=CRATE)
            crate = icepick.call('GET', '/contents', serial=CRATE, depth=1).get('items', [])
        pile = next((it for it in crate if int(it['graphic'], 16) == graphic), None)
        if pile is None:
            # 2026-11-29 20:24: no black pearl in the list for a moment, then a new pile of 4661 (new serial) was
            # there: a pile being added to or restacked. Open the crate again and look once more before stopping.
            # 2026-11-30 04:19, just after the nightly reboot: the client listed 4 of the crate's piles; the spider's
            # silk only showed up a while after the crate was opened again. So open it and look for up to 15 s.
            icepick.call('POST', '/open', serial=CRATE)
            end = time.time() + 15
            while pile is None and time.time() < end:
                time.sleep(1)
                crate = icepick.call('GET', '/contents', serial=CRATE, depth=1).get('items', [])
                pile = next((it for it in crate if int(it['graphic'], 16) == graphic), None)
        if pile is None:
            raise Stop(f'the crate has no {name} left')
        try:
            r = icepick.call('POST', '/move', serial=pile['serial'], to=pack, amount=1)
        except uo.BridgeError as e:
            # 2026-11-29 20:23: the server didn't answer one drop of a Black Pearl into the pack (it got there), and
            # the bridge stopped on the silence. A small hiccup (the user: keep going): resume and look again.
            if e.code != 423 or 'went quiet' not in str(e) or quiet >= 3:
                raise
            time.sleep(1)
            icepick.call('POST', '/resume')
            say(f'{CASTER}: the server went quiet after a reagent drop; resumed')
            return load_reagents(icepick, names, quiet + 1)
        if not r.get('moved'):
            raise Stop(f'{name} would not move from the crate: {texts(r)}')


def meditate(icepick, want):
    """Meditation until mana is at least `want` (Meditation 100: it rarely fails)."""
    last_try = 0
    while not STOPPING.is_set():
        st = icepick.status()
        if st['mana'] >= min(want, st['manaMax']):
            return
        if time.time() - last_try > 6:
            last_try = time.time()
            try:
                icepick.call('POST', '/skill', id=MEDITATION)
            except uo.BridgeError as e:
                if e.code != 409:
                    raise Stop(f'meditation: {e}')
        time.sleep(0.5)


def caster(icepick, bananas, args, state):
    target = bananas.status()['serial']
    last_magery = icepick.skill(MAGERY)
    busy = 0
    need_full = False
    while not STOPPING.is_set():
        if os.path.exists(STOP_FILE):
            os.remove(STOP_FILE)
            stop_all('asked to stop')
            return
        why = icepick.capped(MAGERY)
        if why:
            stop_all(why)
            return
        sk = icepick.skill(MAGERY)
        if sk['base'] >= args.to:
            stop_all(f'DONE: Magery {sk["base"]} (shown {sk["value"]})')
            return
        name, scroll = choose(sk['value'], scroll_piles(icepick), args.scrolls, state)
        spell, mana, reagents, graphic = SPELLS[name]
        if not scroll:
            load_reagents(icepick, reagents)
        want = icepick.status()['manaMax'] if args.meditate_to == 'full' else int(args.meditate_to)
        # the macro: cast at 55 mana or more, otherwise meditate (and never below the spell's own cost)
        if icepick.status()['mana'] < max(want, mana):
            meditate(icepick, max(want, mana))
        # never while Bananas is low: at --stop-at or under, hold every cast until his hits are back up to
        # --resume-at (full by default), meditating meanwhile (the user, 2026-11-28: "you're supposed to hold your
        # casts until his HP is back up. Forget about the bandages, watch his HP.")
        holding = False
        while not STOPPING.is_set():
            b = bananas.status()
            if b['dead']:
                stop_all(f'{TARGET} died')
                return
            back_up = b['hitsMax'] if args.resume_at == 'full' else int(args.resume_at)
            # held also when the last cast took him to the line, even if Machete has already lifted him over it
            # (2026-11-28: 41, bandaged to 70, and Icepick cast at 70)
            if b['hits'] <= args.stop_at or need_full:
                holding = True
                HOLDING.set()
            if not holding or b['hits'] >= back_up:
                HOLDING.clear()
                need_full = False
                break
            if icepick.status()['mana'] < icepick.status()['manaMax']:
                meditate(icepick, icepick.status()['manaMax'])
            time.sleep(0.2)
        if STOPPING.is_set():
            return
        before_hits = bananas.status()['hits']
        kind = f'{name} scroll' if scroll else name
        try:
            if scroll and not scroll[1]:
                # a pile still on the floor goes into his pack whole when its turn comes
                icepick.call('POST', '/move', serial=scroll[0], to=pack_items(icepick)[0])
                say(f'moved the {name} scrolls into his pack')
                continue
            if scroll:
                r = aim_with_cursor(icepick, '/use', target, serial=scroll[0])
            else:
                r = icepick.call('POST', '/cast', spell=spell, target=target)
        except uo.BridgeError as e:
            # a refusal that won't go away by itself stops all three (2026-11-28: a scroll /use'd with target= was
            # checked as a bandage, 2 tiles, Bananas stood 4 off, and the first run retried that silently for 2 min)
            if e.code == 409 and not any(w in str(e).lower() for w in TOO_FAR):
                busy += 1
                if busy >= 20:
                    raise Stop(f'{kind}: refused 20 times in a row: {e}')
                time.sleep(0.5)
                continue
            if e.code == 404:
                # the scroll or pile is gone (the user took it): look again and carry on
                time.sleep(0.5)
                continue
            raise Stop(f'{kind}: {e}')
        busy = 0
        said = texts(r).lower()
        if scroll and not r.get('targeting', True) and not said:
            raise Stop(f'{kind}: no cursor and no word from the server')
        if NO_REAGENTS in said:
            raise Stop(f'{kind}: no reagents ({texts(r)})')
        if any(w in said for w in NOT_NOW) or NO_MANA in said:
            time.sleep(0.3)
            continue
        # the outcome: a fizzle, or Bananas' hits drop (the lowest in the next 2.5 s)
        low, end = before_hits, time.time() + 2.5
        fizzled = FIZZLE in said
        after = max([m['id'] for m in r.get('messages', [])] or [0])
        while time.time() < end and not fizzled:
            low = min(low, bananas.status()['hits'])
            for m in icepick.messages_after(after):
                after = max(after, m['id'])
                fizzled = fizzled or FIZZLE in m['text'].lower()
            time.sleep(0.15)
        damage = before_hits - low
        if low <= args.stop_at:
            need_full = True
            HOLDING.set()
        sk = icepick.skill(MAGERY)
        casts = state.setdefault('casts', {}).setdefault(kind, {'n': 0, 'fizzles': 0, 'hits': 0, 'damage': 0, 'max': 0,
                                                              'gains': 0})
        casts['n'] += 1
        casts['fizzles'] += fizzled
        if damage > 0:
            casts['hits'] += 1
            casts['damage'] += damage
            casts['max'] = max(casts['max'], damage)
        gained = round(sk['base'] - last_magery['base'], 1)
        if gained:
            state.setdefault('gains', []).append([time.strftime('%Y-%m-%d %H:%M:%S'), kind, sk['base']])
            casts['gains'] = casts.get('gains', 0) + (gained > 0)
        if kind == 'Lightning scroll' and casts['n'] == LIGHTNING_TEST:
            say(f'LIGHTNING TEST: {LIGHTNING_TEST} scrolls, {casts["fizzles"]} fizzled, {casts.get("gains", 0)} gains: ' +
                ('using them all' if casts.get('gains', 0) else 'no gains, on to the Energy Bolt scrolls'))
        last_magery = sk
        state['magery'] = sk['base']
        save_state(state)
        say(f'{kind}: ' + ('fizzled' if fizzled else f'{TARGET} {before_hits} -> {low} ({damage})') +
            f'; Magery {sk["base"]}' + (f' (+{gained})' if gained > 0 else '') + f' shown {sk["value"]}')


# ---------------------------------------------------------------- the three together

def check_ready(chars):
    icepick, bananas, machete = chars
    for c in chars:
        st = c.status()
        if st.get('bridge', 0) < BRIDGE:
            raise Stop(f"{c.name}'s client has bridge {st.get('bridge')}: this needs bridge {BRIDGE} (cuo-agent35)")
        if st.get('takenOver'):
            if not uo.login_routine(c.info, st['takenOver']):
                raise Stop(f'the user has {c.name} ({st["takenOver"]}); only they hand him back')
            c.call('POST', '/resume')
        if st.get('halted'):
            raise Stop(f'{c.name}\'s bridge is stopped ({st["halted"]})')
    near = {m['name']: m for m in icepick.call('GET', '/nearby', range=12).get('mobiles', [])}
    if TARGET not in near or near[TARGET]['distance'] > CAST_RANGE:
        raise Stop(f'{TARGET} is not within {CAST_RANGE} tiles of {CASTER}')
    hn = {m['name']: m for m in machete.call('GET', '/nearby', range=3).get('mobiles', [])}
    if TARGET not in hn or hn[TARGET]['distance'] > 1:
        raise Stop(f'{HEALER} must stand next to {TARGET} (a bandage reaches 1 tile)')
    bn = {m['name']: m for m in bananas.call('GET', '/nearby', range=12).get('mobiles', [])}
    if HEALER not in bn or bn[HEALER]['distance'] > 1:
        raise Stop(f'{TARGET} must stand next to {HEALER} to snoop his pack')


def wait_for_all(why):
    say(f'{why}; waiting for all three to log back in (the nightly reboot is about 04:15)')
    end = time.time() + 30 * 60
    while time.time() < end:
        time.sleep(10)
        if os.path.exists(STOP_FILE):
            # `stop` while waiting: don't start again when they log back in (2026-11-28: the user paused it to fetch
            # mandrake root and logged Machete out)
            os.remove(STOP_FILE)
            raise Stop('asked to stop')
        try:
            chars = [Char(n) for n in (CASTER, TARGET, HEALER)]
            STOPPING.clear()
            check_ready(chars)
            install_rules()
            say('all three are back: carrying on')
            return chars
        except (SystemExit, uo.BridgeError, Lost, Stop):
            continue
    raise Stop('they did not all come back within 30 minutes')


def run(args):
    install_rules()
    chars = [Char(n) for n in (CASTER, TARGET, HEALER)]
    check_ready(chars)
    state = load_state()
    if state.get('done'):
        state = {}
    state.setdefault('started', time.strftime('%Y-%m-%d %H:%M:%S'))
    icepick, bananas, machete = chars
    state.setdefault('start', {'magery': icepick.skill(MAGERY)['base'], 'resist': bananas.skill(RESIST)['base'],
                               'eval': bananas.skill(EVAL)['base'], 'snoop': bananas.skill(SNOOP)['base'],
                               'dex': bananas.status()['dex'], 'healing': machete.skill(HEALING)['base']})
    save_state(state)
    say(f'start: Magery {state["start"]["magery"]}, {TARGET} {bananas.status()["hits"]}/{bananas.status()["hitsMax"]} '
        f'hits, Dex {bananas.status()["dex"]}; scrolls {args.scrolls}, heal at {args.heal_at}, stop at {args.stop_at}')
    while True:
        jobs = [threading.Thread(target=guarded, args=(f, a), daemon=True) for f, a in (
            (healer, (machete, bananas, args.heal_at, state)),
            (trainee, (bananas, machete, state, not args.no_snoop)),
            (caster, (icepick, bananas, args, state)))]
        for j in jobs:
            j.start()
        while not STOPPING.wait(1):
            if not all(j.is_alive() for j in jobs):
                stop_all('one of the three loops ended')
        for j in jobs:
            j.join(60)
        save_state(state)
        why, lost = WHY[0]
        if not lost:
            if why.startswith('DONE'):
                state['done'] = time.strftime('%Y-%m-%d %H:%M:%S')
                save_state(state)
                say(why)
                return
            raise Stop(why)
        WHY.clear()
        chars = wait_for_all(why)
        icepick, bananas, machete = chars


def guarded(func, args):
    try:
        func(*args)
    except Stop as e:
        stop_all(str(e))
    except Lost:
        pass
    except Exception as e:  # noqa: BLE001 - anything unexpected stops all three
        stop_all(f'{func.__name__}: {type(e).__name__}: {e}')


def report():
    s = load_state()
    if not s:
        print('nothing yet')
        return
    print(json.dumps({k: v for k, v in s.items() if k != 'gains'}, indent=1))
    print(f'{len(s.get("gains", []))} Magery gains; last: {s.get("gains", [])[-5:]}')


def stop():
    with open(STOP_FILE, 'w') as fh:
        fh.write('stop')
    try:
        with open(PID) as fh:
            pid = int(fh.read().strip())
    except (OSError, ValueError):
        print('no loop running')
        return
    for _ in range(60):
        try:
            os.kill(pid, 0)
        except OSError:
            print('stopped')
            return
        time.sleep(1)
    print('still running after 60 s')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run')
    r.add_argument('--to', type=float, default=100.0)
    r.add_argument('--scrolls', choices=sorted(SCROLL_ORDER), default='tested')
    r.add_argument('--heal-at', type=int, default=60)  # the user, 2026-11-28: "Yes you can start bandaging at 60"
    r.add_argument('--stop-at', type=int, default=45)
    r.add_argument('--no-snoop', action='store_true', help='Eval Int only, no Snooping')
    r.add_argument('--resume-at', default='full', help='after --stop-at, the hits Bananas is healed back up to before the next cast (default: full)')
    r.add_argument('--meditate-to', default='55', help='the mana to meditate up to before casting, or "full" '
                   '(the user, 2026-11-28: "Follow the macro for meditation": cast at 55 or more, else meditate)')
    sub.add_parser('stop')
    sub.add_parser('report')
    sub.add_parser('rules')
    args = p.parse_args()
    os.makedirs(WORK, exist_ok=True)
    if args.cmd == 'stop':
        return stop()
    if args.cmd == 'report':
        return report()
    if args.cmd == 'rules':
        return install_rules()
    if os.path.exists(PID):
        try:
            with open(PID) as fh:
                os.kill(int(fh.read().strip()), 0)
            sys.exit('a loop is already running')
        except (OSError, ValueError):
            pass
    if os.path.exists(STOP_FILE):
        os.remove(STOP_FILE)
    with open(PID, 'w') as fh:
        fh.write(str(os.getpid()))
    try:
        run(args)
    except Stop as e:
        say(f'STOPPED: {e}')
        sys.exit(1)
    finally:
        os.remove(PID)
        restore_rules()


if __name__ == '__main__':
    main()
