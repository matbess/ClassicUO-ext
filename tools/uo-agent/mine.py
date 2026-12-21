#!/usr/bin/env python3
"""The mining loop (see MINING.md): Icepick digs his way down the route, one 8x8 ore block at a time, and takes his
ore to the forge, where he smelts it and hands the ingots to Burgers; Burgers banks them in Ocllo and brings shovels.

  python3 mine.py [--passes N] [--wait MINUTES] [--from BLOCK] [--to BLOCK] [--no-wait]
  python3 mine.py --bank          only a bank trip for Burgers
  python3 mine.py --incidents     the run-and-hide incidents the user hasn't reviewed (shown at every handoff)
  python3 mine.py --reviewed      the user has reviewed them: the count goes back to 0

It runs on its own (no tokens) and stops after the passes, or the moment something needs the user: a stolen rune, a lost horse, a bridge gone, anything it doesn't understand. Everything it does goes to
~/claude/uo-agent-work/mining/mine.log, and incidents to incidents.jsonl.

The user's rules it follows (all in MINING.md): slow pace except digging strokes (the bridge does the pacing), ride
whenever not digging and never lose McGee, Burgers hidden whenever he isn't dealing with Icepick, a random rock and
spot in each block, the guard: get away from strangers and hide, wait until they've gone, carry on (staff too: the
user, 2026-11-04); the bank is relaxed (Burgers' guard is off there).
"""
import argparse
import json
import os
import random
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import uo  # noqa: E402
import mining  # noqa: E402

WORK = os.path.expanduser('~/claude/uo-agent-work/mining')
LOG = os.path.join(WORK, 'mine.log')
INCIDENTS = os.path.join(WORK, 'incidents.jsonl')
STATE = os.path.join(WORK, 'state.json')
PID_FILE = os.path.join(WORK, 'mine.pid')  # the running loop's process (for --stop and --park)
PARK_FILE = os.path.join(WORK, 'park')     # --park asks the running loop to park both characters and end

HEAVY = 380                 # go to the forge only once the pack weighs more than this (the user, 2026-11-01)
LIMIT = 393                 # never go past this (the user, 2026-11-02): over it every step tires Icepick out. A dig
BIGGEST_DIG = 24            # usually adds 12 but can bring two ore, so he stops digging once the next dig could pass it
SHOVELS_WANTED = 3          # Icepick carries this many (the user: 5 at first, then 2, then 3 after he ran out, 2026-11-02)
BURGERS_SPARES = 40         # Burgers keeps this many in his pack, from the shovel bag in his bank (the user: 20 on
                            # 2026-11-01, 40 on 2026-11-05; 40 shovels weigh about 200 stones, well under his 390)
INGOT_STONES, SHOVEL_STONES = 0.12, 5  # what an ingot and a shovel weigh, about (312 ingots took 35 stones off him)
WEIGHT_SPARE = 10           # the handoff never takes Burgers closer than this to his max (2026-12-14)
MAX_PILE = 60000            # the most one pile of ingots holds (2026-12-18)
BANK_AT_INGOTS = 300        # Burgers banks when he holds this many ingots (the user, 2026-11-01; ingots weigh
                            # next to nothing), when he's low on shovels, and at the end of every pass
# Burgers' four reagents (Recall: black pearl, blood moss, mandrake root; Gate Travel: black pearl, mandrake root,
# sulfurous ash). He keeps 35 of each in his pouch and tops up from a bag in his bank (the user, 2026-11-02).
REAGENTS = {'0x0F7A': 'black pearl', '0x0F7B': 'blood moss', '0x0F86': 'mandrake root', '0x0F8C': 'sulfurous ash'}
REAGENTS_WANTED = 35        # the user, 2026-11-02: enough that reagents seldom need a trip of their own
REAGENTS_WARN = 20          # below this the loop warns the user to add more (the user, 2026-11-03)
RECALL_REAGENTS = ('0x0F7A', '0x0F7B', '0x0F86')  # black pearl, blood moss, mandrake root
REAGENTS_RESERVE = 4        # with the bank out of one of these, the loop parks before he could get stuck there
REAGENTS_LOW = {'0x0F7A': 6, '0x0F7B': 6, '0x0F86': 6, '0x0F8C': 3}  # below this a bank trip is a must
SMALL_ORE = '0x19B7'        # a small pile: one on its own is too little to smelt; two of a metal can be combined
FOOT_HOP = 12               # between blocks closer than this, Icepick walks and McGee follows (the user, 2026-11-01)
MCGEE_NEAR = 8              # McGee must be this close a moment after a walk, or Icepick goes back and rides (the user: 8)
MCGEE_STUCK = 5             # seconds McGee may stay more than 2 tiles off without coming closer before he counts as stuck
TAMING = 35                 # Animal Taming: McGee tamed again if he goes wild (the user, 2026-11-02)
TAME_TRIES = 30
TAME_GAP = 10               # seconds between tries (the server wants a pause between skill uses)
                            # (3, checked at once, was too strict: a following horse is a few steps behind)
FLEE = 50                   # tiles to put between Icepick and a stranger before hiding (the user: 30, then 50 on 2026-11-02)
GONE_AFTER = 30             # seconds unseen before a stranger counts as gone (the user, 2026-11-02 18:05; was 3 minutes)
GIVE_UP_WAITING = 1800      # seconds: still not gone after this, stop and tell the user
# people (lumberjacking's way, 2026-11-14; mining's too from 2026-11-17, the user: "bring that way of handling people
# into mining"): watch for NPC fidgets instead of running from everyone (Miner.watch_people)
STEP_OFF = (8, 12)          # tiles: someone unknown within CLOSE while he's in sight: he moves about 10 off and hides
CLOSE = 3                   # tiles (the user, 2026-11-14)
WATCH_FOR = 3 * 60          # at most this long hidden watching everyone in sight for NPC fidgets, then back to work
WATCHED_FOR = 30 * 60       # someone watched counts as new again after this long
TALK_HIDE = 10 * 60         # someone within CLOSE who speaks to him: he rides far off and hides this long
CREATURE_NOTE = 14          # a creature this close to Icepick that has turned grey is logged (only noted: the user)
# a creature hitting Icepick (the user, 2026-11-08): his bridge says "Guards!" at once and a guard kills it as soon as
# it reaches it; he only steps away about 10 tiles, hides, and carries on once it's gone or after 30 seconds
CREATURE_FLEE = 10
CREATURE_WAIT = 30
CREATURE_STRIKES = 3        # this many creature attacks within CREATURE_WINDOW seconds: both hidden, the loop stops
CREATURE_WINDOW = 600
LOW_HITS = 0.5              # below this share of his hits he waits hidden until he has them back before digging on
# poison (the user, 2026-11-09: "make sure you aren't poisoned, especially from snakes"): a cure potion in his pack is
# drunk at once; with none he waits hidden for it to wear off, and if it hasn't after POISON_WAIT seconds (or his hits
# fall below LOW_HITS) both are parked and the loop stops for the user
POISON_WAIT = 90
CURE_POTION = '0x0F07'      # an orange potion
CURES_WANTED = 3            # Icepick carries this many; Burgers keeps the rest and tops him up at every handoff (the
                            # user, 2026-11-10: "yes, he should. I will put some on burgers")
WATCH_AFTER = 600           # seconds after an incident to keep watching for the same person
# Known thieves (the user, 2026-11-26: Halbu "is a thief ... trying to snoop me on Clem. If you see him again make sure
# you stay hidden. If he reveals you then recall to another location or run away and keep running and trying to
# hide"). Listed by serial in thieves.json next to this file (shared, so other tools can use it too).
THIEVES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'thieves.json')
THIEF_GONE_AFTER = 60       # seconds a thief must have been out of sight of both before work goes on
BURGERS_THIEF_CHECK = 30    # seconds between looks round Burgers for a thief (Icepick's look is at every check)


def thieves():
    try:
        with open(THIEVES_FILE, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}
GATE = (1141, 1666)         # where Burgers' gate to the "Mining gate location" rune comes out
START = (1130, 1544)        # where the "Mining Start" rune leads (the top of the route)
GATE_ENDS = {'gate': GATE, 'start': START}
MANA_WAIT = 240             # seconds to wait for Burgers' mana for a gate before riding instead
GATE_SAVES = 40             # use the gate only if it saves at least this many waypoints of riding
BURGERS_WAIT = (1140, 1849)  # where Burgers waits hidden: grass at the foot of the mountain 10 tiles from the forge,
                             # which other players use too (the user, 2026-11-02); trades and gates happen here
ICE_MEET = (1141, 1850)      # where Icepick comes up next to him
NEXT_TO = ((1, 1), (0, 1), (1, 0), (-1, 1), (1, -1), (0, -1), (-1, 0), (-1, -1))
GUILD_TAG = re.compile(r'said "\[[^"\]]*\]( \((Order|Chaos)\))?"$')  # a player's guild tag ("[title, ABBR]", with " (Order)" or " (Chaos)" for an Order/Chaos guild, 2026-11-26 Halbu): the server sends it like speech
# a town guard's paperdoll title ("Olinda the guard"; a single click shows only the name here). The user, 2026-11-09:
# Icepick ran twice from Olinda, the guard who had just killed a snake that bit him
GUARD_TITLE = re.compile(r'\bguard$', re.I)
# any townsperson's title: "<name> the <job>", the job all lower case ("Bert the beggar", 2026-11-13, who loitered by
# Icepick and sent him on a run and hide; "Cador the mapmaker"). A player's skill title has a capitalised rank ("the
# Adept Lumberjack"), so it never matches (the user, 2026-11-13: treat townspeople like the guards)
NPC_TITLE = re.compile(r"\bthe [a-z][a-z' -]*$")
HIDING = 21
RECALL, GATE_TRAVEL = 32, 52
# what each rune's single-click name must say (the user, 2026-11-01: always check the rune before using it)
OCLLO_BANK = (3686, 2506)   # where the bank rune lands Burgers (2026-11-02)
RUNE_NAMES = {'bank': 'ocllo bank', 'start': 'mining start', 'forge': 'mining forge', 'gate': 'mining gate'}
RUNE_GRAPHICS = ('0x1F14', '0x1F15', '0x1F16', '0x1F17')


AGENT_DIR = uo.AGENT_DIR
BANK_PACING = '"pacing": { "gap": [1100, 1400], "burst": 50, "break": [1100, 1400] }'
# The human-like pacing out in town, mining's and lumberjacking's (the user, 2026-11-13: "I want to remove that pacing
# for lumberjacking and for mining. There should be a flag around it so we can enable/disable it. Disable it for
# now."). The flag is pacing.json {"town_pacing": true|false} next to this file; `python3 -I pacing.py on|off` sets it
# and hands a running loop the new rules at once. Off: full speed (the bridge's 1.1 s floor, no breaks, no aim
# pause), repeat strokes at the same rock or tree as quick as before. On: the rules files' own pacing.
PACING_FLAG = os.path.join(mining.HERE, 'pacing.json')
FULL_SPEED = ('"pacing": { "gap": [1100, 1100], "burst": 1000, "break": [1100, 1100], "aim": [0, 0], '
              '"repeat": [300, 700], "repeatAim": [100, 300] }')


def town_pacing():
    """Whether the slow, human-like pacing is on (pacing.json; on if the file is missing, the old safe way)."""
    try:
        with open(PACING_FLAG, encoding='utf-8') as fh:
            return bool(json.load(fh).get('town_pacing', True))
    except (OSError, ValueError):
        return True


def paced(text):
    """Rules text with the pacing the flag asks for: the file's own when town pacing is on, else full speed."""
    return text if town_pacing() else re.sub(r'"pacing": \{[^}]*\}', FULL_SPEED, text)


def burgers_rules(bank):
    """Burgers' rules in the client's Agent folder: the normal ones, or with quick pacing for the bank (the user,
    2026-11-01: the bank doesn't have to follow the slow pace). The bridge reloads the file when it changes."""
    with open(os.path.join(mining.HERE, 'rules', 'rules-Burgers.json'), encoding='utf-8') as fh:
        text = paced(fh.read())
    if bank:
        text = re.sub(r'"pacing": \{[^}]*\}', BANK_PACING, text)
    with open(os.path.join(AGENT_DIR, 'rules-Burgers.json'), 'w', encoding='utf-8') as fh:
        fh.write(with_guards(text))


def icepick_rules():
    """Icepick's mining rules in the client's Agent folder (smith.py may have left his smithing rules there)."""
    with open(os.path.join(mining.HERE, 'rules', 'rules-Icepick.json'), encoding='utf-8') as fh:
        text = paced(fh.read())
    with open(os.path.join(AGENT_DIR, 'rules-Icepick.json'), 'w', encoding='utf-8') as fh:
        fh.write(with_guards(text))


def known_guards():
    """The town guards found so far (state.json `town_guards`: serial -> name)."""
    try:
        with open(STATE, encoding='utf-8') as fh:
            return json.load(fh).get('town_guards') or {}
    except (OSError, ValueError):
        return {}


def with_guards(text):
    """Rules text with the town guards found so far added to the guard's "npcs", so the bridge leaves them alone."""
    guards = [s for s in known_guards() if s not in text]
    if not guards:
        return text

    def add(m):
        have = m.group(1).strip()
        return '"npcs": [' + have + (', ' if have else '') + ', '.join(f'"{s}"' for s in guards) + ']'
    return re.sub(r'"npcs": \[([^\]]*)\]', add, text, count=1)


def learned_npc(serial):
    """Whether the guard has learned this mobile is an NPC (it did an idle fidget only NPCs do), from the bridge's
    Agent/npcs-learned.json."""
    try:
        with open(os.path.join(AGENT_DIR, 'npcs-learned.json'), encoding='utf-8') as fh:
            return any(n.get('serial') == serial for n in json.load(fh))
    except (OSError, ValueError):
        return False


class Stop(Exception):
    """Something the user must hear about now; the loop ends."""


class UserHas(Stop):
    """The user took Icepick or Burgers over (uo.py, "the user taking a character over"): the loop ends at once and
    sends nothing more to either of them; only the user hands a character back (uo --char NAME handback)."""


def razor_corpse(info, taken):
    """Why a "double-click at HH:MM:SS" takeover is Razor opening a corpse, not the user (the user, 2026-12-16:
    "razor auto searches corpses, you should expect a double click in that situation and not assume it's me"), or
    None. The bridge already lets a click on a corpse it knows go by, but Razor reads the server's packets before the
    client does, so its click can go out before the client knows the corpse (00:59:35: a guard killed a water
    elemental by Icepick and the click on its new corpse stopped the loop). It's Razor's when the clicked thing is a
    corpse now, or an item the client didn't know when it was clicked (the event has no name: the user can only
    double-click what their client shows), and nothing the user gives (a step, a spell, another double-click...)
    went after it."""
    if not (taken or '').startswith('a double-click at '):
        return None
    when = taken[len('a double-click at '):]
    events = uo.call(info, 'GET', '/events', after=0)['events']
    clicks = [e for e in events if e.get('kind') == 'sent double-click' and e['time'].startswith(when)]
    if not clicks:
        return None
    click = clicks[-1]
    if any(e['id'] > click['id'] and e.get('kind', '').startswith('sent ')
           and e['kind'] not in ('sent single-click', 'sent pick up', 'sent drop') for e in events):
        return None
    serial = click.get('serial') or ''
    try:
        item = uo.call(info, 'GET', '/item', serial=serial)['item']
    except uo.BridgeError:
        item = None
    if item and (int(str(item.get('graphic') or '0'), 16) == 0x2006 or 'corpse' in (item.get('name') or '').lower()):
        return f"Razor opening a corpse ({serial}, {item.get('name') or 'a corpse'})"
    if not click.get('name') and int(serial, 16) >= 0x40000000:
        return f'Razor opening {serial}, which the client did not know yet when it was clicked'
    return None


def check_taken_over(c, st=None):
    """Raise UserHas while the user has this character; the client's login routine counts as no takeover."""
    taken = (st if st is not None else c.status()).get('takenOver')
    if not taken:
        return
    if uo.login_routine(c.info, taken):
        uo.call(c.info, 'POST', '/resume')
        log(f"{c.name}: the client's login routine counted as a takeover ({taken}); resumed")
        return
    why = razor_corpse(c.info, taken)
    if why:
        uo.call(c.info, 'POST', '/resume', handback=True)  # Razor's click, checked in razor_corpse
        log(f'{c.name}: {why} counted as a takeover ({taken}); not the user: handed back')
        return
    raise UserHas(f'the user took {c.name} over ({taken}); the loop has stopped and sends nothing more to either '
                  'character until they hand him back')


class Alarm(Exception):
    """A guard went off (or a stranger seen again after an incident)."""


class Again(Exception):
    """A world save interrupted a step; run it again from the current state."""


class Parked(Exception):
    """Both characters are mounted and hidden, as --park asked; the loop ends."""


class NoWay(Exception):
    """The client's path finder found no way to a spot to dig from (2026-11-02 14:29: "409: no path to there")."""


class Fizzled(Exception):
    """A spell fizzled (the bridge before cuo-agent14 stops on it; the loop resumes it)."""


class ServerDown(Stop):
    """The game went away: a bridge can't be reached or doesn't answer, or the server said it has shut down. At the
    nightly reboot (NIGHTLY_REBOOT) the loop waits for the server, puts things right and carries on (the user,
    2026-11-22: "The game always shuts down at night and you restart the mining when it comes back up and
    reconnects"); at any other time it's a Stop like any other."""


# the server's nightly reboot: it shuts down at about 04:15, the clients log back in by themselves at about 04:19, and
# the world comes back as it was at the save about 15 minutes before the shutdown (MINING.md "The nightly reboot")
NIGHTLY_REBOOT = ('04:05', '04:35')   # a server that goes away between these times is the reboot
REBOOT_WAIT = 4 * 60 * 60             # how long to wait for it to come back before stopping for the user
# not back this long after the server went: kill every client and log the three in again (relaunch.py), and again
# every 15 minutes (the user, 2026-12-20: "if the log-in fails after the nightly reboot then you'll have to kill them
# all and re-login about 15 minutes later and try every 15 min")
RELAUNCH_EVERY = 15 * 60
SAVE_BEFORE = 15 * 60                 # the save it comes back to, before the shutdown (seen 14 to 17 minutes)


def nightly(t):
    return NIGHTLY_REBOOT[0] <= time.strftime('%H:%M', time.localtime(t)) <= NIGHTLY_REBOOT[1]


def log(text):
    line = time.strftime('%H:%M:%S ') + text
    print(line, flush=True)
    with open(LOG, 'a', encoding='utf-8') as fh:
        fh.write(time.strftime('%Y-%m-%d ') + line + '\n')


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


LAG_STOPS = []  # times the bridge stopped on a late answer (server lag); three in 10 minutes means real trouble


def stopped_on_cooldown(info, error):
    """The bridge retries a double-click once on "You must wait to perform another action", half a second later;
    the server drops that retry without a word and the bridge stops as if the server went quiet (2026-12-19 13:43
    and 14:54, most of the dozen such stops since 2026-12-18 15:17). If the server's last word before the stop was
    that "must wait", it was the cooldown: resume. Returns True when it did."""
    if error.code != 423 or 'no answer when using' not in (error.message or ''):
        return False
    import re
    m = re.search(r'at (\d\d):(\d\d):(\d\d)\)', error.message or '')
    if not m:
        return False
    stop = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))

    def secs(t):
        h, mi, s = t[:8].split(':')
        return int(h) * 3600 + int(mi) * 60 + int(s)
    recent = [x for x in uo.call(info, 'GET', '/messages')['messages'][-10:]
              if x['type'] != 'Label' and 0 <= stop - secs(x['time']) <= 10]
    if recent and 'must wait' in recent[-1]['text'].lower():
        uo.call(info, 'POST', '/cancel')
        uo.call(info, 'POST', '/resume')
        time.sleep(2)
        return True
    return False


def answered_late(info, error, name=None):
    """The bridge stops when the server doesn't answer within a few seconds. If an answer turned up afterwards
    (2026-11-02 02:08: "Where do you wish to dig?" came 13 s late), it was lag: cancel the cursor it left, resume,
    and return how late it was; None otherwise. The answer can come under the character's own name as well as
    "System" (2026-11-08 22:38: Burgers' Recall at the bank got "Select Marked item." 2 s after the stop, as
    Burgers, and the loop stopped)."""
    if error.code != 423:
        return None
    import re
    m = re.search(r'at (\d\d:\d\d:\d\d)\)', error.message or '')
    if not m:
        return None
    stopped = m.group(1)
    # a name asked for comes back as a Label for that serial (2026-11-09 04:20, just after the reboot: a rune's name
    # came 28 s late and the restart stopped)
    asked = re.search(r'asking the name of (0x[0-9A-Fa-f]+)', error.message or '')
    for _ in range(15):  # give it half a minute
        # the server's own messages (name "System"), from the moment the bridge stopped on
        late = [x for x in uo.call(info, 'GET', '/messages')['messages'][-10:]
                if x['time'][:8] >= stopped
                and (x['type'] != 'Label' and (x.get('name') or 'System') in ('System', name)
                     or asked and x['type'] == 'Label' and (x.get('serial') or '').lower() == asked.group(1).lower())]
        if late:
            uo.call(info, 'POST', '/cancel')
            uo.call(info, 'POST', '/resume')
            h, mi, se = (int(v) for v in stopped.split(':'))
            h2, m2, s2 = (int(v) for v in late[0]['time'][:8].split(':'))
            return (h2 * 3600 + m2 * 60 + s2) - (h * 3600 + mi * 60 + se)
        time.sleep(2)
    return None


class Char:
    def __init__(self, name):
        self.name = name
        try:
            self.info = uo.find_bridge(name)
        except SystemExit as e:
            raise Stop(f'{name}: {e}')

    def call(self, method, endpoint, **params):
        try:
            r = uo.call(self.info, method, endpoint, **params)
            # the server's last word before the nightly reboot (2026-11-22 04:15:18: it came back from a mount, and
            # the loop took it for McGee refusing Icepick). Not from /messages: the journal keeps last night's.
            if endpoint != '/messages' and isinstance(r, dict) and any(
                    'server has shut down' in (m.get('text') or '').lower()
                    for m in r.get('messages') or [] if isinstance(m, dict)):
                raise ServerDown(f'{self.name}: the server has shut down')
            return r
        except uo.TakenOver:
            check_taken_over(self)
            raise Again()  # (only the login routine's, resumed)
        except uo.BridgeError as e:
            text = e.message or ''
            if e.code == 409 and text.startswith('alarm'):
                raise Alarm(f'{self.name}: {text}')
            if e.code == 423:
                if stopped_on_cooldown(self.info, e):
                    log(f'{self.name}: the bridge stopped on the action cooldown ("You must wait"), not the server; '
                        f'carrying on')
                    raise Again()
                late = answered_late(self.info, e, self.name)
                if late is not None:
                    now = time.time()
                    LAG_STOPS[:] = [t for t in LAG_STOPS if now - t < 600] + [now]
                    if len(LAG_STOPS) >= 3:
                        raise Stop(f'{self.name}: the server is lagging badly (three late answers in 10 minutes, the '
                                   f'last {late} s late); stopped to be safe')
                    log(f'{self.name}: the server answered {late} s late (lag); carrying on')
                    raise Again()
                if uo.resume_after_fizzle(self.info, e):
                    log(f'{self.name}: the spell fizzled')
                    raise Fizzled()
                if uo.wait_out_world_save(self.info, e):
                    log(f'{self.name}: a world save interrupted; carrying on')
                    raise Again()
                raise ServerDown(f'{self.name}: the bridge stopped because the server went quiet ({text})')
            if e.code == 503 and 'not responding' in text:
                # the game was busy for a few seconds (the bridge waits 5 s for it); if it answers again, carry on
                time.sleep(3)
                try:
                    uo.call(self.info, 'GET', '/status')
                except uo.BridgeError:
                    raise ServerDown(f'{self.name}: {text}')
                log(f'{self.name}: the game was slow to answer; carrying on')
                raise Again()
            if e.code in (0, 503):
                raise ServerDown(f'{self.name}: {text}')
            raise

    def status(self):
        return self.call('GET', '/status')

    def pack(self):
        return self.call('GET', '/contents', serial=self.status()['backpack']['serial'])['items']

    def walk(self, x, y, distance=0):
        r = self.call('POST', '/walk', x=x, y=y, distance=distance)
        return r

    def hide(self, tries=4):
        for n in range(tries):
            if self.status()['hidden']:
                return True
            r = self.call('POST', '/skill', id=HIDING)
            if r['hidden']:
                return True
            time.sleep(11)  # skills share a cooldown of about ten seconds
        log(f'{self.name}: could not hide')
        return False


class Miner:
    def __init__(self, args):
        self.args = args
        self.too_heavy = False  # a handoff left the ingots with Icepick: Burgers must bank first (handoff)
        self.ice = Char('Icepick')
        self.bur = Char('Burgers')
        self.points = mining.route()
        self.targets = mining.plan(self.points)
        self.forge_index = mining.nearest(self.points, *mining.FORGE_SPOT)
        self.gate_index = mining.nearest(self.points, *GATE)
        self.watch = {}          # serial -> until (time) for strangers seen in an incident
        self.noted = set()       # creatures already logged as having turned grey near Icepick
        self.creature_hits = []  # when creatures hit Icepick (CREATURE_STRIKES)
        self.repeats = {}        # serial -> how many incidents in a row with them (each doubles the wait)
        self.not_guards = set()  # people whose paperdoll said they're not a town guard
        self.burgers_away = False  # Burgers recalled away during an alarm (only when he was seen)
        self.bur_thief_check = 0   # when Burgers last looked round for a known thief
        self.burgers_sent = None   # where this run's last Recall sent Burgers ('bank', 'start', or home)
        self.mcgee_far = None      # (tiles, since when) while McGee is more than 2 tiles off (keep_mcgee)
        self.stats = {'ore': 0, 'misses': 0, 'blocks': 0, 'empty': 0, 'forge visits': 0, 'ingots': 0,
                      'bank trips': 0, 'gates': 0, 'incidents': 0, 'fights': 0, 'watches': 0}
        self.watched = {}          # serial -> when Icepick last watched them (people, for NPC fidgets)
        self.partners = None       # Icepick's rules' partners (names and serials), from his bridge
        self.clicked = set()       # people single-clicked once for "(invulnerable)"
        self.state = self.load_state()
        self.fatigue_seen = self.ice.status()['lastMessageId']
        self.biggest_dig = BIGGEST_DIG
        self.runes = dict(mining.RUNES)   # checked by name at the start and before every use

    # ---- state ----

    def load_state(self):
        try:
            with open(STATE, encoding='utf-8') as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {'next': 0, 'emptied': {}, 'bags': {}}

    def save_state(self):
        # incidents marked reviewed from the command line (mine.py --reviewed) while this loop runs stay reviewed
        try:
            with open(STATE, encoding='utf-8') as fh:
                theirs = json.load(fh).get('reviewed') or []
        except (OSError, ValueError):
            theirs = []
        if len(theirs) > len(self.state.get('reviewed') or []):
            self.state['reviewed'] = theirs
            for kind in ('unreviewed', 'fights'):
                self.state[kind] = [i for i in self.state.get(kind, []) if i['time'] > theirs[-1]['time']]
        with open(STATE, 'w', encoding='utf-8') as fh:
            json.dump(self.state, fh, indent=1)

    # ---- the guard ----

    def check_guard(self):
        for c in (self.ice, self.bur):
            s = c.status()
            check_taken_over(c, s)
            g = s.get('guard') or {}
            if g.get('alarm'):
                raise Alarm(f"{c.name}: {g['alarm']['reason']}")
            if c is self.ice and s.get('poisoned'):
                self.check_poison()
        # someone from an earlier incident turning up again near Icepick
        now = time.time()
        guards = self.state.get('town_guards') or {}
        self.watch = {s: t for s, t in self.watch.items() if t > now and not learned_npc(s) and s not in guards}
        near = self.ice.call('GET', '/nearby', range=18)['mobiles']
        found = self.thief_in(near, self.ice) or self.thief_in_sight(icepick=False)
        if found:
            m, c = found
            raise Alarm(f"{c.name}: the thief {m.get('name') or m['serial']} is in sight ({m['distance']} tiles)")
        # a creature near him that has turned grey has gone after someone: only noted, for the user (2026-11-08: he
        # reacts to hits only; the guards only come once it has hit someone, and his bridge says "Guards!" at once)
        for m in near:
            if (m['notoriety'] in ('Criminal', 'Murderer', 'Enemy') and not m.get('human') and not m.get('yourPet')
                    and not m.get('dead') and m['distance'] <= CREATURE_NOTE and m['serial'] not in self.noted):
                self.noted.add(m['serial'])
                log(f"noted: {m['name'] or m['serial']} {m['distance']} tiles from Icepick has turned grey "
                    f"({m['notoriety']}): it's after someone")
        if self.watch:
            for m in near:
                if m['serial'] in self.watch and m.get('human'):  # (a creature back in sight is no stranger)
                    raise Alarm(f"Icepick: {m['name'] or m['serial']} is back in sight ({m['distance']} tiles)")
        # people not known as NPCs (see "people" below)
        unknown = self.unknown_people()
        if not unknown:
            return
        if not self.ice.status()['hidden']:
            close = [m for m in unknown if m['distance'] <= CLOSE]
            if close:
                raise Alarm(f"Icepick: {close[0]['name']} came within {close[0]['distance']} tiles")
        new = [m for m in unknown if now - self.watched.get(m['serial'], 0) > WATCHED_FOR]
        if new:
            raise Alarm('Icepick: new in sight: ' + ', '.join(f"{m['name']} ({m['distance']} tiles)" for m in new))

    def safely(self, step, *a):
        """Run a step; on an alarm get away, wait it out and run the step again from where things stand."""
        while True:
            try:
                self.check_guard()
                return step(*a)
            except Alarm as e:
                self.handle_alarm(str(e))
            except Again:
                continue

    def incident(self, record, kind='unreviewed'):
        """Kept until the user says they've reviewed them (the user, 2026-11-02), shown with every handoff: run and
        hides in `unreviewed`, fights (a creature hit Icepick) in `fights` (the user, 2026-11-09: report how many
        fights along with the run and hides)."""
        record['time'] = time.strftime('%Y-%m-%d %H:%M:%S')
        record['kind'] = kind
        self.stats['incidents' if kind == 'unreviewed' else 'fights'] += 1
        with open(INCIDENTS, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(record) + '\n')
        s = self.ice.status()
        alarm = (record.get('icepick') or record.get('burgers') or {})
        threat = alarm.get('threat') or {}
        self.state.setdefault(kind, []).append({
            'time': record['time'], 'what': record.get('what'),
            'who': f"{threat.get('name') or '?'} {threat.get('serial') or ''}".strip(),
            'where': f"Icepick at {s['x']},{s['y']}"})
        self.save_state()

    # ---- people (lumberjacking's way, the user 2026-11-14; mining's from 2026-11-17) ----
    # Townspeople do an idle fidget now and then (animations 5 and 6; the wandering ones every minute or so) and the
    # bridge then knows them as NPCs for good (Agent/npcs-learned.json); titled ones ("Gillian the farmer") are known
    # by their paperdoll, vendors and the like by "(invulnerable)" on their name label. The user's own characters are
    # partners in the rules (Clem: the user, 2026-11-17 "Clem is my character ... not to run from him").
    # - Someone new in sight (not known as an NPC, not watched in the last WATCHED_FOR): Icepick hides where he is and
    #   watches EVERYONE in sight at once for up to WATCH_FOR; as soon as all of them are known NPCs (or gone), or at
    #   WATCH_FOR, back to work. These watches aren't run and hides (not on the review list).
    # - Someone unknown within CLOSE tiles while he's in sight: he moves about 10 tiles off, hides and watches again.
    # - Someone within CLOSE who speaks to him: he rides far off (FLEE), hides for TALK_HIDE, then goes back to work.
    #   That one is a run and hide to review. Speech from further off is not to him: carry on.
    # Hits, thefts, trades, the server's "attacking you", Burgers' own alarms and creatures go the old way
    # (get_away_alarm).

    def is_partner(self, m):
        if self.partners is None:
            self.partners = set(self.ice.call('GET', '/rules').get('partners') or []) | {'Icepick', 'Burgers'}
        return m['name'] in self.partners or m['serial'] in self.partners

    def people(self):
        return [m for m in self.ice.call('GET', '/nearby', range=18)['mobiles']
                if m.get('human') and not m.get('dead') and not self.is_partner(m)]

    def known_npc(self, m):
        """A learned NPC (it fidgeted), an invulnerable one (its name label on a single click says "(invulnerable)":
        vendors and the like, the user showed it 2026-11-14 with Jewel, Slade and Garrett by the stables) or a titled
        townsperson (by the paperdoll). Clicked and asked once per person."""
        serial = m['serial']
        if learned_npc(serial) or serial in (self.state.get('town_guards') or {}):
            return True
        if serial not in self.clicked:
            self.clicked.add(serial)
            try:
                label = ' '.join((self.ice.call('POST', '/name', serial=serial) or [{}])[0].get('lines') or [])
            except uo.BridgeError:
                label = ''
            if '(invulnerable)' in label:
                guards = self.state.setdefault('town_guards', {})
                guards[serial] = m['name']
                self.state['town_guards'] = dict(list(guards.items())[-100:])
                self.save_state()
                b = self.bur.status()
                burgers_rules(bank=cheb((b['x'], b['y']), OCLLO_BANK) <= 10)
                icepick_rules()
                log(f"{m['name']} is an NPC (\"{label}\"): not a stranger (both bridges leave them alone now)")
                return True
        if serial in self.not_guards:
            return False
        return self.town_guard({'serial': serial, 'name': m['name'], 'x': m['x'], 'y': m['y']})

    def unknown_people(self):
        return [m for m in self.people() if not (learned_npc(m['serial'])
                                                  or m['serial'] in (self.state.get('town_guards') or {}))]

    def person_alarm(self):
        """('loiter' | 'talk', threat) for Icepick's own bridge alarm about a person, else (None, None)."""
        alarm = (self.ice.status().get('guard') or {}).get('alarm') or {}
        reason = alarm.get('reason') or ''
        threat = alarm.get('threat') or {}
        if (not reason or reason.split(' ', 1)[-1].startswith('partner') or GUILD_TAG.search(reason)
                or threat.get('serial') in (None, '0x00000000') or self.creature(threat)):
            return None, None
        if 'stood within' in reason:
            return 'loiter', threat
        if ' said "' in reason and 'the server said' not in reason:
            return 'talk', threat
        return None, None

    def thief_in(self, mobiles, c):
        known = thieves()
        names = {(v.get('name') or '').lower() for v in known.values()} - {''}
        for m in mobiles:
            if m.get('dead'):
                continue
            if m['serial'] in known or (m.get('human') and (m.get('name') or '').lower() in names):
                return m, c
        return None

    def thief_in_sight(self, icepick=True, burgers=None):
        """(mobile, the character who sees him) for a known thief (thieves.json) near Icepick or Burgers, else None.
        Burgers looks only every BURGERS_THIEF_CHECK seconds unless `burgers` says otherwise."""
        if not thieves():
            return None
        if burgers is None:
            burgers = time.time() - self.bur_thief_check >= BURGERS_THIEF_CHECK
        chars = ([self.ice] if icepick else []) + ([self.bur] if burgers else [])
        for c in chars:
            if c is self.bur:
                self.bur_thief_check = time.time()
            found = self.thief_in(c.call('GET', '/nearby', range=18)['mobiles'], c)
            if found:
                return found
        return None

    def thief_alarm(self, found, why):
        """A known thief in sight (THIEVES_FILE). Both stay hidden (hiding again on the spot if need be) until he has
        been out of sight of both for THIEF_GONE_AFTER seconds. Revealed with him in sight: Burgers recalls away (the
        Mining Start rune, and from there to the bank rune if he's revealed again), Icepick rides FLEE tiles away
        from him and hides, again and again for as long as it takes. A run and hide to review."""
        m, seer = found
        name = m.get('name') or m['serial']
        threat = {'serial': m['serial'], 'name': name, 'x': m['x'], 'y': m['y']}
        log(f'ALARM {why}: {name} is a known thief: both stay hidden until he has been out of sight for '
            f'{THIEF_GONE_AFTER} seconds (revealed: Burgers recalls away, Icepick rides off and hides again)')
        self.incident({'what': f'{why} (a known thief)', 'icepick': {'reason': why, 'threat': threat},
                       'burgers': None})
        self.clear_alarms(both=True)
        start = last_seen = time.time()
        first = True
        while True:
            seen = False
            for c in (self.ice, self.bur):
                s = c.status()
                check_taken_over(c, s)
                here = next((x for x in c.call('GET', '/nearby', range=18)['mobiles']
                             if x['serial'] == m['serial']), None)
                if here:
                    seen = True
                    threat.update(x=here['x'], y=here['y'])
                if s['hidden']:
                    continue
                if c is self.ice:
                    if here and (not first or here['distance'] <= 10):
                        log(f"Icepick is in plain sight with {name} {here['distance']} tiles off: he rides away and hides")
                        self.icepick_get_away(threat)
                    else:
                        self.hide(self.ice, tries=1)
                elif not self.burgers_away:
                    log(f'Burgers is in plain sight with {name} about: he recalls away')
                    self.burgers_away = self.burgers_get_away()
                elif here and self.bur.status()['mana'] >= 11:
                    log(f'Burgers is in plain sight with {name} about again: he recalls to the bank')
                    self.recall('bank')
                    self.hide(self.bur)
                else:
                    self.hide(self.bur, tries=1)
            first = False
            if seen:
                last_seen = time.time()
            if time.time() - last_seen >= THIEF_GONE_AFTER:
                break
            if time.time() - start > GIVE_UP_WAITING:
                raise Stop(f"the thief {name} still hasn't gone after {GIVE_UP_WAITING // 60} minutes; the loop has "
                           'stopped (each of them hidden where he is)')
            time.sleep(3)
        if self.burgers_away:
            self.burgers_back()
            self.burgers_away = False
        self.clear_alarms(both=True)
        log(f'the thief {name} has gone; carrying on')

    def handle_alarm(self, why):
        found = self.thief_in_sight(burgers=True)
        if found:
            return self.thief_alarm(found, why)
        if 'Icepick: new in sight: ' in why or ' came within ' in why:
            return self.watch_people(why)
        kind, threat = self.person_alarm()
        if kind is None:
            return self.get_away_alarm(why)
        name = threat.get('name') or threat['serial']
        if learned_npc(threat['serial']) or self.town_guard(threat):
            self.clear_alarms()
            return
        if kind == 'talk':
            m = next((m for m in self.people() if m['serial'] == threat['serial']), None)
            if m and m['distance'] <= CLOSE:
                return self.run_and_hide(threat, why)
            log(f"({name} spoke {m['distance'] if m else 'out of sight, so more than 18'} tiles away: not to him; "
                'carrying on)')
            self.clear_alarms()
            return
        if self.ice.status()['hidden']:
            self.clear_alarms()  # (someone close while he's hidden only matters if they speak)
            return
        self.watch_people(f'ALARM {why}')

    def clear_alarms(self, both=False):
        """Icepick's alarm cleared (Burgers' own, if any, stays for the old way at the next check)."""
        for c in ((self.ice, self.bur) if both else (self.ice,)):
            c.call('POST', '/guard', on=1)

    def watch_people(self, why):
        log(f'{why}: Icepick hides and watches everyone in sight for NPC fidgets (up to {WATCH_FOR // 60} minutes)')
        self.stats['watches'] += 1
        self.clear_alarms()
        start = time.time()
        known = set()
        while True:
            found = self.thief_in_sight()
            if found:
                return self.thief_alarm(found, why)
            st = self.ice.status()
            check_taken_over(self.ice, st)
            alarm = (st.get('guard') or {}).get('alarm') or {}
            if alarm:
                kind, threat = self.person_alarm()
                if kind == 'talk':
                    m = next((m for m in self.people() if m['serial'] == threat['serial']), None)
                    if m and m['distance'] <= CLOSE:
                        return self.run_and_hide(threat, f"Icepick: {alarm['reason']}")
                elif kind is None and (alarm.get('reason') or '').split(' ', 1)[-1].startswith('partner'):
                    pass  # Burgers' own alarm: left for the old way once the watch is over
                elif kind is None and (not self.creature(alarm.get('threat'))
                                       or 'hit points' in (alarm.get('reason') or '')):
                    # a hit, a theft, a trade, "attacking you": the old way
                    return self.get_away_alarm(f"Icepick: {alarm['reason']}")
                if not (alarm.get('reason') or '').split(' ', 1)[-1].startswith('partner'):
                    self.clear_alarms()
            people = self.people()
            unknown = []
            for m in people:
                if m['serial'] in known:
                    continue
                if self.known_npc(m):
                    known.add(m['serial'])
                    if learned_npc(m['serial']) and m['serial'] in self.watched:
                        log(f"{m['name']} fidgeted: an NPC (learned for good)")
                    continue
                unknown.append(m)
                self.watched[m['serial']] = time.time()
            if not unknown:
                log('everyone in sight is a known NPC; back to work')
                return
            if not st['hidden']:
                close = [m for m in unknown if m['distance'] <= CLOSE]
                if close:
                    log(f"{close[0]['name']} is within {close[0]['distance']} tiles: Icepick moves about 10 tiles off")
                    self.step_off(close[0])
                    start = time.time()  # (and watches again from there)
                    continue
                self.hide(self.ice, tries=1)
            if time.time() - start >= WATCH_FOR:
                log(f"{', '.join(m['name'] for m in unknown)} did no fidget in {WATCH_FOR // 60} minutes; back to "
                    'work (someone unknown within 3 tiles moves him off again)')
                return
            time.sleep(3)

    def step_off(self, m):
        """Ride about 10 tiles away from them, away first, and hide (the user: "move 10 tiles away and hide")."""
        import math
        s = self.ice.status()
        if not s['mounted']:
            self.mount()
            s = self.ice.status()
        here, there = (s['x'], s['y']), (m['x'], m['y'])
        areas = mining.load_rules()['areas']
        away = math.atan2(here[1] - there[1], here[0] - there[0]) if here != there else 0.0
        lo, hi = STEP_OFF
        for turn in (0, 30, -30, 60, -60, 90, -90, 120, -120, 150, -150, 180):
            for dist in ((lo + hi) // 2, hi, lo):
                a = away + math.radians(turn)
                spot = (round(there[0] + math.cos(a) * dist), round(there[1] + math.sin(a) * dist))
                if not mining.in_areas(areas, *spot) or not mining.walkable(*spot):
                    continue
                before = self.ice.call('GET', '/status')['lastMessageId']
                try:
                    r = self.ice.walk(spot[0], spot[1], 1)
                except uo.BridgeError as e:
                    if e.code == 409:
                        continue
                    raise
                if any('left the protection' in x['text'].lower()
                       for x in self.ice.call('GET', '/messages', after=before)['messages']):
                    log(f"left the guards' protection near {r['x']},{r['y']}; going back")
                    self.ice.walk(here[0], here[1], 1)
                    continue
                if cheb((r['x'], r['y']), there) >= lo - 1:
                    self.hide(self.ice)
                    return
        log('nowhere about 10 tiles off; hiding where he is')
        self.hide(self.ice)

    def run_and_hide(self, threat, why):
        """Someone within CLOSE spoke to him: ride far off and hide for TALK_HIDE, then back to work (a run and hide
        to review)."""
        name = threat.get('name') or threat['serial']
        log(f'ALARM {why}')
        self.incident({'what': why, 'icepick': {'reason': why, 'threat': threat}, 'burgers': None})
        log(f'{name} spoke to Icepick from close by: he rides far off and hides for {TALK_HIDE // 60} minutes')
        self.icepick_get_away(threat)
        self.hide(self.bur)
        end = time.time() + TALK_HIDE
        while time.time() < end:
            found = self.thief_in_sight()
            if found:
                return self.thief_alarm(found, why)
            st = self.ice.status()
            check_taken_over(self.ice, st)
            if not st['hidden']:
                self.hide(self.ice, tries=1)
            time.sleep(10)
        self.clear_alarms(both=True)
        log(f'{TALK_HIDE // 60} minutes hidden; back to work')

    def get_away_alarm(self, why):
        """The old way, for everything but Icepick's own alarms about people (handle_alarm): hits, thefts, trades,
        "attacking you", Burgers' own alarms, creatures and someone from an earlier incident back in sight."""
        si, sb = self.ice.status(), self.bur.status()
        ai, ab = (si.get('guard') or {}).get('alarm'), (sb.get('guard') or {}).get('alarm')
        reasons = [a['reason'] for a in (ai, ab) if a]
        if reasons and all(GUILD_TAG.search(r) for r in reasons):
            # the guard took a guild tag over someone's name for speech (the user, 2026-11-02: ignore those); someone
            # standing close still sets off the loiter alarm
            log(f'(a guild tag, not speech; carrying on: {reasons[-1]})')
            for c in (self.ice, self.bur):
                c.call('POST', '/guard', on=1)
            return
        # a creature's noise (2026-11-13 01:54, lumberjacking: 'a bull said "*looks furious*"', and Icepick ran from it
        # twice): the guard takes it for talk, but creatures are only dealt with when they hit him (the user,
        # 2026-11-08: "only react to hits"; "Guards!" and stepping away then, creature_attack)
        noise_from = (ai or {}).get('threat') or (ab or {}).get('threat')
        if reasons and all(' said "' in r for r in reasons) and self.creature(noise_from):
            log(f"(a creature's noise, not a person talking; carrying on: {reasons[-1]})")
            for c in (self.ice, self.bur):
                c.call('POST', '/guard', on=1)
            return
        log(f'ALARM {why}')
        theft = any(a and 'gone from the backpack' in a['reason'] for a in (ai, ab))
        # whose own alarm it is (the other one only has the partner's)
        own_ice = ai and not ai['reason'].split(' ', 1)[-1].startswith('partner')
        own_bur = ab and not ab['reason'].split(' ', 1)[-1].startswith('partner')
        threat = (ai or {}).get('threat') or (ab or {}).get('threat')
        if own_ice and ai['reason'].split(' ', 1)[-1].startswith('hit points went down') and not self.person(threat):
            self.creature_attack(why, ai, ab, threat)
            return
        if not ai and not ab:
            # seen again after an incident: no alarm in the bridges, the script raised it
            threat = None
            for m in self.ice.call('GET', '/nearby', range=18)['mobiles']:
                if m['serial'] in self.watch:
                    threat = {'serial': m['serial'], 'name': m['name'], 'x': m['x'], 'y': m['y']}
            own_ice = True
        if self.town_guard(threat):
            for c in (self.ice, self.bur):
                c.call('POST', '/guard', on=1)
            return
        self.incident({'what': why, 'icepick': ai, 'burgers': ab})
        serial = (threat or {}).get('serial')
        if serial not in (None, '0x00000000'):
            # the same person again soon after the last time (say, still standing by the forge when Burgers came
            # back): wait twice as long before coming back again
            self.repeats[serial] = self.repeats.get(serial, 0) + 1 if serial in self.watch else 1
            self.watch[serial] = time.time() + WATCH_AFTER

        self.burgers_away = False
        if own_bur and not own_ice:
            # hidden, he stays where he is and waits it out: a Recall would show him (the user, 2026-11-02); he goes
            # only if he's in plain sight (or is revealed while waiting, see wait_until_gone)
            if sb['hidden']:
                log('Burgers is hidden: he stays put and waits it out')
            else:
                self.burgers_away = self.burgers_get_away()
            self.hide(self.ice)
        elif own_ice:
            waiting_hidden = si['hidden'] and ai and 'stood within' in ai['reason']
            if not waiting_hidden:
                self.icepick_get_away(threat)
            self.hide(self.bur)
        self.wait_until_gone(threat, GONE_AFTER * 2 ** (self.repeats.get(serial, 1) - 1))
        if self.burgers_away:
            self.burgers_back()
            self.burgers_away = False
        # clear the alarms, and make sure the runes are all still there
        for c in (self.ice, self.bur):
            c.call('POST', '/guard', on=1)
        time.sleep(2)
        missing = [w['serial'] for w in self.bur.status()['guard'].get('watching', []) if not w['seen']]
        if theft or missing:
            raise Stop(f'a rune is missing from Burgers\' pack ({", ".join(missing) or "see the alarm"}); '
                       'both are hidden; the loop has stopped')
        log('the stranger has gone; carrying on')

    def creature(self, threat):
        """Whether the one the bridge blamed is a creature: in sight and not a person, or out of sight with a
        creature's name ("a bull", "an eagle")."""
        serial = (threat or {}).get('serial')
        if serial in (None, '0x00000000'):
            return False
        for m in self.ice.call('GET', '/nearby', range=18)['mobiles']:
            if m['serial'] == serial:
                return not m.get('human')
        return ((threat or {}).get('name') or '').lower().startswith(('a ', 'an '))

    def person(self, threat):
        """Whether the one the bridge blamed is a person (a player or an NPC), not a creature. Nobody in sight counts
        as a creature: something hit him that the client doesn't show."""
        serial = (threat or {}).get('serial')
        if serial in (None, '0x00000000'):
            return False
        for m in self.ice.call('GET', '/nearby', range=18)['mobiles']:
            if m['serial'] == serial:
                return bool(m.get('human'))
        return False

    def creature_attack(self, why, ai, ab, threat):
        """A creature hit Icepick (the user, 2026-11-08). His bridge has already said "Guards!" (rules "callGuards"),
        and in town a guard kills a creature at once once it has hit someone. So he only steps about CREATURE_FLEE
        tiles away from it, hides, and carries on as soon as it's gone (killed) or after CREATURE_WAIT seconds."""
        self.incident({'what': why, 'icepick': ai, 'burgers': ab}, kind='fights')
        now = time.time()
        self.creature_hits = [t for t in self.creature_hits if now - t < CREATURE_WINDOW] + [now]
        name = (threat or {}).get('name') or 'the creature'
        serial = (threat or {}).get('serial')
        known = serial not in (None, '0x00000000')
        self.icepick_get_away(threat, CREATURE_FLEE)
        start = time.time()
        while True:
            mobs = {m['serial']: m for m in self.ice.call('GET', '/nearby', range=18)['mobiles']}
            m = mobs.get(serial) if known else None
            if known and (m is None or m.get('dead')):
                log(f'creature: {name} is gone (killed by the guards?) after {time.time() - start:.0f} s')
                break
            if time.time() - start >= CREATURE_WAIT:
                log(f'creature: {name} is ' + (f"still {m['distance']} tiles away" if m else 'not in sight')
                    + f' after {CREATURE_WAIT} s; carrying on')
                break
            if not self.ice.status()['hidden']:
                self.hide(self.ice, tries=1)
            time.sleep(3)
        self.check_poison()
        if len(self.creature_hits) >= CREATURE_STRIKES:
            self.leave_safe()
            raise Stop(f'creatures have hit Icepick {len(self.creature_hits)} times in {CREATURE_WINDOW // 60} '
                       'minutes; both are hidden; the loop has stopped')
        s = self.ice.status()
        if s['hits'] < LOW_HITS * s['hitsMax']:
            log(f"creature: Icepick has {s['hits']}/{s['hitsMax']} hits; he waits hidden until he has "
                f"{int(LOW_HITS * s['hitsMax'])}")
            while s['hits'] < LOW_HITS * s['hitsMax']:
                if not s['hidden']:
                    self.hide(self.ice, tries=1)
                time.sleep(10)
                s = self.ice.status()
        for c in (self.ice, self.bur):
            c.call('POST', '/guard', on=1)
        log(f"creature: carrying on (Icepick {s['hits']}/{s['hitsMax']} hits)")

    def town_guard(self, threat):
        """Whether the person an alarm is about is a town guard: his paperdoll says "<name> the guard". One found is
        kept in state.json (`town_guards`) and added to both characters' "npcs" rules, so their bridges leave him
        alone from then on (the user, 2026-11-09: Icepick ran from Olinda, the guard who had killed the snake)."""
        serial = (threat or {}).get('serial')
        guards = self.state.setdefault('town_guards', {})
        if serial in guards:
            return True
        if serial in (None, '0x00000000') or serial in self.not_guards or not self.person(threat):
            return False
        title = None
        for c in (self.ice, self.bur):
            try:
                answer = c.call('POST', '/paperdoll', serial=serial)
                title = ((answer or [{}])[0].get('title') or '').strip()
                break
            except uo.BridgeError:
                continue  # too far off for this one
        name = (threat or {}).get('name') or serial
        log(f'paperdoll of {name} ({serial}): {title!r}')
        if not title or not (GUARD_TITLE.search(title) or NPC_TITLE.search(title)):
            self.not_guards.add(serial)
            return False
        guards[serial] = name
        self.state['town_guards'] = dict(list(guards.items())[-100:])
        self.save_state()
        b = self.bur.status()
        burgers_rules(bank=cheb((b['x'], b['y']), OCLLO_BANK) <= 10)
        icepick_rules()
        self.watch.pop(serial, None)
        kind = 'town guard' if GUARD_TITLE.search(title) else 'townsperson'
        log(f'{name} is a {kind} ("{title}"), not a stranger: no run and hide, carrying on (both bridges leave '
            'them alone now)')
        return True

    def check_poison(self):
        """The user, 2026-11-09: after an attack make sure Icepick isn't poisoned, above all by a snake. He drinks a
        cure potion if he has one; otherwise he waits hidden for it to wear off. Still poisoned after POISON_WAIT
        seconds, or his hits below LOW_HITS: both are parked and the loop stops for the user."""
        s = self.ice.status()
        if not s.get('poisoned'):
            return
        log(f"Icepick is poisoned ({s['hits']}/{s['hitsMax']} hits)")
        start, drunk = time.time(), 0
        while s.get('poisoned'):
            potion = next(iter(self.cure_potions(self.ice)), None)
            if potion and drunk < 3:
                drunk += 1
                log('Icepick drinks a cure potion')
                self.ice.call('POST', '/use', serial=potion)
                time.sleep(3)
            elif time.time() - start > POISON_WAIT or s['hits'] < LOW_HITS * s['hitsMax']:
                how = self.leave_safe()
                raise Stop(f"Icepick is still poisoned ({s['hits']}/{s['hitsMax']} hits) after "
                           f"{time.time() - start:.0f} s, " + (f'{drunk} cure potions' if drunk else 'with no cure potion')
                           + f'. Parked: {how}')
            else:
                if not s['hidden']:
                    self.hide(self.ice, tries=1)
                time.sleep(3)
            s = self.ice.status()
        log(f"Icepick is no longer poisoned ({s['hits']}/{s['hitsMax']} hits, after {time.time() - start:.0f} s)")

    def cure_potions(self, c):
        """The cure potions in a character's pack, loose or in a bag in it (not in the spellbook)."""
        found = []
        for i in c.pack():
            if i.get('graphic') == CURE_POTION:
                found.append(i['serial'])
            elif i.get('container') and 'spellbook' not in (i.get('type') or ''):
                try:
                    found += [x['serial'] for x in c.call('GET', '/contents', serial=i['serial'])['items']
                              if x.get('graphic') == CURE_POTION]
                except uo.BridgeError:
                    pass
        return found

    def icepick_get_away(self, threat, flee=FLEE):
        """Ride straight away from the stranger (the user, 2026-11-01: not along the route, which can snag) to an
        open spot about `flee` tiles from them (FLEE; CREATURE_FLEE for a creature) inside Icepick's areas (the
        corridor or the open town east of it), trying the directions nearest to straight away first (if the only
        way out is past them, past them), then hide. Never just hide on the spot unless there's nowhere at all to
        go."""
        import math
        s = self.ice.status()
        if not s['mounted']:
            self.mount()
        s = self.ice.status()
        here = (s['x'], s['y'])
        tx, ty = (threat['x'], threat['y']) if threat else here
        areas = mining.load_rules()['areas']
        away = math.atan2(here[1] - ty, here[0] - tx) if here != (tx, ty) else random.uniform(0, 2 * math.pi)
        tried = set()
        # nearest to straight away first; in the canyon, with the stranger at the mouth, the only way out is past
        # them (deeper in is off limits), so the last tries go round to the far side of them
        for turn in (0, 20, -20, 40, -40, 60, -60, 80, -80, 100, -100, 120, -120, 140, -140, 160, -160, 180):
            for dist in (flee + 2, flee + 6, flee - 2):
                a = away + math.radians(turn)
                spot = (round(tx + math.cos(a) * dist), round(ty + math.sin(a) * dist))
                if spot in tried or not mining.in_areas(areas, *spot) or not mining.walkable(*spot):
                    continue
                tried.add(spot)
                before = self.ice.call('GET', '/status')['lastMessageId']
                try:
                    r = self.ice.walk(spot[0], spot[1], 1)
                except uo.BridgeError as e:
                    # no way there from here (the client's path finder): the next spot (2026-11-03 08:43, by the
                    # forge, this ended the loop with Icepick part way)
                    if e.code == 409:
                        continue
                    raise
                new = self.ice.call('GET', '/messages', after=before)['messages']
                if any('left the protection' in m['text'].lower() for m in new):
                    # the guards' edge is closer than thought: straight back where he was, another direction
                    log(f'left the guards\' protection near {r["x"]},{r["y"]}; going back')
                    self.ice.walk(here[0], here[1], 1)
                    continue
                if cheb((r['x'], r['y']), (tx, ty)) >= flee - 4:
                    log(f'Icepick got away to {r["x"]},{r["y"]} ({cheb((r["x"], r["y"]), (tx, ty))} tiles from {tx},{ty})')
                    self.hide(self.ice)
                    return
        log(f'Icepick found nowhere {flee} tiles off; hiding where he is')
        self.hide(self.ice)

    def rune(self, key):
        """The serial of Burgers' rune for `key`, checked by its name first. A single click is refused during an
        alarm (until the bridge allows it); then the name checked earlier in this run stands."""
        want = RUNE_NAMES[key]
        try:
            lines = self.bur.call('POST', '/name', serial=self.runes[key])[0]['lines']
        except Alarm:
            log(f'(rune for {want} not re-checked during the alarm; it was checked at the start)')
            return self.runes[key]
        if any(want in line.lower() for line in lines):
            return self.runes[key]
        log(f"the rune {self.runes[key]} says {lines}, not \"{want}\"; looking for the right one")
        candidates = [i['serial'] for i in self.bur.pack() if i.get('graphic') in RUNE_GRAPHICS]
        for answer in self.bur.call('POST', '/name', serial=','.join(candidates)):
            if any(want in line.lower() for line in answer['lines']):
                self.runes[key] = answer['serial']
                return answer['serial']
        raise Stop(f'Burgers has no rune named "{want}"')

    def recall(self, key):
        self.burgers_sent = key
        serial = self.rune(key)
        for attempt in range(3):
            try:
                b = self.bur.status()
                r = self.bur.call('POST', '/cast', spell=RECALL, target=serial)
                # the bridge can answer on a message (Razor's "Black Pearl amount is now 4!") a moment before the
                # teleport lands; that once read as a failed recall and stopped the loop (2026-11-03 18:57)
                for _ in range(8):
                    if r.get('moved'):
                        break
                    time.sleep(0.5)
                    s = self.bur.status()
                    r['moved'] = cheb((s['x'], s['y']), (b['x'], b['y'])) > 5
                if not r.get('moved') and any('world save' in m['text'].lower() for m in r.get('messages', [])):
                    # a world save began as he cast (2026-11-13 01:35, lumberjacking): the server held everything,
                    # the target cursor came 8 s later, after "world save complete", and the loop had stopped with him
                    # in sight. Wait for the save to finish, cancel the late cursor, and cast again
                    last = max([m['id'] for m in r.get('messages', [])] or [0])
                    done = any('save complete' in m['text'].lower() for m in r.get('messages', []))
                    for _ in range(0 if done else 60):
                        if any('save complete' in m['text'].lower()
                               for m in self.bur.call('GET', '/messages', after=last)['messages']):
                            break
                        time.sleep(1)
                    time.sleep(1)
                    self.bur.call('POST', '/cancel')
                    log(f"a world save held up Burgers' Recall ({RUNE_NAMES[key]}); casting again")
                    continue
                if not r.get('moved') and self.bur.status().get('targeting'):
                    # the bridge answered on another message before the cursor came (2026-11-13 02:25: "It begins to
                    # rain."; the loop stopped with him at the bank, cursor up): answer the cursor with the rune
                    log(f"Burgers' Recall cursor ({RUNE_NAMES[key]}) came after the answer; aiming it at the rune")
                    try:
                        uo.call(self.bur.info, 'POST', '/target', serial=serial)
                    except uo.BridgeError as e:
                        if e.code != 423:
                            raise
                        uo.call(self.bur.info, 'POST', '/resume')  # the teleport says nothing: taken for silence
                    for _ in range(8):
                        s = self.bur.status()
                        r['moved'] = cheb((s['x'], s['y']), (b['x'], b['y'])) > 5
                        if r['moved']:
                            break
                        time.sleep(0.5)
                return r
            except Fizzled:
                time.sleep(2)
        raise Stop(f"Burgers' Recall ({RUNE_NAMES[key]}) fizzled three times")

    def burgers_get_away(self):
        s = self.bur.status()
        if s['mana'] >= 11:
            log('Burgers recalls away to the Mining Start rune')
            r = self.recall('start')
            self.hide(self.bur)
            return r.get('moved', False)
        self.hide(self.bur)
        return False

    def burgers_back(self):
        while self.bur.status()['mana'] < 11:
            time.sleep(15)
        self.recall('forge')
        self.burgers_to_wait()

    def burgers_to_wait(self):
        """Burgers to his waiting spot (the forge rune lands him by the forge), and hidden."""
        b = self.bur.status()
        if (b['x'], b['y']) != BURGERS_WAIT:
            self.bur.walk(*BURGERS_WAIT, 0)
        self.hide(self.bur)

    def to_burgers(self):
        """Icepick up next to Burgers, for a trade or a gate."""
        b = self.bur.status()
        s = self.ice.status()
        if cheb((s['x'], s['y']), (b['x'], b['y'])) <= 1 and (s['x'], s['y']) != (b['x'], b['y']):
            return
        spot = ICE_MEET if cheb(ICE_MEET, (b['x'], b['y'])) == 1 else next(
            (b['x'] + dx, b['y'] + dy) for dx, dy in NEXT_TO if mining.walkable(b['x'] + dx, b['y'] + dy, learned=False))
        self.travel(spot)
        self.ice.walk(*spot, 0)

    def step_aside(self, c, avoid):
        """One step for Burgers to a free tile next to him (off a gate, or to show himself for a trade)."""
        s = c.status()
        here = (s['x'], s['y'])
        for dx, dy in NEXT_TO:
            sp = (here[0] + dx, here[1] + dy)
            if sp not in avoid and mining.walkable(*sp, learned=False) and all(cheb(sp, a) <= 2 for a in avoid[:1]):
                c.walk(*sp, 0)
                return sp
        return None

    def wait_until_gone(self, threat, gone_after=GONE_AFTER):
        log(f"waiting until {(threat or {}).get('name') or 'the stranger'} has been out of sight for {gone_after} seconds")
        start = time.time()
        serial = (threat or {}).get('serial')
        last_seen = time.time()
        while True:
            found = self.thief_in_sight()
            if found:
                return self.thief_alarm(found, f"the thief {found[0].get('name') or found[0]['serial']} turned up")
            if serial and learned_npc(serial):
                # it did an NPC's idle fidget and the guard learned it (Sheridan and Chandra, 2026-11-03): no stranger
                log(f"{(threat or {}).get('name') or serial} turned out to be a town NPC (the guard learned it); carrying on")
                self.watch.pop(serial, None)
                return
            seen = False
            for c in (self.ice, self.bur):
                s = c.status()
                a = (s.get('guard') or {}).get('alarm') or {}
                t = a.get('threat') or {}
                if t.get('visible'):
                    seen = True
                if serial:
                    for m in c.call('GET', '/nearby', range=18)['mobiles']:
                        if m['serial'] == serial:
                            seen = True
                if not s['hidden']:
                    if c is self.bur and not self.burgers_away and cheb((s['x'], s['y']), BURGERS_WAIT) <= 15:
                        # revealed while waiting it out (detect hidden, say): now he goes
                        log('Burgers has been revealed; he recalls away')
                        self.burgers_away = self.burgers_get_away()
                    else:
                        self.hide(c, tries=1)
            if seen:
                last_seen = time.time()
            if time.time() - last_seen >= gone_after:
                return
            if time.time() - start > GIVE_UP_WAITING + gone_after:
                raise Stop(f'the stranger ({(threat or {}).get("name") or "?"}) still hasn\'t gone after '
                           f'{GIVE_UP_WAITING // 60} minutes; both are hidden; the loop has stopped')
            time.sleep(5)

    def hide(self, c, tries=4):
        """Hide, always mounted first (the user, 2026-11-01: a horse standing next to a hidden rider gives him
        away). Icepick gets back on McGee; Burgers never gets off his horse."""
        if c is self.ice and not self.ice.status()['mounted']:
            self.mount()
        elif c is self.bur and not self.bur.status()['mounted']:
            log('Burgers is not riding; hiding anyway')
        return c.hide(tries)

    # ---- moving Icepick ----

    def mcgee(self):
        for m in self.ice.call('GET', '/nearby', range=18)['mobiles']:
            if m['serial'] == mining.HORSE:
                return m
        return None

    def mount(self, retame=True):
        if self.ice.status()['mounted']:
            return
        h = self.mcgee()
        if not h:
            raise Stop('McGee is nowhere in sight; Icepick is on foot')
        # (not on the "yourPet" flag alone: the client only learns it from a status the server may not have sent
        # since a login.) He stops listening: keep_mcgee comes back for him and the mount below tells.
        if h['distance'] > 1 and not mining.in_areas(mining.load_rules()['areas'], h['x'], h['y']):
            # he has wandered off the agent's area, where the bridge won't walk (2026-12-11 06:27: McGee at
            # 1194,1899 by the south end of the route, "403: that spot is outside the agent's area"): call him in
            self.ice.call('POST', '/say', text='all follow me')
            for _ in range(10):
                time.sleep(1)
                h = self.mcgee() or h
                if h['distance'] <= 1 or mining.in_areas(mining.load_rules()['areas'], h['x'], h['y']):
                    break
        if h['distance'] > 1:
            self.ice.walk(h['x'], h['y'], 1)
        r = {'messages': []}
        try:
            r = self.ice.call('POST', '/mount', serial=mining.HORSE)
        except uo.BridgeError as e:
            if 'already riding' not in (e.message or ''):
                raise
        if not self.ice.status()['mounted']:
            time.sleep(1.5)  # the mount can land a moment late (2026-12-17 19:42: "gone wild", yet he was riding)
            if self.ice.status()['mounted']:
                return
            said = [m['text'] for m in r.get('messages', [])][-1:]
            if any('must wait' in s for s in said):
                # the action cooldown, not McGee refusing (2026-12-18 10:51: "gone wild" on "You must wait to
                # perform another action."; the taming said "looks tame already"): wait it out and mount again
                time.sleep(2)
                try:
                    r = self.ice.call('POST', '/mount', serial=mining.HORSE)
                except uo.BridgeError as e:
                    if 'already riding' not in (e.message or ''):
                        raise
                if self.ice.status()['mounted']:
                    return
                said = [m['text'] for m in r.get('messages', [])][-1:]
            h = self.mcgee()
            if h and h['distance'] > 1:
                # a step away when the mount came (he wanders): not wild, try once more
                self.ice.walk(h['x'], h['y'], 1)
                try:
                    self.ice.call('POST', '/mount', serial=mining.HORSE)
                except uo.BridgeError as e:
                    if 'already riding' not in (e.message or ''):
                        raise
                if self.ice.status()['mounted']:
                    return
            if retame:
                # he won't let Icepick ride: gone wild (the user, 2026-11-02)
                return self.retame_mcgee(f"he won't let Icepick ride {said}")
            raise Stop(f"Icepick couldn't get back on McGee {said}")

    # the server's answers to Animal Taming
    TAMED = ('accept you as master', 'looks tame already')
    TAME_AGAIN = ('fail to tame', 'too far', "can't see", 'cannot be seen', 'angry', 'anger', 'must wait', 'busy')
    TAME_NEVER = ('no chance', 'cannot be tamed', "can't tame", 'too many owners', 'someone else', 'not tamable')

    def retame_mcgee(self, why):
        """McGee has gone wild: he stops listening or won't let Icepick ride. Icepick tames him again with Animal Taming
        (the user, 2026-11-02: even at his low skill it works), then gets on and carries on. That needs bridge 3 (a
        target for /skill, from build cuo-agent16); before that the loop stops with Icepick next to him for the user."""
        log(f'McGee has gone wild: {why}')
        self.stats['retames'] = self.stats.get('retames', 0) + 1
        if self.ice.status().get('bridge', 0) < 3:
            h = self.mcgee()
            if h and h['distance'] > 1:
                try:
                    self.ice.walk(h['x'], h['y'], 1)
                except uo.BridgeError:
                    pass
            raise Stop(f"McGee has gone wild ({why}). Icepick is standing next to him, on foot; tame him by hand "
                       "(Animal Taming), then tell me to carry on. From the next client build Icepick does it himself")
        for attempt in range(1, TAME_TRIES + 1):
            self.check_guard()
            if self.ice.status()['mounted']:
                log('McGee: Icepick is riding him after all; not wild, carrying on')
                return
            h = self.mcgee()
            if not h:
                raise Stop('McGee has gone wild and wandered out of sight; Icepick is on foot')
            if h['distance'] > 1:
                self.ice.walk(h['x'], h['y'], 1)
            start = self.ice.status()['lastMessageId']
            try:
                self.ice.call('POST', '/skill', id=TAMING, target=mining.HORSE)
            except uo.BridgeError as e:
                if e.code == 409:  # he wandered off a step: after him again
                    continue
                raise
            # taming takes a few seconds of coaxing after the start; the answer comes as a system message
            result, deadline = None, time.time() + 25
            while result is None and time.time() < deadline:
                time.sleep(1)
                for m in self.ice.call('GET', '/messages', after=start)['messages']:
                    low = m['text'].lower()
                    if any(k in low for k in self.TAMED):
                        result = 'tamed'
                    elif any(k in low for k in self.TAME_NEVER):
                        result = 'never'
                    elif any(k in low for k in self.TAME_AGAIN):
                        result = result or 'again'
            if result == 'tamed':
                log(f'Icepick tamed McGee again (try {attempt})')
                self.mount(retame=False)
                self.ice.call('POST', '/say', text='all follow me')
                return
            if result == 'never':
                raise Stop(f"McGee has gone wild ({why}) and the server says Icepick can't tame him; he's on foot")
            time.sleep(TAME_GAP)
        raise Stop(f'McGee has gone wild ({why}); {TAME_TRIES} taming tries failed. Icepick is next to him, on foot')

    def keep_mcgee(self):
        """The user, 2026-11-02 23:00: if McGee is stuck, or more than MCGEE_NEAR tiles away, Icepick goes and gets
        him at once (a horse left too far behind may go wild), then carries on with what he was doing. Stuck: more
        than 2 tiles off and no closer for MCGEE_STUCK seconds. He once stood on the rocks 6 tiles off and 13 higher
        while Icepick dug and walked on, and the check after each walk didn't see it (22:56)."""
        s = self.ice.status()
        if s['mounted']:
            self.mcgee_far = None
            return
        h = self.mcgee()
        now = time.time()
        if h and h['distance'] <= 2:
            self.mcgee_far = None
            return
        if h and h['distance'] <= MCGEE_NEAR:
            if self.mcgee_far is None or h['distance'] < self.mcgee_far[0]:
                self.mcgee_far = (h['distance'], now)  # off a little, or coming closer: give him a moment
                return
            if now - self.mcgee_far[1] < MCGEE_STUCK:
                return
            why = f"McGee is stuck {h['distance']} tiles away at {h['x']},{h['y']}"
        else:
            why = f"McGee is {h['distance']} tiles away" if h else 'McGee is out of sight'
        log(why + '; Icepick goes to get him')
        back = (s['x'], s['y'])
        self.mount()
        self.mcgee_far = None
        # back to where he was, and off again to carry on (the horse is then on his own tile)
        self.walk_to(back)
        self.dismount()

    def dismount(self):
        if self.ice.status()['mounted']:
            self.ice.call('POST', '/dismount')
            self.ice.call('POST', '/say', text='all follow me')

    def check_mount_fatigue(self):
        new = [m for m in self.ice.call('GET', '/messages', after=self.fatigue_seen)['messages']]
        if new:
            self.fatigue_seen = max(m['id'] for m in new)
        # "Your mount is very fatigued." (a warning) or "Your mount is too fatigued to move." (it has stopped)
        s = self.ice.status()
        if s['stamina'] < s['staminaMax'] // 4:
            # Icepick himself is worn out (overloaded, every step costs him stamina): the horse trick doesn't help;
            # rest hidden on the horse until he's fresh
            log(f"Icepick is worn out (stamina {s['stamina']}/{s['staminaMax']}, weight {s['weight']}/"
                f"{s['weightMax']}); resting hidden until he's fresh")
            self.hide(self.ice)
            for _ in range(60):
                self.check_guard()
                time.sleep(5)
                s = self.ice.status()
                if s['stamina'] >= s['staminaMax']:
                    break
            # the horse's complaints from before the rest are old news
            later = self.ice.call('GET', '/messages', after=self.fatigue_seen)['messages']
            if later:
                self.fatigue_seen = max(m['id'] for m in later)
            return
        if any('fatigued' in m['text'].lower() for m in new) and s['mounted']:
            log('McGee is tired: dismount, "all follow me", mount again')
            self.ice.call('POST', '/dismount')
            self.ice.call('POST', '/say', text='all follow me')
            time.sleep(1)
            self.mount()

    def travel_route(self, target, during_alarm=False, reach=15):
        """Ride along the route to waypoint `target`, taking short cuts (see mining.walk_route)."""
        if not self.ice.status()['mounted']:
            self.mount()
        self.back_into_area(mining.load_rules()['areas'])
        s = self.ice.status()
        x, y = s['x'], s['y']
        i = mining.nearest(self.points, x, y)
        step = 1 if target >= i else -1
        while cheb(self.points[target], (x, y)) > 1:
            if not during_alarm:
                self.check_guard()
            ahead = [j for j in range(i + step, target + step, step) if cheb(self.points[j], (x, y)) <= reach]
            ahead.reverse()
            moved = False
            for j in ahead[:6]:
                r = self.ice.walk(self.points[j][0], self.points[j][1], 1)
                x, y = r['x'], r['y']
                if r['arrived']:
                    i, moved = j, True
                    break
            if not moved:
                raise Stop(f"Icepick couldn't ride on from {x},{y} towards waypoint {target} {self.points[target]}")
            if not during_alarm:
                self.check_mount_fatigue()

    def learn_obstacles(self):
        """Record any building made of items the client can see (the map files don't show them; the user,
        2026-11-01, after Icepick rode into one): the planner then goes round it."""
        new = mining.add_obstacles(self.ice.call('GET', '/nearby', range=18)['items'])
        if new:
            log(f'learned {new} more tiles of buildings the map doesn\'t show')

    def travel(self, spot):
        """Ride to a spot along a path planned in advance on the map (mining.plan_path), in one smooth ride by the
        bridge (/travel: the next stretch starts before the current one ends). The user, 2026-11-01: not along the
        mountain, and not stopping every ten tiles. If the ride gets stuck (a house the map doesn't show), plan again
        from where he got to; after that, short straight hops."""
        self.mount()
        areas = mining.load_rules()['areas']
        for attempt in range(3):
            self.learn_obstacles()
            s = self.ice.status()
            here = (s['x'], s['y'])
            if cheb(here, spot) <= 1:
                self.check_mount_fatigue()
                return
            # a long trip follows the user's recorded ride where it can; otherwise a path planned on the map. Not the
            # ride while a gate is open: its points aren't checked against the map, and one ran over the gate's far end
            ride = attempt == 0 and not mining.gates_open()
            path = (mining.ride_path(here, spot, areas) if ride else None) or mining.plan_path(here, spot, areas)
            if not path and mining.gates_open():
                log(f'no way round the open gate from {here}; waiting for it to close')
                time.sleep(mining.gates_open() + 1)
                continue
            if not path:
                log(f'the map shows no way from {here} to {spot}')
                break
            r = self.ice.call('POST', '/travel', path=';'.join(f'{x},{y}' for x, y in path[:200]))
            # a tired horse stalls a ride: after every ride, arrived or not, see to him (the user, 2026-11-02)
            self.check_mount_fatigue()
            if r['arrived']:
                return
            log(f"ride to {spot} stopped at {r['x']},{r['y']} ({r.get('stopped')}); planning again")
            if r.get('stopped') == 'left the area':
                self.back_into_area(areas)
        self.hop_to(spot)

    def back_into_area(self, areas):
        """The client's path finder can step a tile out of Icepick's areas going round something, and the bridge
        stops every walk the moment it sees him outside, even one back in (2026-11-05 09:38: stuck at 1099,1649 and
        the loop stopped). Step back onto the nearest walkable tile inside, one tile at a time, a few tries."""
        for _ in range(12):
            s = self.ice.status()
            here = (s['x'], s['y'])
            if mining.in_areas(areas, *here):
                return True
            for ring in (1, 2, 3):
                inside = [(here[0] + dx, here[1] + dy) for dx in range(-ring, ring + 1) for dy in range(-ring, ring + 1)
                          if max(abs(dx), abs(dy)) == ring and mining.in_areas(areas, here[0] + dx, here[1] + dy)
                          and mining.walkable(here[0] + dx, here[1] + dy)]
                if inside:
                    break
            if not inside:
                return False
            try:
                self.ice.walk(*random.choice(inside), 0)
            except uo.BridgeError as e:
                if e.code not in (403, 409):
                    raise
            time.sleep(0.5)
        s = self.ice.status()
        ok = mining.in_areas(areas, s['x'], s['y'])
        log(f"back inside the area at {s['x']},{s['y']}" if ok else f"couldn't get back inside the area from {s['x']},{s['y']}")
        return ok

    def hop_to(self, spot):
        """The fallback: short straight hops of up to 16 tiles, each to a walkable tile inside Icepick's areas."""
        import math
        areas = mining.load_rules()['areas']
        self.back_into_area(areas)
        s = self.ice.status()
        here = (s['x'], s['y'])
        for _ in range(40):
            if cheb(here, spot) <= 1:
                return
            if cheb(here, spot) <= 16:
                hops = [spot]
            else:
                a = math.atan2(spot[1] - here[1], spot[0] - here[0])
                hops = []
                for length in (16, 12, 8):
                    for turn in (0, 15, -15, 30, -30, 45, -45):
                        p = (round(here[0] + math.cos(a + math.radians(turn)) * length),
                             round(here[1] + math.sin(a + math.radians(turn)) * length))
                        if mining.in_areas(areas, *p) and mining.walkable(*p) and p not in hops:
                            hops.append(p)
            moved = False
            for hop in hops[:6]:
                try:
                    r = self.ice.walk(hop[0], hop[1], 1)
                except uo.BridgeError as e:
                    if e.code not in (403, 409):
                        raise
                    continue
                if (r['x'], r['y']) != here and cheb((r['x'], r['y']), spot) < cheb(here, spot):
                    here, moved = (r['x'], r['y']), True
                    break
            if not moved:
                break
        if cheb(here, spot) > 1:
            log(f'no way on from {here} to {spot}; along the route instead')
            self.travel_route(mining.nearest(self.points, *spot), reach=15)
            self.ice.walk(spot[0], spot[1], 1)

    def gate_to(self, end, toward=None):
        """From the forge: Burgers opens a gate on a rune (checked by name) and Icepick rides through to its far end,
        then off it toward `toward` (where he's going next) when given. Returns False (and nothing is cast) if
        Burgers' mana doesn't come back to full within MANA_WAIT."""
        deadline = time.time() + MANA_WAIT
        while True:
            b = self.bur.status()
            if b['mana'] >= b['manaMax'] >= 40:
                break
            if time.time() > deadline:
                log(f"Burgers' mana is {b['mana']}/{b['manaMax']}; no gate")
                return False
            self.check_guard()
            time.sleep(10)
        self.to_burgers()
        b = self.bur.status()
        gate_tile = (b['x'], b['y'])
        r = None
        for attempt in range(2):
            try:
                r = self.bur.call('POST', '/cast', spell=GATE_TRAVEL, target=self.rune(end))
                break
            except Fizzled:
                continue
        if r is None:
            log('the gate fizzled twice; riding instead')
            self.hide(self.bur)
            return False
        if not any('magical gate' in m['text'].lower() for m in r['messages']):
            log(f"the gate didn't open ({[m['text'] for m in r['messages']][-1:]})")
            self.hide(self.bur)
            return False
        self.stats['gates'] += 1
        mining.gate_opened(gate_tile, GATE_ENDS[end])
        # off the gate (it opens on his own tile), so Icepick can come through
        s = self.ice.status()
        start = (s['x'], s['y'])
        self.step_aside(self.bur, [start, gate_tile])
        # Up to three steps onto the gate (2026-11-17: about half the gates that day ended "did not go through; still
        # at 1141,1850", Icepick never leaving his tile next to it, and the user saw him ride past the open gate
        # afterwards). Each miss is logged with where both were, and Burgers steps off again if he's still on it.
        arrived = False
        for attempt in range(3):
            # walk onto the moongate where Icepick's client sees it, not where Burgers stood (the user, 2026-11-17:
            # "why can't you just detect where the gate is and walk into it")
            gates = [(i['x'], i['y']) for i in self.ice.call('GET', '/nearby', range=5)['items']
                     if 'moongate' in (i.get('type') or '') and i.get('x') is not None]
            if gates:
                seen = min(gates, key=lambda g: cheb(g, gate_tile))
                if seen != gate_tile:
                    log(f"gate to {end}: the moongate is at {seen[0]},{seen[1]}, not on Burgers' tile {gate_tile[0]},{gate_tile[1]}")
                    gate_tile = seen
            elif attempt == 0:
                log(f"gate to {end}: Icepick's client shows no moongate within 5 tiles; stepping onto Burgers' tile")
            try:
                w = self.ice.walk(gate_tile[0], gate_tile[1], 0)
            except uo.BridgeError as e:
                if e.code not in (403, 409):
                    raise
                w = {'error': f'{e.code} {e}'}
            # the jump through the gate lands a moment after the step onto it
            for _ in range(8):
                s = self.ice.status()
                arrived = cheb((s['x'], s['y']), GATE_ENDS[end]) <= 3
                if arrived:
                    break
                time.sleep(0.5)
            if arrived or cheb((s['x'], s['y']), gate_tile) > 2:
                break
            b = self.bur.status()
            log(f"gate to {end}, step {attempt + 1}: Icepick at {s['x']},{s['y']} (the walk said "
                f"{ {k: w.get(k) for k in ('arrived', 'walking', 'x', 'y', 'error') if k in w} }), "
                f"Burgers at {b['x']},{b['y']}, the gate at {gate_tile[0]},{gate_tile[1]}")
            if (b['x'], b['y']) == gate_tile:
                self.step_aside(self.bur, [(s['x'], s['y']), gate_tile])
        log(f"gate to {end}: Icepick {'came out at' if arrived else 'did not go through; still at'} {s['x']},{s['y']}")
        self.hide(self.bur)
        if arrived:
            self.off_the_gate(GATE_ENDS[end], toward)
        return arrived

    def off_the_gate(self, gate, toward):
        """Off the far end of a gate so the next ride doesn't take him back through it: from the gate tile, two tiles
        straight toward where he's going next. It used to be one step to the south-east whatever came next, and a
        ride west from there went back over the gate and out by the forge about one middle-gate trip in four
        (30 of 111 from 2026-11-01 to 11-08; the user saw it on 2026-11-08 17:34)."""
        import math
        areas = mining.load_rules()['areas']
        spots = []
        if toward is not None:
            a = math.atan2(toward[1] - gate[1], toward[0] - gate[0])
            for turn in (0, 45, -45, 90, -90):
                b = a + math.radians(turn)
                dx, dy = round(math.cos(b)), round(math.sin(b))
                spots.append(((gate[0] + dx, gate[1] + dy), (gate[0] + 2 * dx, gate[1] + 2 * dy)))
        spots.append(((gate[0] + 1, gate[1] + 1), (gate[0] + 1, gate[1] + 1)))
        for step, spot in spots:
            if not all(mining.in_areas(areas, *t) and mining.walkable(*t, learned=False) for t in (step, spot)):
                continue
            try:
                self.ice.walk(spot[0], spot[1], 0)
                return
            except uo.BridgeError as e:
                if e.code != 409:
                    raise
        log(f'no way off the gate at {gate[0]},{gate[1]} toward {toward}; riding on from it')

    def to_start(self):
        """To the top of the route: straight to Burgers at the forge and through his gate to the Mining Start rune
        (the user, 2026-11-01); ride only if there's no gate."""
        s = self.ice.status()
        if cheb((s['x'], s['y']), START) <= 4:
            return
        if not self.gate_to('start'):
            self.travel(START)

    def go_to(self, spot):
        """Get Icepick to a spot to dig from: on foot for a short hop (McGee follows), riding for anything longer."""
        s = self.ice.status()
        here = (s['x'], s['y'])
        if here == spot:
            return
        self.check_mount_fatigue()
        if not s['mounted'] and cheb(here, spot) <= FOOT_HOP:
            self.walk_to(spot)
            h = self.mcgee()
            if h and h['distance'] > 2:
                time.sleep(3)  # give him time to catch up (the user, 2026-11-01: 3 seconds; 5 was more than needed)
                h = self.mcgee()
            if not h or h['distance'] > MCGEE_NEAR:
                log('McGee fell behind; going back for him')
                self.mount()
                self.walk_to(spot)
            return
        if cheb(here, spot) > 15:
            # a long way (back from the forge, say): through a gate to the nearer end if Burgers can, else ride
            if cheb(here, mining.FORGE_SPOT) <= 3 or cheb(here, BURGERS_WAIT) <= 3:
                # the gate end nearest the spot on the map (the route winds too much to compare along it)
                end = min(GATE_ENDS, key=lambda e: cheb(GATE_ENDS[e], spot))
                b = self.bur.status()
                if cheb(GATE_ENDS[end], spot) + 40 < cheb(here, spot) and b['mana'] >= b['manaMax'] >= 40 \
                        and not self.saving_mana_for_bank():
                    self.gate_to(end, spot)
            self.travel(spot)
        else:
            self.mount()
        self.walk_to(spot)

    def walk_to(self, spot):
        try:
            return self.ice.walk(spot[0], spot[1], 0)
        except uo.BridgeError as e:
            if e.code == 409 and 'no path' in e.message:
                raise NoWay(spot)
            raise

    def go_to_any(self, t, rocks):
        """The chosen spot can't be reached: try the block's other spots, nearest first. Returns the spot, or None."""
        s = self.ice.status()
        stands = sorted({st for r, st in t['pairs'] if r in rocks}, key=lambda st: cheb(st, (s['x'], s['y'])))
        for st in stands[:4]:
            try:
                self.go_to(st)
                return st
            except NoWay:
                continue
        return None

    # ---- digging ----

    def shovels(self):
        return [i['serial'] for i in self.ice.pack() if i.get('graphic') in mining.SHOVELS]

    def too_heavy_to_dig(self, weight):
        return weight > HEAVY or weight + self.biggest_dig > LIMIT

    def heavy(self):
        return self.too_heavy_to_dig(self.ice.status()['weight'])

    def dig_block(self, n):
        t = self.targets[n]
        if self.heavy():
            self.forge_visit('a full pack')
        if not self.shovels():
            self.forge_visit('no shovels')
        rock, stand, others = mining.choose(t)
        rocks = [rock] + others
        try:
            self.go_to(stand)
        except NoWay:
            if self.go_to_any(t, rocks) is None:
                log(f'block {t["block"]}: no way to any spot to dig it from; moving on')
                return
        self.dismount()
        tried = 0
        for rock in rocks:
            s = self.ice.status()
            if cheb((s['x'], s['y']), rock) > 2:
                # stood somewhere else (blocked spot): find a nearer place for this rock
                stands = [st for r, st in t['pairs'] if r == rock]
                if not stands:
                    continue
                try:
                    self.go_to(min(stands, key=lambda st: cheb(st, (s['x'], s['y']))))
                except NoWay:
                    continue
                self.dismount()
            why = self.dig_rock(rock)
            tried += 1
            if why in ('empty', 'already empty'):
                key = f'{t["block"][0]},{t["block"][1]}'
                if why == 'empty':
                    self.state['emptied'][key] = time.strftime('%Y-%m-%d %H:%M')
                else:
                    log(f'block {key} was still empty (it ran dry at {self.state["emptied"].get(key, "?")})')
                self.save_state()
                return
            if why in ('heavy', 'no shovels'):
                self.forge_visit('a full pack' if why == 'heavy' else 'no shovels')
                return self.dig_block(n)
            if tried >= 4:
                break
        log(f'block {t["block"]}: no rock the server would dig; moving on')

    # what the server says to a dig; anything else (the weather, someone's name) is ignored
    DIG_ANSWERS = ('you dig some', 'loosen some rocks', 'no metal here', 'worn out', 'riding', 'mine there',
                   'cannot be seen', "can't mine", 'too far', "can't dig", 'you cannot', 'not able')

    def dig_rock(self, rock):
        x, y, z = rock
        tools = self.shovels()
        first = True
        quiet = 0
        before = self.ice.status()['weight']
        while True:
            if not tools:
                return 'no shovels'
            self.check_guard()
            self.keep_mcgee()
            if os.path.exists(PARK_FILE):
                # the user, 2026-11-03: "park it" means now, not after the block (this one left him digging on)
                self.park()
            try:
                r = self.ice.call('POST', '/use', serial=tools[0], x=x, y=y, z=z, graphic=0)
            except uo.BridgeError as e:
                if e.code == 404:
                    tools = self.shovels()  # that shovel is gone (worn out while another message came first)
                    continue
                if e.code in (403, 409):
                    log(f'dig {x},{y}: {e.message}')
                    return 'refused'
                raise
            texts = [m['text'] for m in r['messages'] if m['type'] != 'Label']
            answers = [t for t in texts if any(k in t.lower() for k in self.DIG_ANSWERS)]
            if any('worn out' in t.lower() for t in texts):
                tools = self.shovels()
                log(f'a shovel wore out; {len(tools)} left')
            if not answers and any('must wait' in t.lower() for t in texts):
                # the action cooldown: a double-click sent again straight away gets no answer at all and the
                # bridge then stops after 30 s as if the server went quiet (2026-12-19 13:43, and likely most of
                # the "server went quiet" stops since 2026-12-18 15:17); let the cooldown pass first
                time.sleep(2)
                continue
            if not answers:
                # only other messages ("It begins to rain."): the dig's own answer came later; dig on
                quiet += 1
                if quiet > 3:
                    log(f'dig {x},{y}: no answer to the dig ({texts[-1:]}); moving on')
                    return 'refused'
                continue
            quiet = 0
            low = answers[0].lower()
            if 'you dig some' in low:
                self.stats['ore'] += 1
            elif 'loosen some rocks' in low:
                self.stats['misses'] += 1
            elif 'no metal here' in low:
                if first:
                    self.stats['empty'] += 1
                log(f'dig {x},{y}: no metal left' + (' (already empty)' if first else ''))
                return 'already empty' if first else 'empty'
            elif 'riding' in low:
                self.dismount()
                continue
            elif 'worn out' not in low:
                log(f'dig {x},{y}: {answers[0]}')
                return 'refused'
            first = False
            weight = r['weight']
            if 'you dig some' in low and weight <= before:
                # the weight update can come a moment after the dig's answer; deciding on the old weight let one
                # more dig take him to 404, overloaded, and every step then tired him out (2026-11-02 13:58)
                for _ in range(10):
                    time.sleep(0.2)
                    weight = self.ice.status()['weight']
                    if weight > before:
                        break
            if weight - before > self.biggest_dig:
                self.biggest_dig = weight - before
                log(f'a dig added {self.biggest_dig} stones; digging stops {self.biggest_dig} below {LIMIT} from now on')
            before = weight
            if weight > LIMIT:
                log(f'over the weight limit: {weight}/{LIMIT}')
            if self.too_heavy_to_dig(weight):
                return 'heavy'

    # ---- the forge ----

    def forge_visit(self, why):
        self.stats['forge visits'] += 1
        s = self.ice.status()
        here = mining.nearest(self.points, s['x'], s['y'])
        log(f'to the forge ({why}) from waypoint {here}')
        if here < self.gate_index - GATE_SAVES:
            # north of the middle: the middle gate spot is on the way to the forge; gate from there if Burgers'
            # mana has come back by then (it takes about 5 minutes from empty), else ride on
            self.travel((GATE[0] + 1, GATE[1] + 1))
            b = self.bur.status()
            if b['mana'] < b['manaMax'] and b['manaMax'] - b['mana'] <= 6:
                time.sleep((b['manaMax'] - b['mana']) * 8 + 2)  # nearly full: worth the wait
            if self.gate_worth_it(0):
                self.via_gate()
            else:
                self.travel(mining.FORGE_SPOT)
                self.ice.walk(*mining.FORGE_SPOT, 0)
        else:
            self.travel(mining.FORGE_SPOT)
            self.ice.walk(*mining.FORGE_SPOT, 0)
        self.smelt_all()
        need = SHOVELS_WANTED - len(self.shovels())
        if need > 0 and self.burgers_spares() < need and self.bur.status()['mana'] >= 22 and not self.bank_known_empty():
            self.bank_trip()  # fetch shovels first
        self.handoff()
        # at the end of a pass Burgers keeps his mana for the gate to the top (the user, 2026-11-02: the bank can
        # wait until it suits, in the south half of the next pass), so only a bank trip he can't do without
        end_of_pass = why == 'the end of the route'
        if self.burgers_should_bank(where=None if end_of_pass else here):
            self.bank_trip()
            if self.ingots(self.ice):
                self.handoff()  # the ingots he was too heavy for
        if not self.shovels():
            self.handoff()  # shovels fetched on that trip
        if not self.shovels():
            how = self.leave_safe()  # parked, both mounted and hidden, until the user brings more
            raise Stop('Icepick has no shovels left and Burgers has none to give'
                       + (' (the shovel bag in his bank is empty)' if self.state.get('bank_out_of_shovels') else '')
                       + f'. Parked: {how}')
        self.reagents_stop(REAGENTS_RESERVE)

    def saving_mana_for_bank(self):
        """Out of spare shovels, Burgers keeps his mana for the bank (two Recalls) instead of a gate: in the north half
        every gate takes all of it, so the bank trip never came (2026-11-02 20:15, Icepick down to 2 shovels)."""
        if self.too_heavy:
            log("no gate: Burgers keeps his mana for a bank trip (he was too heavy for Icepick's ingots)")
            return True
        if self.burgers_spares() > 0 or self.bank_known_empty():
            return False
        log("no gate: Burgers keeps his mana for a bank trip (he has no spare shovels)")
        return True

    def gate_worth_it(self, here):
        if here >= self.gate_index - GATE_SAVES:
            return False
        b = self.bur.status()
        return b['mana'] >= b['manaMax'] and b['manaMax'] >= 40 and not self.saving_mana_for_bank()

    def via_gate(self):
        log('Burgers opens a gate; Icepick rides to the gate spot')
        self.travel((GATE[0] + 1, GATE[1] + 1))
        self.ice.walk(GATE[0] + 1, GATE[1] + 1, 0)
        try:
            r = self.bur.call('POST', '/cast', spell=GATE_TRAVEL, target=self.rune('gate'))
        except Fizzled:
            r = {'messages': [{'text': 'The spell fizzles.'}]}
        if not any('magical gate' in m['text'].lower() for m in r['messages']):
            log(f'the gate didn\'t open ({[m["text"] for m in r["messages"]][-1:]}); riding instead')
            self.travel(mining.FORGE_SPOT)
            self.ice.walk(*mining.FORGE_SPOT, 0)
            return
        self.stats['gates'] += 1
        # off the gate (it opens on his own tile), so Icepick can come through
        b = self.bur.status()
        gate_tile = (b['x'], b['y'])
        mining.gate_opened(gate_tile, GATE)
        self.step_aside(self.bur, [gate_tile])
        self.ice.walk(*GATE, 0)
        for _ in range(8):
            s = self.ice.status()
            if cheb((s['x'], s['y']), gate_tile) <= 3:
                break
            time.sleep(0.5)
        self.hide(self.bur)
        if cheb((s['x'], s['y']), gate_tile) > 3:
            log('didn\'t go through the gate; riding instead')
        self.travel(mining.FORGE_SPOT)
        self.ice.walk(*mining.FORGE_SPOT, 0)

    FORGE_AT = (1148, 1859)  # the forge item itself; smelting works from within 2 tiles

    def at_forge(self):
        """Make sure Icepick stands within reach of the forge (2026-11-02: a ride that ended a tile off his spot left
        every smelt "too far away"): his usual spot, else the other free tiles around the forge."""
        for spot in (mining.FORGE_SPOT, (1148, 1857), (1149, 1857), (1146, 1858), (1146, 1859), (1150, 1858)):
            s = self.ice.status()
            if cheb((s['x'], s['y']), self.FORGE_AT) <= 2:
                return True
            try:
                self.ice.walk(spot[0], spot[1], 0)
            except uo.BridgeError as e:
                if e.code not in (403, 409):
                    raise
        s = self.ice.status()
        return cheb((s['x'], s['y']), self.FORGE_AT) <= 2

    def smelt_all(self):
        """Smelt every pile. A lone small pile is too little ("not enough metal-bearing ore"), so it waits for
        another small pile of the same metal; two of them are combined first (the smelt cursor takes another
        pile as well as the forge)."""
        if not self.at_forge():
            raise Stop("Icepick can't get within reach of the forge")
        piles = [i for i in self.ice.pack() if i.get('graphic') in mining.ORE]
        small = {}
        for pile in piles:
            if pile['graphic'] == SMALL_ORE and pile.get('amount', 1) < 2:
                small.setdefault(pile.get('hue', 0), []).append(pile)
        for hue, group in small.items():
            while len(group) >= 2:
                a, b = group.pop(), group.pop()
                try:
                    r = uo.call(self.ice.info, 'POST', '/use', serial=a['serial'], target=b['serial'])
                    texts = [m['text'] for m in r['messages'] if 'select the forge' not in m['text'].lower()]
                    answer = texts[-1] if texts else 'done'
                except uo.BridgeError as e:
                    # the server combines piles without a word, so the bridge (before cuo-agent14) takes it for
                    # silence and stops: if the first pile has gone into the second, it worked
                    if e.code != 423 or any(i['serial'] == a['serial'] for i in self.ice.pack()):
                        raise
                    uo.call(self.ice.info, 'POST', '/resume')
                    answer = 'combined (no reply from the server)'
                log(f"combine small piles {a['serial']} + {b['serial']} (hue {hue}): {answer}")
        for item in self.ice.pack():
            if item.get('graphic') not in mining.ORE:
                continue
            if item['graphic'] == SMALL_ORE and item.get('amount', 1) < 2:
                continue  # too little on its own; kept for a later pile of the same metal
            answer = '?'
            for _ in range(5):
                r = self.ice.call('POST', '/use', serial=item['serial'], target=mining.FORGE)
                texts = [m['text'] for m in r['messages'] if 'select the forge' not in m['text'].lower()]
                answer = texts[-1] if texts else '?'
                if 'riding' in answer.lower():
                    self.dismount()
                    continue
                if 'too far away' in answer.lower():
                    if not self.at_forge():
                        raise Stop("Icepick can't get within reach of the forge")
                    continue
                log(f"smelt {item['serial']} (hue {item.get('hue')}, {item.get('amount', 1)}): {answer}")
                # a failed smelt ("You burn away the impurities but are left with less useable metal", the harder
                # metals like golden) leaves some ore: smelt what's left again (the user, 2026-11-01)
                if 'burn away' not in answer.lower():
                    break
                left = next((i for i in self.ice.pack() if i['serial'] == item['serial']), None)
                if not left or left['graphic'] == SMALL_ORE and left.get('amount', 1) < 2:
                    break
                item = left

    def ingots(self, char):
        return [i for i in char.pack() if 'ingot' in (i.get('type') or '')]

    def burgers_reagents(self):
        """Burgers' reagents: {graphic: (amount, pile serial or None)}, and the container they're kept in."""
        pack = self.bur.status()['backpack']['serial']
        found, home = {g: (0, None) for g in REAGENTS}, pack
        for item in self.bur.call('GET', '/contents', serial=pack, depth=2)['items']:
            for inner in [item] + item.get('items', []):
                g = inner.get('graphic')
                if g in REAGENTS:
                    found[g] = (found[g][0] + inner.get('amount', 1), inner['serial'])
                    if inner is not item:
                        home = item['serial']
        return found, home

    def burgers_shovels(self):
        """Burgers' spare shovels, loose in his pack or in a bag inside it (the user keeps them in a bag from
        2026-11-04): (serials, the bag holding most of them or None)."""
        pack = self.bur.status()['backpack']['serial']
        loose, bags = [], {}
        for item in self.bur.call('GET', '/contents', serial=pack, depth=2)['items']:
            if item.get('graphic') in mining.SHOVELS:
                loose.append(item['serial'])
            inside = [i['serial'] for i in item.get('items', []) if i.get('graphic') in mining.SHOVELS]
            if inside:
                bags[item['serial']] = inside
        bag = max(bags, key=lambda b: len(bags[b])) if bags else None
        if bag and bag != self.state.get('shovel_bag'):
            self.state['shovel_bag'] = bag  # remembered for when it's empty
            self.save_state()
        elif not bag and self.state.get('shovel_bag') in {i['serial'] for i in self.bur.pack() if i.get('container')}:
            bag = self.state['shovel_bag']
        return loose + [sv for b in bags.values() for sv in b], bag

    def burgers_spares(self):
        return len(self.burgers_shovels()[0])

    def handoff(self, extra=()):
        # shovels beyond the ones he carries go back to Burgers too (the user cut Icepick's from 5 to 2)
        surplus = [i for i in self.ice.pack() if i.get('graphic') in mining.SHOVELS][SHOVELS_WANTED:]
        bars = self.ingots(self.ice) + list(extra) + surplus
        need = max(0, SHOVELS_WANTED - len(self.shovels()))
        spares = self.burgers_shovels()[0][:need] if need else []
        cures = self.cure_potions(self.bur)[:max(0, CURES_WANTED - len(self.cure_potions(self.ice)))]
        # never past his weight (2026-12-14: at 403 of 390 he couldn't recall to the bank or step out for a trade,
        # and was stuck at the forge): Icepick keeps it all until Burgers has banked (the next trip is a must at
        # weightMax - 40, once he has the mana)
        # The piles that fit go (biggest first); the rest wait with Icepick for the bank trip.
        b = self.bur.status()
        room = b['weightMax'] - WEIGHT_SPARE - b['weight'] + SHOVEL_STONES * len(spares)
        fit, kept = [], 0
        for bar in sorted(bars, key=lambda i: -i.get('amount', 1)):
            stones = SHOVEL_STONES if bar in surplus else INGOT_STONES * bar.get('amount', 1)
            if stones <= room:
                fit.append(bar)
                room -= stones
            else:
                kept += bar.get('amount', 1)
        if kept:
            log(f"Burgers has no room for all the ingots ({b['weight']}/{b['weightMax']} stones): Icepick keeps "
                f"{kept} until Burgers has banked")
            bars = fit
            self.too_heavy = True
        if not bars and not spares and not cures:
            return
        # Icepick rides up to Burgers' spot, away from the forge (the user, 2026-11-02)
        self.to_burgers()
        # Burgers shows himself with one step next to Icepick, never onto a gate that may still be open
        b = self.bur.status()
        if b['hidden']:
            gates = [(i['x'], i['y']) for i in self.bur.call('GET', '/nearby', range=4)['items']
                     if 'moongate' in (i.get('type') or '')]
            ice = self.ice.status()
            if self.step_aside(self.bur, [(ice['x'], ice['y'])] + gates) is None:
                raise Stop(f"Burgers found no free tile next to him to step out to for the trade (at {b['x']},{b['y']})")
        # Icepick's client must see Burgers again, by name, before he can hand him anything
        bur_serial = self.bur.status()['serial']
        for _ in range(10):
            seen = [m for m in self.ice.call('GET', '/nearby', range=3)['mobiles'] if m['serial'] == bur_serial]
            if seen and seen[0].get('name'):
                break
            time.sleep(0.5)
        for bar in bars:
            self.ice.call('POST', '/give', serial=bar['serial'], to=self.bur.status()['serial'])
        for item in spares + cures:
            self.bur.call('POST', '/give', serial=item, to=self.ice.status()['serial'])
        self.ice.call('POST', '/trade', accept=1)
        self.bur.call('POST', '/trade', accept=1)
        time.sleep(1)
        if self.ice.status().get('trade') or self.bur.status().get('trade'):
            raise Stop('the trade between Icepick and Burgers did not finish')
        given = [b for b in bars if 'ingot' in (b.get('type') or '')]
        n = sum(b.get('amount', 1) for b in given)
        iron = sum(b.get('amount', 1) for b in given if not b.get('hue'))
        self.stats['ingots'] += n
        # running totals for the user (2026-11-01): all ingots, and iron (the uncoloured ones) on its own
        totals = self.state.setdefault('totals', {'ingots': 0, 'iron': 0})
        totals['ingots'] += n
        totals['iron'] += iron
        self.save_state()
        log(f'handed Burgers {n} ingots ({iron} iron)' + (f' and {len(extra)} small ore piles' if extra else '')
            + f"; gave Icepick {len(spares)} shovels" + (f' and {len(cures)} cure potions' if cures else '')
            + f". Iron in the bank: {self.bank_iron()}."
            + f" Run and hide: {len(self.state.get('unreviewed', []))} to review. Fights: {len(self.state.get('fights', []))}"
            + f" to review. Reagents: {self.reagent_counts()}."
            + f" Shovels: {self.shovel_counts()}. Cure potions: Icepick {len(self.cure_potions(self.ice))},"
            + f" Burgers {len(self.cure_potions(self.bur))}")
        ice = self.ice.status()
        if (ice['x'], ice['y']) != BURGERS_WAIT:
            self.bur.walk(*BURGERS_WAIT, 0)
        self.hide(self.bur)

    def burgers_should_bank(self, end_of_pass=False, where=None):
        """A bank trip costs Burgers 22 of his 40 mana, and a gate needs all 40 (the user, 2026-11-01: banking must
        not cost Icepick a gate). So he banks in the south half of the route, where gates don't help, and at the
        end of a pass; in the north half only when he must (almost out of spare shovels, or a nearly full pack)."""
        b = self.bur.status()
        if b['mana'] < 22:
            return False
        if self.too_heavy:  # Icepick holds ingots Burgers had no room for: a must, wherever Icepick is
            return True
        held = sum(i.get('amount', 1) for i in self.ingots(self.bur))
        spares = self.burgers_spares()
        reagents, _ = self.burgers_reagents()
        # too few for more than a trip or two: a must, wherever Icepick is. Not for one the bank had none of on the last
        # visit: the trip would only burn two more of the recall reagents (2026-11-09 19:52: no blood moss in the bank,
        # a trip at every handoff until the loop parked). The next ordinary trip looks again, and reagents_stop parks
        # before he could get stuck at the bank.
        short = self.state.get('bank_short') or []
        if any(reagents[g][0] < low for g, low in REAGENTS_LOW.items() if g not in short):
            return True
        # shovels alone are only a reason to go once he has none left to give (the user, 2026-11-01); when he's
        # at the bank anyway he tops up to BURGERS_SPARES
        out = spares == 0 and not self.bank_known_empty()
        if end_of_pass:
            return held > 0 or out
        if where is not None and where >= self.gate_index:
            return held >= BANK_AT_INGOTS or out
        return out or b['weight'] >= b['weightMax'] - 40

    def shovel_counts(self):
        """Burgers' spare shovels now, and the bank's as counted on his last bank trip (the user, 2026-11-08: show both
        with every handoff)."""
        bank = self.state.get('bank_shovels')
        where = f"bank {bank['count']} (counted {bank['time']})" if bank else 'bank not counted yet'
        return f'Burgers {self.burgers_spares()}, {where}'

    def bank_iron(self):
        """The iron ingots in the bank's ingot bag, as counted on Burgers' last bank trip, and the iron he's carrying
        there next (the user, 2026-11-08: rather that than the total ever mined, which is still kept in state.json)."""
        bank = self.state.get('bank_ingots')
        carrying = sum(i.get('amount', 1) for i in self.ingots(self.bur) if not i.get('hue'))
        where = f"{bank['iron']} (counted {bank['time']})" if bank else 'not counted yet'
        return f'{where}, and Burgers is carrying {carrying} more'

    def count_bank_ingots(self, bag):
        """(iron, all) ingots in the bank's ingot bag; iron is the uncoloured ones, as at the handoff."""
        bars = [i for i in self.bur.call('GET', '/contents', serial=bag)['items'] if 'ingot' in (i.get('type') or '')]
        return (sum(i.get('amount', 1) for i in bars if not i.get('hue')), sum(i.get('amount', 1) for i in bars))

    def bank_shovels(self, bags):
        """The shovels in the bank's shovel bag, or once that's empty, any in the ingot bag (2026-12-10: the empty
        ingot bag went home with the top-up's empty backpacks, and a bag of 50 shovels became the ingot bag)."""
        for kind in ('shovels', 'ingots'):
            if not bags.get(kind):
                continue
            found = [i['serial'] for i in self.bur.call('GET', '/contents', serial=bags[kind])['items']
                     if i.get('graphic') in mining.SHOVELS]
            if found:
                return found
        return []

    def bank_shovel_total(self, bank, bags):
        """Every shovel in the bank box: loose and in every bag in it, opened to count (the user, 2026-11-22: "always
        count all the shovels, i need an accurate count so I know when to get more for the bank"; the count had been
        only the one bag he takes them from)."""
        total = 0
        for item in self.bur.call('GET', '/contents', serial=bank)['items']:
            if item.get('graphic') in mining.SHOVELS:
                total += 1
            elif item.get('container'):  # the ingot bag too: it can hold shovels (bank_shovels)
                self.bur.call('POST', '/open', serial=item['serial'])
                total += sum(1 for i in self.bur.call('GET', '/contents', serial=item['serial'])['items']
                             if i.get('graphic') in mining.SHOVELS)
        return total

    def bank_known_empty(self):
        t = self.state.get('bank_out_of_shovels')
        return bool(t) and time.time() - t < 1800

    def bank_bags(self, bank):
        bags = self.state.setdefault('bags', {})
        in_bank = self.bur.call('GET', '/contents', serial=bank)['items']
        # a bag the user has taken out (an empty shovel bag swapped for a full one, 2026-11-02) is looked for again
        here = {i['serial'] for i in in_bank}
        for kind in [k for k, s in bags.items() if s not in here]:
            bags.pop(kind)
        # and their labels: the user swaps in new bags rather than emptying the old ones (2026-11-04)
        uo.forget_labels([s for s, text in uo.load_labels().items() if text.endswith("(Burgers' bank)") and s not in here])
        if bags.get('shovels') and bags.get('ingots') and bags.get('reagents'):
            return bags
        for item in in_bank:
            if not item.get('container') or item['serial'] in bags.values():
                continue
            self.bur.call('POST', '/open', serial=item['serial'])
            inside = self.bur.call('GET', '/contents', serial=item['serial'])['items']
            if any(i.get('graphic') in mining.SHOVELS for i in inside):
                bags['shovels'] = item['serial']
            elif any('ingot' in (i.get('type') or '') for i in inside):
                bags['ingots'] = item['serial']
            elif any(i.get('graphic') in REAGENTS for i in inside):
                bags['reagents'] = item['serial']
        if not bags.get('ingots'):
            raise Stop(f"couldn't find the ingot bag in Burgers' bank (found {bags})")
        if bags.get('shovels'):
            uo.save_label(bags['shovels'], 'bag: shovels (Burgers\' bank)')
        uo.save_label(bags['ingots'], 'bag: ingots (Burgers\' bank)')
        if bags.get('reagents'):
            uo.save_label(bags['reagents'], 'bag: reagents (Burgers\' bank)')
        self.save_state()
        return bags

    def restock_reagents(self, bag):
        """At the bank: each of Burgers' four reagents back up to REAGENTS_WANTED, split off the bank's piles onto the
        piles in his pouch."""
        have, home = self.burgers_reagents()
        stock = self.bur.call('GET', '/contents', serial=bag)['items']
        took, short = [], []
        for g, name in REAGENTS.items():
            want = REAGENTS_WANTED - have[g][0]
            pile = next((i for i in stock if i.get('graphic') == g), None)
            if want <= 0 or not pile:
                if want > 0:
                    log(f'no {name} left in the bank bag')
                    short.append(g)
                continue
            amount = min(want, pile.get('amount', 1))
            to = have[g][1] or home
            self.bur.call('POST', '/move', serial=pile['serial'], to=to, amount=amount if amount < pile.get('amount', 1) else None)
            took.append(f'{amount} {name}')
        if took:
            log('Burgers took ' + ', '.join(took) + ' from the bank')
        self.state['bank_short'] = short  # what the bank bag had none of, this visit
        self.save_state()
        self.warn_reagents()

    def reagents_stop(self, minimum, only_if_bank_short=True):
        """Park both and stop before Burgers can't recall back from the bank (2026-11-03: the bank ran out of black
        pearl and mandrake root). `minimum` of each recall reagent; with only_if_bank_short, only for the ones his bank
        had none of on the last visit (otherwise the next bank trip restocks them)."""
        have, _ = self.burgers_reagents()
        short = self.state.get('bank_short') or []
        low = [f'{have[g][0]} {REAGENTS[g]}' for g in RECALL_REAGENTS
               if have[g][0] < minimum and (g in short or not only_if_bank_short)]
        if low:
            how = self.leave_safe()
            raise Stop(f"Burgers is down to {', '.join(low)}" + (' and his bank has none' if only_if_bank_short else '')
                       + f'; parked before he could get stuck at the bank. {how}. Reagents: {self.reagent_counts()}')

    def reagent_counts(self):
        """Burgers' four reagents, for every handoff line (the user, 2026-11-03)."""
        try:
            have, _ = self.burgers_reagents()
        except uo.BridgeError:
            return '?'
        return ', '.join(f'{name} {have[g][0]}' for g, name in REAGENTS.items())

    def warn_reagents(self):
        """The user, 2026-11-03: say when any of Burgers' reagents is below REAGENTS_WARN, so there's warning to add
        more to his bank (checked after every bank trip and at the start)."""
        have, _ = self.burgers_reagents()
        if any(have[g][0] < REAGENTS_WARN for g in REAGENTS):
            log('reagents low: Burgers has ' + ', '.join(f'{name} {have[g][0]}' for g, name in REAGENTS.items())
                + f' (warning below {REAGENTS_WARN}; add more to his bank)')

    def bank_trip(self):
        """Burgers to the Ocllo bank and back. The bank is relaxed (the user): his guard is off while he's there."""
        self.stats['bank trips'] += 1
        self.too_heavy = False
        self.reagents_stop(2, only_if_bank_short=False)  # a recall there and one back
        log('Burgers takes the ingots to the bank')
        self.bur.call('POST', '/guard', on=0)
        try:
            burgers_rules(bank=True)
            self.bur.call('GET', '/rules')  # the bridge reads the quick pacing now
            b = self.bur.status()
            if cheb((b['x'], b['y']), OCLLO_BANK) > 10:  # (he's there already if a run stopped during a bank trip)
                r = self.recall('bank')
                if not r['moved']:
                    raise Stop(f"Burgers' Recall to the bank didn't work: {[m['text'] for m in r['messages']][-2:]}")
            bank = self.bur.call('POST', '/say', text='bank').get('bank', {}).get('serial')
            if not bank:
                raise Stop("Burgers said \"bank\" but no bank box opened")
            bags = self.bank_bags(bank)
            for bag in (bags.get('shovels'), bags['ingots'], bags.get('reagents')):
                if bag:
                    self.bur.call('POST', '/open', serial=bag)
            in_bag = self.bur.call('GET', '/contents', serial=bags['ingots'])['items']
            for bar in self.ingots(self.bur):
                # onto a pile of the same kind that has room (a pile holds 60,000: 2026-12-18 03:23 the iron pile
                # reached 60,000 and 19 ingots stayed in his pack), else loose into the bag as a new pile
                same = next((i for i in in_bag if i.get('graphic') == bar.get('graphic') and i.get('hue') == bar.get('hue')
                             and i.get('amount', 1) + bar.get('amount', 1) <= MAX_PILE), None)
                self.bur.call('POST', '/move', serial=bar['serial'], to=same['serial'] if same else bags['ingots'])
            for pile in [i for i in self.bur.pack() if i.get('graphic') in mining.ORE]:
                self.bur.call('POST', '/move', serial=pile['serial'], to=bank)
            want = BURGERS_SPARES - self.burgers_spares()
            if want > 0:
                spare = self.bank_shovels(bags)
                if not spare:
                    # that bag is empty: look again for one with shovels in it (the user may have put in a new bag)
                    self.state['bags'].pop('shovels', None)
                    bags = self.bank_bags(bank)
                    spare = self.bank_shovels(bags)
                spare = spare[:want]
                # into the bag he keeps his shovels in, if there is one (the user, 2026-11-04)
                to = self.burgers_shovels()[1] or self.bur.status()['backpack']['serial']
                for shovel in spare:
                    self.bur.call('POST', '/move', serial=shovel, to=to)
                log(f'Burgers took {len(spare)} shovels from the bank'
                    + (f'; {self.bank_shovel_total(bank, bags)} left there' if spare else
                       '; the bank has none left (the user needs to put more in)'))
                # an empty bank isn't worth a trip at every handoff: look again in half an hour (2026-11-02 20:15)
                self.state['bank_out_of_shovels'] = None if spare else time.time()
            elif want < 0:
                # more than he keeps (2026-12-14: the top-up's third bag left him at 380 of 390 stones, the ingots took
                # him over and he couldn't recall): the rest into the bank's shovel bag, or loose in the bank box
                # (the bank box takes 125 items in all, bags' contents included, and shovels don't stack: with 100
                # in it, it was full at 119 and refused them, "That container cannot hold more items.")
                extra = self.burgers_shovels()[0][:-want]
                put = 0
                for shovel in extra:
                    self.bur.call('POST', '/move', serial=shovel, to=bags.get('shovels') or bank)
                    if shovel in self.burgers_shovels()[0]:
                        log("the bank box is full (it holds 125 items, and shovels don't stack): "
                            f"Burgers keeps {self.burgers_spares()} spare shovels")
                        break
                    put += 1
                if put:
                    log(f'Burgers put {put} spare shovels in the bank (he keeps {BURGERS_SPARES} in his pack)')
            # the bank's shovels, for the handoff lines (the user, 2026-11-08)
            self.state['bank_shovels'] = {'count': self.bank_shovel_total(bank, bags),
                                          'time': time.strftime('%H:%M')}
            # and its iron, counted here after the shovels so the bag's piles have settled (the user, 2026-11-08)
            try:  # (a count that goes wrong mustn't leave him standing at the bank)
                iron, every = self.count_bank_ingots(bags['ingots'])
                stuck = sum(i.get('amount', 1) for i in self.ingots(self.bur))
                self.state['bank_ingots'] = {'iron': iron, 'all': every, 'time': time.strftime('%H:%M')}
                log(f'Burgers emptied his pack into the ingot bag; the bank has {iron} iron ingots ({every} in all)'
                    + (f'; {stuck} ingots are still in his pack' if stuck else ''))
            except Exception as e:
                log(f"couldn't count the ingot bag in the bank: {e!r}")
            self.save_state()
            if bags.get('reagents'):
                self.restock_reagents(bags['reagents'])
            burgers_rules(bank=False)  # the slow pace again before he leaves the bank
            self.bur.call('GET', '/rules')
            r = self.recall('forge')
            if not r['moved']:
                raise Stop(f"Burgers' Recall back to the forge didn't work: {[m['text'] for m in r['messages']][-2:]}")
            self.bur.walk(*BURGERS_WAIT, 0)
        finally:
            burgers_rules(bank=False)
            self.bur.call('POST', '/guard', on=1)
        time.sleep(2)
        missing = [w['serial'] for w in self.bur.status()['guard'].get('watching', []) if not w['seen']]
        if missing:
            raise Stop(f"a rune is missing from Burgers' pack after the bank trip: {missing}")
        self.hide(self.bur)

    def empty_pack(self):
        """Icepick's pack emptied before a full test: smelt what can be smelted and hand Burgers the ingots. The
        small one-ore piles stay with Icepick (the user: they may combine with more of the same metal later), and
        Burgers banks on his usual rule (about 300 ingots, few shovels left, the end of a pass), not now."""
        log("to the forge (emptying Icepick's pack)")
        self.travel(mining.FORGE_SPOT)
        self.ice.walk(*mining.FORGE_SPOT, 0)
        self.smelt_all()
        self.handoff()

    # ---- after the nightly reboot ----

    def open_packs(self):
        """After a login (a server reboot, say) the client knows nothing inside bags until they're opened."""
        for c in (self.ice, self.bur):
            pack = c.status()['backpack']
            if not pack.get('knownItems'):
                c.call('POST', '/open', serial=pack['serial'])
        for item in self.bur.pack():
            if item.get('container') and not item.get('knownItems'):
                self.bur.call('POST', '/open', serial=item['serial'])  # his reagent pouch

    HANDOFF_LINE = re.compile(r'handed Burgers (?P<ingots>\d+) ingots \((?P<iron>\d+) iron\).*?'
                              r'Burgers is carrying (?P<carrying>\d+) more'
                              r'(?:.*?Shovels: Burgers \d+, bank (?P<shovels>\d+) \(counted (?P<counted>\d\d:\d\d)\))?')
    BANKED_LINE = re.compile(r'Burgers emptied his pack into the ingot bag; the bank has (?P<iron>\d+) iron ingots '
                             r'\((?P<all>\d+) in all\)(?P<stuck>; \d+ ingots are still)?')
    SHOVELS_LINE = re.compile(r'Burgers took \d+ shovels from the bank; (?P<left>\d+) left there')

    def rolled_back(self, down):
        """The nightly reboot brings the world back as it was at the save about 15 minutes before the shutdown
        (MINING.md "The nightly reboot"), so the handoffs and bank trips after it never happened. The save is found by
        the iron Burgers holds now: each handoff line says how much he carried after it, and a bank trip leaves him
        none. Then the state is put back to that point (a copy of it kept first): the totals lose the undone handoffs,
        the bank's counts go back to the last bank trip that stood, the blocks emptied since dig again, and Icepick
        starts again at the block he was on. Stops if Burgers' iron matches no point in the log."""
        stamp = lambda t: time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(t))
        seconds = lambda s: time.mktime(time.strptime(s, '%Y-%m-%d %H:%M:%S'))
        iron = sum(i.get('amount', 1) for i in self.ingots(self.bur) if not i.get('hue'))
        events, shovels = [], []   # handoffs and bank trips; the bank's shovel counts (time, count, HH:MM)
        since, until = stamp(down - 60 * 60), stamp(down)
        with open(LOG, encoding='utf-8') as fh:
            for line in fh:
                t, text = line[:19], line[20:]
                if not since <= t <= until:
                    continue
                m = self.HANDOFF_LINE.search(text)
                if m:
                    events.append({'time': t, 'kind': 'handoff', 'carrying': int(m['carrying']),
                                   'ingots': int(m['ingots']), 'iron': int(m['iron'])})
                    if m['shovels']:
                        shovels.append((t, int(m['shovels']), m['counted']))
                    continue
                m = self.BANKED_LINE.search(text)
                if m:
                    events.append({'time': t, 'kind': 'bank trip', 'carrying': None if m['stuck'] else 0,
                                   'bank': {'iron': int(m['iron']), 'all': int(m['all']), 'time': t[11:16]}})
                    continue
                m = self.SHOVELS_LINE.search(text)
                if m:
                    shovels.append((t, int(m['left']), t[11:16]))
        # the save is about SAVE_BEFORE before the shutdown: any handoff or bank trip from 5 minutes before that on
        # (or the one just before them) may be the last that stood, or the very last one if nothing was lost
        first = next((i for i, e in enumerate(events) if e['time'] >= stamp(down - SAVE_BEFORE - 300)), len(events))
        matches = [i for i in range(max(first - 1, 0), len(events)) if events[i]['carrying'] == iron]
        if not matches:
            raise Stop(f"after the nightly reboot Burgers holds {iron} iron ingots, which matches no handoff or bank "
                       f"trip in the log from {stamp(down - SAVE_BEFORE - 300)[11:16]} to {until[11:16]}: I can't tell "
                       "where the server rolled back to. Both are hidden; the state is as the loop left it")
        i = min(matches, key=lambda i: abs(seconds(events[i]['time']) - (down - SAVE_BEFORE)))
        save, undone = events[i]['time'], events[i + 1:]
        handoffs = [e for e in undone if e['kind'] == 'handoff']
        trips = [e for e in undone if e['kind'] == 'bank trip']
        lost_ingots, lost_iron = sum(e['ingots'] for e in handoffs), sum(e['iron'] for e in handoffs)
        # the block Icepick was on at the save
        started = [s for s in self.state.get('started', []) if s[1] <= save]
        block = started[-1][0] if started else self.state.get('next', 0)
        with open(STATE + time.strftime('.before-reboot-%Y%m%d'), 'w', encoding='utf-8') as fh:
            json.dump(self.state, fh, indent=1)
        totals = self.state.setdefault('totals', {'ingots': 0, 'iron': 0})
        totals['ingots'] -= lost_ingots
        totals['iron'] -= lost_iron
        what = (f"the {len(handoffs)} handoffs from {handoffs[0]['time'][11:19]} on ({lost_ingots} ingots, "
                f"{lost_iron} iron)" if handoffs else 'no handoffs')
        what += ''.join(f" and the {e['time'][11:16]} bank trip" for e in trips)
        if trips:
            # the bank as the last bank trip that stood left it (not counted, if that's more than an hour back)
            stood = [e['bank'] for e in events[:i + 1] if e['kind'] == 'bank trip']
            if stood:
                self.state['bank_ingots'] = stood[-1]
            else:
                self.state.pop('bank_ingots', None)
            counted = [s for s in shovels if s[0] <= save]
            if counted:
                self.state['bank_shovels'] = {'count': counted[-1][1], 'time': counted[-1][2]}
            else:
                self.state.pop('bank_shovels', None)
        self.state['next'] = block
        self.state['emptied'] = {k: v for k, v in self.state.get('emptied', {}).items() if v < save[:16]}
        self.state['started'] = started
        # for colours.py: the smelts and handoffs in this window never happened
        self.state.setdefault('rolled_back', []).append([stamp(seconds(save) + 1), stamp(time.time())])
        note = (f"server rolled back to about {save[11:16]} on {save[:10]} (found by the loop from Burgers' {iron} "
                f"iron): {what} never happened" + (f", corrected to {totals['ingots']} / {totals['iron']}"
                                                   if handoffs else '') + f'; back to block {block}')
        totals['note'] = f"{totals['note']}; {note}" if totals.get('note') else note
        self.save_state()
        log(f'the nightly reboot rolled the world back to about {save[11:19]}: {what} never happened'
            + (f'; totals now {totals["ingots"]} ingots, {totals["iron"]} iron' if handoffs else '')
            + (f"; the bank as counted at {self.state['bank_ingots']['time']}" if trips and 'bank_ingots' in self.state
               else '; the bank not counted until his next trip' if trips else '')
            + f'; Icepick starts again at block {block}'
            + ('' if started else " (no record of the blocks' times: the block the loop was on)"))

    # ---- the pass ----

    def preflight(self):
        burgers_rules(bank=False)  # in case a run stopped in the middle of a bank trip
        # Icepick's mining rules, in case smith.py left his smithing rules in the client (SMITHING.md)
        icepick_rules()
        self.open_packs()
        si, sb = self.ice.status(), self.bur.status()
        log(f"Icepick at {si['x']},{si['y']} weight {si['weight']}/{si['weightMax']}, {len(self.shovels())} shovels; "
            f"Burgers at {sb['x']},{sb['y']} mana {sb['mana']}/{sb['manaMax']}, {self.burgers_spares()} spare shovels")
        # the bank is relaxed: at the bank Burgers' guard stays off until the bank trip brings him back (2026-11-04
        # 00:46: turned on there, it raised an alarm over Sharri by the bank), and the trip checks his runes then
        at_bank = cheb((sb['x'], sb['y']), OCLLO_BANK) <= 10
        for c in (self.ice, self.bur):
            if not (c is self.bur and at_bank):
                c.call('POST', '/guard', on=1)
        time.sleep(2)
        missing = [w['serial'] for w in self.bur.status()['guard'].get('watching', []) if not w['seen']]
        if missing and not at_bank:
            raise Stop(f"Burgers' pack doesn't show these runes: {missing} (open his backpack once?)")
        if not self.mcgee() and not si['mounted']:
            raise Stop('McGee is not near Icepick')
        for key in RUNE_NAMES:
            self.rune(key)
        log('runes checked: ' + ', '.join(f'{k} {v}' for k, v in self.runes.items()))
        self.warn_reagents()
        # Burgers belongs at his spot by the forge (an earlier run may have stopped while he was away)
        if at_bank:
            log('Burgers is at the bank (a run stopped during a bank trip); he finishes the trip')
            self.bank_trip()
        elif cheb((sb['x'], sb['y']), BURGERS_WAIT) > 15:
            log(f"Burgers is at {sb['x']},{sb['y']}, not by the forge; recalling him back")
            self.burgers_back()
        self.burgers_to_wait()

    def run(self):
        os.makedirs(WORK, exist_ok=True)
        start = time.time()
        while True:
            # a client logging in again during the checks (its login double-clicks, resumed) raises Again: check
            # again (2026-12-18 10:22 and 2026-12-19 06:25 the start died on it right after a reconnect)
            try:
                self.preflight()
                break
            except Again:
                log('a login routine was resumed during the start checks; checking again')
        first = self.args.start if self.args.start is not None else self.state.get('next', 0)
        last = self.args.end if self.args.end is not None else len(self.targets) - 1
        for p in range(self.args.passes):
            # when the pass began at the top, kept in the state so a restart in the middle doesn't reset it
            if first == 0:
                self.state['pass_started'] = time.time()
                self.save_state()
            pass_start = self.state.get('pass_started', time.time())
            log(f'pass {p + 1}: blocks {first} to {last} (this pass began at the top at '
                f"{time.strftime('%H:%M', time.localtime(pass_start))})")
            if first == 0:
                self.safely(self.to_start)
            for n in range(first, last + 1):
                self.state['next'] = n
                # when each block was begun, so a reboot's rollback can find the one Icepick was on at the save
                started = self.state.setdefault('started', [])
                started.append([n, time.strftime('%Y-%m-%d %H:%M:%S')])
                del started[:-200]
                self.save_state()
                self.safely(self.dig_block, n)
                self.stats['blocks'] += 1
                self.safely(self.check_mount_fatigue)
                if os.path.exists(PARK_FILE):
                    self.state['next'] = n + 1
                    self.save_state()
                    self.safely(self.park)
            self.safely(self.forge_visit, 'the end of the route')
            self.safely(self.mount)
            self.state['next'] = 0
            self.save_state()
            first, last = 0, len(self.targets) - 1
            if p + 1 < self.args.passes and not self.args.no_wait:
                self.safely(self.to_start)
                self.hide(self.ice)
                # the hour runs from when the pass started (the user, 2026-11-01): that's when the top was dug
                end = pass_start + self.args.wait * 60
                log(f"waiting until {time.strftime('%H:%M', time.localtime(end))} for the ore to come back"
                    if end > time.time() else 'the ore at the top has had its time already; on we go')
                while time.time() < end:
                    self.safely(lambda: None)
                    if os.path.exists(PARK_FILE):
                        self.safely(self.park)
                    time.sleep(5)
        self.report(start)

    def park(self):
        """--park (the user, 2026-11-02, before an install): between blocks, Icepick back on McGee and hidden,
        Burgers at his spot and hidden, then the loop ends. The next run starts at the next block."""
        how = self.leave_safe()
        try:
            os.remove(PARK_FILE)
        except OSError:
            pass
        raise Parked(how)

    def leave_safe(self):
        """Both characters mounted and hidden, Burgers at his spot, before the loop ends (a park, or out of shovels:
        the user, 2026-11-03). Returns how they were left."""
        self.mount()
        self.hide(self.ice)
        b = self.bur.status()
        if cheb((b['x'], b['y']), BURGERS_WAIT) > 15 and self.burgers_sent in (None, 'forge', 'meet'):
            # away, but not sent there by this run: the user has him (2026-11-14 11:59: a park recalled him from the
            # bank while the user was using him there, on his last mandrake root). Left alone.
            log(f"Burgers is at {b['x']},{b['y']}, which this run didn't send him to (the user has him?): left alone")
        else:
            if cheb((b['x'], b['y']), BURGERS_WAIT) > 15:
                self.burgers_back()
            self.burgers_to_wait()
        si, sb = self.ice.status(), self.bur.status()
        # hidden, they don't need the guard, and with it off the user can play them (the user, 2026-11-03 20:17);
        # one left in sight keeps his (the next run's preflight turns both back on)
        for c, s in ((self.ice, si), (self.bur, sb)):
            if s['hidden']:
                c.call('POST', '/guard', on=0)
        return (f"Icepick at {si['x']},{si['y']} {'mounted' if si['mounted'] else 'ON FOOT'} and "
                f"{'hidden, guard off' if si['hidden'] else 'NOT HIDDEN, guard on'}; Burgers at {sb['x']},{sb['y']} "
                f"{'mounted' if sb['mounted'] else 'ON FOOT'} and "
                f"{'hidden, guard off' if sb['hidden'] else 'NOT HIDDEN, guard on'}")

    def report(self, start):
        minutes = (time.time() - start) / 60
        log('done: ' + ', '.join(f'{k} {v}' for k, v in self.stats.items()) + f' in {minutes:.0f} minutes')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--passes', type=int, default=1)
    p.add_argument('--wait', type=int, default=60, help='minutes between passes for the ore to come back')
    p.add_argument('--no-wait', action='store_true')
    p.add_argument('--from', dest='start', type=int, help='first block (default: where the last run stopped)')
    p.add_argument('--to', dest='end', type=int, help='last block')
    p.add_argument('--bank', action='store_true', help='only send Burgers on a bank trip, then stop')
    p.add_argument('--empty', action='store_true', help="only empty Icepick's pack (smelt, hand over the ingots), then stop")
    p.add_argument('--incidents', action='store_true', help='list the run-and-hide incidents the user has not reviewed')
    p.add_argument('--reviewed', action='store_true', help='the user has reviewed them: clear the list (kept in incidents.jsonl)')
    p.add_argument('--park', action='store_true',
                   help='ask the running loop to stop after the block it is on, both characters mounted and hidden; '
                        'waits until it has')
    p.add_argument('--stop', action='store_true',
                   help='stop the running loop at once (an emergency: nobody is parked or hidden)')
    args = p.parse_args()
    if args.park or args.stop:
        return park_or_stop(args.park)
    if args.incidents or args.reviewed:
        try:
            with open(STATE, encoding='utf-8') as fh:
                state = json.load(fh)
        except (OSError, ValueError):
            state = {}
        items, fights = state.get('unreviewed', []), state.get('fights', [])
        if args.incidents:
            for what, its in (('run-and-hide incidents', items), ('fights', fights)):
                print(f'{len(its)} {what} to review' + (':' if its else ''))
                for i in its:
                    print(f"  {i['time']}  {i['who']}  {i['where']}  ({i['what']})")
        else:
            state['unreviewed'], state['fights'] = [], []
            state.setdefault('reviewed', []).append({'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'count': len(items),
                                                     'fights': len(fights)})
            with open(STATE, 'w', encoding='utf-8') as fh:
                json.dump(state, fh, indent=1)
            print(f'marked {len(items)} run and hides and {len(fights)} fights reviewed')
        return
    if running_loop():
        sys.exit(f'a mining loop is already running (pid {running_loop()}); --park or --stop it first')
    # the lumberjacking loop (lumber.py, LUMBERJACKING.md) uses Icepick too: never both at once
    import subprocess
    try:
        with open(os.path.expanduser('~/claude/uo-agent-work/lumber/lumber.pid'), encoding='utf-8') as fh:
            lumber_pid = int(fh.read().strip())
        ps = subprocess.run(['ps', '-p', str(lumber_pid), '-o', 'command='], capture_output=True, text=True)
        if 'lumber.py' in ps.stdout and '--park' not in ps.stdout and '--stop' not in ps.stdout:
            sys.exit(f'the lumberjacking loop is running (pid {lumber_pid}; it uses Icepick too); park it first: '
                     'python3 -I lumber.py --park')
    except (OSError, ValueError):
        pass
    os.makedirs(WORK, exist_ok=True)
    with open(PID_FILE, 'w', encoding='utf-8') as fh:
        fh.write(str(os.getpid()))
    try:
        os.remove(PARK_FILE)  # an old request, from a run that ended before it got to it
    except OSError:
        pass
    keep = {'miner': None}
    try:
        if args.bank or args.empty:
            miner = keep['miner'] = Miner(args)
            start = time.time()
            miner.preflight()
            miner.safely(miner.bank_trip if args.bank else miner.empty_pack)
            miner.report(start)
            return
        mine_on(args, keep)
    except Parked as e:
        log(f'PARKED: {e}')
        keep['miner'].report(time.time())
    except Stop as e:
        log(f'STOPPED: {e}')
        if keep['miner']:
            keep['miner'].report(time.time())
        sys.exit(2)
    except uo.BridgeError as e:
        log(f'STOPPED on an unexpected answer from the bridge: {e}')
        sys.exit(3)
    finally:
        if running_loop() == os.getpid():
            os.remove(PID_FILE)


def relaunch_clients(down):
    """Kill every client and log Icepick, Burgers and Clem in again with the saved password (relaunch.py)."""
    import subprocess
    gone = int((time.time() - down) // 60)
    log(f'Icepick and Burgers are not back {gone} minutes after the server went: relaunch, killing every client and '
        f'logging the three in again')
    try:
        r = subprocess.run([sys.executable, '-I', os.path.join(os.path.dirname(os.path.realpath(__file__)),
                                                               'relaunch.py'), 'restart'],
                           capture_output=True, text=True, timeout=20 * 60)
        lines = (r.stdout or r.stderr or '').strip().splitlines()
        log(f'relaunch {"done" if r.returncode == 0 else "failed"}: {lines[-1] if lines else r.returncode}'
            + ('' if r.returncode == 0 else f'; again in {RELAUNCH_EVERY // 60} minutes'))
    except subprocess.TimeoutExpired:
        log(f'relaunch failed: it took over 20 minutes; again in {RELAUNCH_EVERY // 60} minutes')


def back_after_reboot(down):
    """The nightly reboot (MINING.md): wait for both characters' bridges to answer again (the clients log back in by
    themselves at about 04:19), then hand each back from the login's double-click, resume a bridge that halted, and
    hide both. Stops if they aren't back within REBOOT_WAIT."""
    log(f"the server went away at {time.strftime('%H:%M', time.localtime(down))}: the nightly reboot. Waiting up to "
        f'{REBOOT_WAIT // 60} minutes for it to come back')
    chars = None
    next_relaunch = down + RELAUNCH_EVERY
    while not chars:
        if time.time() > down + REBOOT_WAIT:
            raise Stop(f"the server went away at {time.strftime('%H:%M', time.localtime(down))} (the nightly reboot, "
                       f"it seemed) and Icepick and Burgers aren't back after {REBOOT_WAIT // 60} minutes")
        if time.time() >= next_relaunch:
            relaunch_clients(down)
            next_relaunch = time.time() + RELAUNCH_EVERY
        time.sleep(20)
        try:
            chars = [Char(name) for name in ('Icepick', 'Burgers')]
            for c in chars:
                uo.call(c.info, 'GET', '/status')
        except (Stop, uo.BridgeError):
            chars = None
    log('Icepick and Burgers are back; a minute for the logins to settle')
    time.sleep(60)
    since = time.strftime('%H:%M:%S', time.localtime(down))
    for c in chars:
        try:
            s = uo.call(c.info, 'GET', '/status')
        except uo.BridgeError as e:
            raise ServerDown(f'{c.name}: {e.message}') if e.code in (0, 503) else e
        taken = s.get('takenOver')
        if taken:
            # the login double-clicks a bag, the character, the backpack (HEALING.md): that's no user, it's the
            # login (the user, 2026-11-22). Anything else, or from before the server went, is the user.
            if taken.startswith('a double-click at ') and taken.rsplit(' ', 1)[-1] >= since:
                uo.call(c.info, 'POST', '/resume', handback=True)
                log(f"{c.name}: the login's double-click counted as a takeover ({taken}); handed back")
            else:
                raise UserHas(f'the user took {c.name} over ({taken}) after the nightly reboot; the loop has stopped')
        if s.get('halted'):
            uo.call(c.info, 'POST', '/resume')
            log(f"{c.name}: his bridge had halted ({s['halted']}); resumed")
    for c in chars:
        c.hide()


def mine_on(args, keep):
    """Miner.run(), carrying on through the nightly reboot: a ServerDown between NIGHTLY_REBOOT's times waits for the
    server, puts the state right for its rollback and runs again. keep['miner'] is the current Miner (for main's
    report). A stop in the first five minutes after the reboot (the server still slow) gets one more try."""
    down, first_down, back = None, None, None
    while True:
        keep['miner'] = None
        try:
            if down is not None:
                back_after_reboot(down)
                miner = keep['miner'] = Miner(args)
                miner.open_packs()
                miner.rolled_back(down)
                down, first_down, back = None, None, time.time()
                args.start = None  # (a --from given at the start: on from the block the rollback found)
                log('mining on after the nightly reboot')
            keep['miner'] = Miner(args)
            return keep['miner'].run()
        except ServerDown as e:
            now = time.time()
            first_down = first_down or now
            if not nightly(now) or now > first_down + REBOOT_WAIT + 15 * 60:
                raise
            log(f'the game went away ({e})')
            if keep['miner'] and down is None:
                keep['miner'].report(now)
            down = down or now
        except (Parked, UserHas):
            raise
        except Stop as e:
            if not back or time.time() > back + 300:
                raise
            log(f'{e}; the server is still slow after the reboot: once more in a minute')
            back = None
            time.sleep(60)


def running_loop():
    """The pid of the mining loop that's running, or None. Checked by its command line, so a stale file or a
    reused pid doesn't count."""
    import subprocess
    try:
        with open(PID_FILE, encoding='utf-8') as fh:
            pid = int(fh.read().strip())
    except (OSError, ValueError):
        return None
    if pid == os.getpid():
        return pid
    ps = subprocess.run(['ps', '-p', str(pid), '-o', 'command='], capture_output=True, text=True)
    return pid if 'mine.py' in ps.stdout and '--park' not in ps.stdout and '--stop' not in ps.stdout else None


def park_or_stop(park):
    """--park: ask the loop to park both characters after its current block, and wait for it to end.
    --stop: end it now. Either way, check the process has gone (2026-11-02: a pkill on the wrong name missed the
    loop, and it carried on through a forge visit)."""
    import signal
    pid = running_loop()
    if not pid:
        print('no mining loop is running')
        return
    with open(LOG, encoding='utf-8') as fh:
        seen = len(fh.readlines())
    if park:
        open(PARK_FILE, 'w').close()
        print(f'asked the loop (pid {pid}) to park after the block it is on; waiting')
        deadline = time.time() + 20 * 60
        while running_loop() and time.time() < deadline:
            time.sleep(2)
        if running_loop():
            print('the loop is still running after 20 minutes; it never got to the end of a block (stuck?)')
            sys.exit(1)
    else:
        os.kill(pid, signal.SIGTERM)
        for _ in range(20):
            if not running_loop():
                break
            time.sleep(0.5)
        else:
            os.kill(pid, signal.SIGKILL)
            time.sleep(1)
        print(f'stopped the loop (pid {pid}); ' + ('it is gone' if not running_loop() else 'IT IS STILL RUNNING'))
        print('nobody was parked: check where Icepick and Burgers are, and hide them')
    with open(LOG, encoding='utf-8') as fh:
        for line in fh.readlines()[seen:][-6:]:
            print(line.rstrip())


if __name__ == '__main__':
    main()
