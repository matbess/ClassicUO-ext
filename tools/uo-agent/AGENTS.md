# The sorting agent: notes for a new session

Claude sorts the user's Ultima Online loot by playing one of their characters through the **agent bridge** built
into their ClassicUO (`src/ClassicUO.Client/Game/Managers/AgentBridge.cs`). This folder holds the tools Claude drives
it with, the house's labels and chest map, and the procedure.

**Mining** (Icepick and Burgers, from 2026-11-01): read `MINING.md` first; the loop is `mine.py`. Bridge 11 (build
cuo-agent28) has the guard say "Guards!" the moment the character loses hits (rules `"callGuards"`; MINING.md,
"Creatures", 2026-11-08).

**Cartography** (Clem, from 2026-11-05: world maps from the map bags on the tower's second floor, outside the
vault, and trips to the map vendor): read `CARTO.md` first; the tools are `carto.py` and `trips.py` (the vendor trips,
from 2026-11-08, with bridge 12, build cuo-agent29: `/shop`, `/buy`, `/sell`), Clem's rules
`rules/rules-Clem.json` (no guard).

**Fighting** (Clem, from 2026-11-06: a bard-mage who provokes creatures onto each other and finishes them with
spells, so he can get past the creatures at the front door on trips to town): read `COMBAT.md` first; the tools
are `door.py` (out and in through the front door, which must always end locked and closed) and `fight.py`;
`fight_scenes.py` and `fight_sim.py` check fight.py's decisions offline. Bridge 7 (build cuo-agent23) adds creatures'
health, skills and spells aimed at creatures, running walks, doors and keys, and the user taking over by giving a
command themselves (`"handOver"`); only the user hands him back (`--resume`). Bridge 8 (cuo-agent24, installed
2026-11-07) casts without waiting (`/cast wait=0`): the bridge aims the cursor, the outcome comes in the messages. Never leave Clem outside or unwatched.

**Selling gems** (Clem; from the castle since 2026-12-07: the gem bag from my vault 939 floor, the Gems runebook and
the courtyard rune from the user's chest, home by the north door, gold into 941 top; GEMS.md "In the castle".
Before that, from 2026-11-09: the gem bag from the vault's gems chest and the Gems runebook from the
chest by the stairs, then town to sell to several NPCs and home): read `GEMS.md` first; the tool is `gems.py`
(`fetch` gets him ready; the vault door: in with the key like the front door, out without it, checked locked from
outside).

**Blacksmithing** (Icepick, from 2026-11-05: training to 100 at the forge and anvil on the tower's ground floor,
crafting and smelting back; **reached 100 on 2026-11-07**): read `SMITHING.md` first; the tool is `smith.py`, the rules
`rules/rules-Icepick-smith.json` (no guard, no pacing). Since 2026-11-07 he also smelts the junk gear in the vault's
smelting crates (`vault.py`, `rules/rules-Icepick-vault.json`; the vault door always ends locked and closed). Bridge 6 (build cuo-agent19) adds menus, gumps, target
cursors, skills and an event log that records what the user does by hand (`uo record`).

**Healing** (Burgers, from 2026-11-08: bandages from the pile on the tower floor on Isabel's ghost, one every ~10 s,
to 100): read `HEALING.md` first; the tool is `heal.py`, the rules `rules/rules-Burgers-heal.json`. Bridge 10 (build
cuo-agent27) adds `useOnGround` kinds (double-clicked where they lie) and `patients` (the user's characters `/use` may
aim at). Burgers is also mining's banker: check before running it.

**Lumberjacking** (Icepick, from 2026-11-12: chopping mounted in the guarded town around the mining route, logs
turned into boards, boards handed to Burgers to bank): read `LUMBERJACKING.md` first; the loop is `lumber.py` (mine.py's
Miner with the mining parts swapped out), the tour `lumbering.py`, the rules `rules/rules-Icepick-lumber.json` and
`rules/rules-Burgers-lumber.json`. It takes turns with mining (both use Icepick): never run both.

**Carpentry** (Icepick, from 2026-11-14: to 100 in the chest room from the floor's boards, everything made into the
trash barrel): read `CARPENTRY.md` first; the loop is `carp.py`, the rules `rules/rules-Icepick-carp.json`. It uses
Icepick, so not with mining or lumberjacking.

**Cooking for Intelligence** (Icepick, from 2026-11-17: raw fish steaks from the bottom chest by the forge, cooked
on the forge ONE AT A TIME, since a double-click cooks a whole stack for one skill check; Int to 100): read
`COOKING.md` first; the loop is `cook.py`, the rules `rules/rules-Icepick-cook.json`. Never the raw pile on the floor.

**The Castle** (from 2026-11-18: the user's new house, where the loot moves from the tower and Clem will live): read
`CASTLE.md` first. It covers getting in (two locked doors and a rune in a secure box), the 180 chests (the east
wall is primary, the west wall mirrors it, the south-east chests are the user's own behind a locked-down table, and
the south-west chests are the friend's and never touched) and the dump chests.

**Buying shovels** (Clem, from 2026-11-24: the Tinkers runebook's 7 tinkers bought out of shovels, each on his own
hourly clock, gold from his Ocllo bank box, home by the "skara" rune to the castle's north yard and the north door, into
the tools room): read `SHOVELS.md` first; the tool is `shovels.py`.

**Shovels and reagents for Burgers** (Clem and Burgers, from 2026-11-26: when the mining session or the user asks, 3 bags
of 50 shovels from the tools room and Burgers' four reagents traded to him at the Ocllo bank, 2 bags into his bank and
the 3rd in his pack, the empty backpacks home): read `BURGERS.md` first; the tool is `burgers.py`.

**Ingots for Tinkering** (Burgers and Clem, from 2026-12-04: every iron ingot in Burgers' Ocllo bank ingot bag to
the castle's ingot chest by the forge, 944,2326 top, for Icepick's Tinkering; a locked-down chest has no weight limit):
`clem_ingots.py` (Burgers stays at the bank and trades Clem what he can carry; Clem takes the skara rune with the first
trade, recalls to the north yard and in by the north door, and puts the rune back in the user's chest at the end).
`ingots.py` is Burgers doing it alone (too slow: no Meditation, he waits for mana between trips). Logs in
`~/claude/uo-agent-work/ingots/`; the procedure and everything learned: the skill `skills/uo-ingots/SKILL.md` (linked from
`~/.claude/skills/uo-ingots/SKILL.md`).

**Tinkering** (Icepick, from 2026-12-04: to GM at the castle forge from plain iron ingots, what he makes on three piles
on the floor beside him, the user's tinker's tools counted until they wear out): read `TINKERING.md` first; the loop is
`tink.py`, the rules `rules/rules-Icepick-tink.json`. Bridge 17 (build cuo-agent36) adds `/skilllock` (rules
`"skillLocks"`). It uses Icepick: not with mining, lumberjacking or anything else on him.

**Magery** (Icepick, Bananas and Machete, from 2026-11-28: Icepick casts at Bananas at the castle for Magery, Bananas
raises Resisting Spells and does Eval Int and Snooping on Machete, and Machete bandages Bananas): read `MAGERY.md`
first; the loop is `magery.py`, one thread per character. Bridge 16 (build cuo-agent35) adds `"aimAt"` (spells,
skills and cursors aimed at the user's own characters the rules name), str/dex/int and their locks in /status, and
`/statlock`.

**The user taking over (every character, every tool; the user, 2026-11-14: "that should be shared across all the
skills/agents").** Every character's rules have `"handOver": true`: any command the user gives a character themselves
(a step, a spell, a skill, a double-click, a target, war mode, an attack; not Razor's lifts and drops or single
clicks) makes its bridge refuse every action (423 "the user took over"; `takenOver` in /status) until it's handed
back. The shared part is in `uo.py` ("the user taking a character over"): `uo.TakenOver` (raised for that 423),
`uo.taken_over(info)`, `uo.login_routine(info, taken)` (the client's own double-clicks at login, the one known false
takeover), and `uo.call` refuses `/resume` over a takeover unless the caller passes `handback=True`. Rules for every
tool and every session:
- check `takenOver` (or catch `uo.TakenOver`) and stop at once: send nothing more to that character (no park, no
  hide, no recall, no "going home"), and don't act on the others in a way that depends on them;
- never resume over it. Only the user hands a character back: `uo --char NAME handback`, or a tool's `--resume`
  (which passes `handback=True`), run only when the user says so. The login routine (and the checked Razor
  double-clicks: fight.py's, and mine.py's `razor_corpse`, a corpse Razor opens before the client knows it,
  2026-12-16) are the only automatic resumes;
- one-off scripts too: never reuse a loop's park or "leave safe" step for a character the script didn't move
  (2026-11-14 11:59: a script's park recalled Burgers from the bank while the user was using him there).
mine.py and lumber.py stop on a takeover of either Icepick or Burgers (`UserHas`, a Stop that touches nobody);
Clem's tools (door, fight, trips, gems, carto, drawing, restock) and heal.py already worked this way.
The guard goes off with the takeover too (bridge 13, cuo-agent32): before that, a guard left on with an old alarm
kept using Hiding on Burgers while the user played him (2026-11-16 23:30). With an older client, turn the guard off
(`uo --char NAME guard off` works over a takeover) when a loop stops other than by parking.

**Attacked or robbed in town: "Guards!" (every character, every tool, always; the user, 2026-12-23).** "If someone
attacks or steals from you while you're inside town (within the protection of the guards) then you yell guards!"
Bridge 19 (`AgentBridgeTownGuard.cs`, build cuo-agent42) has the town guard call always on, whatever the rules, the
guard's on/off or a takeover: it says "Guards!" (the guard's `callGuards` words if set) the moment the character loses
hits, when the server says someone is attacking or stealing from him, and when something in his backpack goes missing
or a stack shrinks that nothing he sent explains (a double-click, pick-up, drop, equip or target on it in the last
15 s, a spell's one reagent of each in the last 10 s, or any craft, sale, purchase or trade in the last 15 s). A bag's contents count as handled when the
bag was (the sorting session, 2026-12-26: moving a bag of shovels out of the pack). Rules `"guardsOnHits": false`
leaves out the lost hits only where they're training (Bananas under Icepick's spells, MAGERY.md). At most
every 2 s; outside town the words do nothing. /status shows `guardsCalled`, /events "guards called". A session driving
a character by hand yells first too (`uo --char NAME say "Guards!"`). Why: 2026-12-22 01:43, a thief took Burgers'
black pearl at the Ocllo bank and a criminal troll killed him while his recalls fizzled; mine.py's stop had turned the
guard off, so nobody yelled.

**To sort loot, follow `skills/uo-sort/SKILL.md`.** It has the procedure, the safety rules, everything learned about
the server, and the user's keep rules. It's installed as the user-level skill `uo-sort` through a symlink
(`~/.claude/skills/uo-sort/SKILL.md` -> this repo's `tools/uo-agent/skills/uo-sort/SKILL.md`), so edit it here and
commit. If the symlink is missing on a new Mac: `mkdir -p ~/.claude/skills/uo-sort && ln -sf
~/claude/ClassicUO/tools/uo-agent/skills/uo-sort/SKILL.md ~/.claude/skills/uo-sort/SKILL.md`.

**Other sessions (the user, 2026-11-18):** several Claude sessions drive the characters at once. Before changing the
bridge or common code, building or installing a client, or asking for the clients to close, follow the skill
`skills/uo-team/SKILL.md` (linked from `~/.claude/skills/uo-team/SKILL.md`): find the other sessions and message them
first, and get any uncommitted work committed in its own commit.

**Waiting on a loop: end the turn (the user, 2026-11-28).** Run the loop with `run_in_background`, watch it with a `Monitor` filtered to stops and milestones, and end the turn. Events wake the session; in between the CLI shows idle. Never `Yield` or wait in a foreground command for a loop: that keeps the CLI spinning as if Claude were busy. The `/uo` skill, section 2.

**Commit everything, always (the user, 2026-11-28).** The tools write files in this folder as they run (uo.py adds
names to `names.json`, sorting and the top-ups relabel bags in `labels.json` and `layout.json`, the tools room count
is in `castle/tools-room.json`, the vault page in `vault/`), and no session saw those as its own, so they sat
uncommitted for days. After every tool run, loop stop or finished step, and before ending any turn in which a UO
tool ran, run `python3 -I commit_data.py` (commits just those data files and pushes to `fork`; nothing to do when
they're unchanged). Code and doc changes are committed and pushed by the session that made them, as they settle.
A Stop hook in `~/.claude/settings.json` also runs it at the end of every turn of any session under `~/claude`
(the user, 2026-11-28), as a backstop; still run it yourself after each run.

**`/uo <task>` (the user, 2026-11-17)** is the way into everything else: the skill `skills/uo/SKILL.md` (linked
from `~/.claude/skills/uo/SKILL.md` the same way) gets a new session oriented (docs, other sessions, running loops),
lists the user's rules, and says how to automate something new or run an existing loop. Keep its project table up to
date when a new job is added.

This file is the background: how the pieces fit, the house, open items and history.

## How it fits together

```
user's ClassicUO (Wine)                       this Mac
  AgentBridge.cs  <-- HTTP 127.0.0.1:7780-7789, bearer token -->  uo.py / uo  <--  the batch scripts  <--  Claude
     reads Agent/rules.json, writes Agent/<character>.json (port + token) on login
```

- **The bridge** runs inside the client when the character's profile has Options > Experimental > "Agent bridge"
  ticked (profile key `agent_bridge`; currently only on "Here's Johnny"). It starts on login and stops on logout or
  disconnect, so it survives server reboots without any setup. It costs no tokens and doesn't lag the game.
- **Requests run on the game thread, one at a time, paced** by the character's rules file: full speed (1.1 s, the
  bridge's floor, no breaks) for everything but mining (the user, 2026-11-05; root AGENTS.md, "Pacing is for mining
  only"),
  and are refused when unsafe: outside the rules area, out of reach (2 tiles, 12 for a wand target), someone else in
  the room (409 "paused"), double-clicking anything but a container or the item in the hands. If the server ever
  doesn't answer, the bridge stops (423) until `uo resume`. It holds actions during world saves.
- **Endpoints.** Read only (nothing sent to the server): `GET /status`, `/nearby?range=&containers=`,
  `/item?serial=`, `/contents?serial=&depth=` (with the container's gump and item area, and each item's art box),
  `/messages`, `/rules`, `/actions` (the send log). Acting: `POST /open`, `/close`, `/name` (single-click, a comma
  list), `/walk?x=&y=` or `?to=&distance=`, `/travel?path=x,y;...` (waypoints for the client's path-finder),
  `/steps?path=x,y;...&run=1` (bridge 18: an exact path, every tile next to the one before, each step straight to the
  client's walking, one request), `/move?serial=&to=&x=&y=&amount=` (amount splits a stack: the moved part
  keeps the serial), `/equip`, `/use?serial=&target=`, `/cancel`, `/resume`. Errors: 404 unknown item, 403 not
  allowed, 409 paused/too far/refused, 423 stopped.
- **`Agent/rules.json`** sits in the client folder (`<prefix>/drive_c/ClassicUO/Agent/`). A copy of the house's is
  in this folder (`rules.json`); restore it from here if it's lost.
- **The tools** (all Python 3, standard library only; `~/claude/uo-agent` is a symlink to this folder):

| Tool | Step | What |
|---|---|---|
| `uo` / `uo.py` | any | the command line and the importable library: every endpoint, labels, `move()` that walks and carries, world-save and barrel helpers; remembers every item name in `names.json` |
| `look.py BATCHDIR` | 1 | find the floor loot, open every container (nested too), write `inv.json`, `loot.json`, `targets.txt` |
| `idall.py $(cat BATCHDIR/targets.txt)` | 2 | name each item, wand only the "magic" ones, wands and staves first, swap ID wands as they run out |
| `plan.py BATCHDIR` | 3 | apply the keep rules and write `spec.json`; lists what goes to "needs your decision" |
| `sortbatch.py BATCHDIR/spec.json` | 4 | do it: new bags and markers, gear into bags, GM sets, trash to the barrel, smelting crates, cutting, scrolls, reagents, gems, potions, supplies; empty loot bags back to the crate; records the chest map |
| `finish.py` | 5 | ID wand back to the spares pouch, Johnny to the middle of the room |
| `inventory.py`, `vault/` | 6 | the vault's full inventory (`vault/inventory.json`) for the shared page "The Vault" (`vault/index.html`, published at https://claude.ai/artifact/5nsmouJoGEEEMFdaffrXLP), counted and published only when the user asks (`--asked`, 2026-11-20) |
| `castle_site.py`, `castle.py`, `castle_plan.py` | | the castle (CASTLE.md): the sorting steps above work there too, with `look.py --side east|west`; chests, walks, the user's table and the intake chests for them; getting in and out; the storage plan |
| `castle_move.py`, `tower_down.py` | | the move from the tower vault (done 2026-11-19); the tower's ground-floor chests, recorded and moved exactly as they lie (CASTLE.md) |
| `survey.py`, `layout.py` | | open every chest and record the map in `layout.json` (`--known` sends nothing and checks labels against positions); print the map |
| `tidy.py` | | re-lay a crowded chest's bags in one row with markers under them |
| `moves.py`, `potions.py` | | a list of moves at the bridge's pace; potions by strength (the server hides strengths) |
| `mine.py`, `carto.py`, `smith.py`, `vault.py` | | the mining loop (MINING.md), Clem's cartography (CARTO.md), Icepick's smithing and his smelting of the vault's junk gear (SMITHING.md) |
| `heal.py` | | Healing with bandages on a ghost (HEALING.md): Burgers on Isabel |
| `trips.py`, `drawing.py` | | Clem's trips to the mapmaker in Ocllo (CARTO.md, "Vendor trips"): buy him out, then sell drawn maps and buy them back; home by Recall straight into fight.py's front-of-the-tower mode. Once every drawn map is sold, drawing.py draws world maps on all the blanks, then back to selling |
| `restock.py`, `door.py`, `fight.py`, `fight_scenes.py`, `fight_sim.py` | | Clem's reagents before he leaves (below 25: restock at the chest), the front door, his fights, and offline checks of the fight decisions (COMBAT.md) |
| `commit_data.py` | | commit and push the data files the tools write by themselves (names, labels, layout, castle, vault, routes): after every run and before a turn ends |
| `blackbox.py` | | read-only recorder: copies every client's bridge event log (what was sent after Razor, messages) to `~/claude/uo-agent-work/blackbox/<Character>-<date>.jsonl`, across client restarts; `--show N`. Started 2026-11-06 for Razor's jammed drag queue (a pick-up the server took with no drop after it: Razor holds every later pick-up and double-click for up to 2 minutes; its "Drop What You are Currently Holding" hotkey frees it) |

Batch working files go in `~/claude/uo-agent-work/batchN/`. They're scratch: nothing there is needed later.

## The house (map 0)

The chest room is on the second floor (z 26) of the user's stone house: x 1758-1763, y 1402-1412 (the rules area;
floors above at z 46+ and below at z 6 hold other things, so filter by height). The green squares on the floor are cut
cloth (decoration; never touched). The other room, with rows of bags on the floor, is at x 1750-1756: Clem's map bags (CARTO.md), not
Johnny's.

**The chest wall** at y 1402: 6 columns (x 1758 to 1763, left to right) by 4 high (z 38 top, 34, 30, 26 bottom).
Labels say "(col N, ROW)" with rows counted from the top.

| | col 1 (1758) | col 2 (1759) | col 3 (1760) | col 4 (1761) | col 5 (1762) | col 6 (1763) |
|---|---|---|---|---|---|---|
| top | swords | fencing | plate | jewellery | scrolls | GM armour sets |
| 2nd | axes | archery | chain & ring + coifs | magic clothing | reagents | needs your decision |
| 3rd | maces & staves | magic wands | leather + caps | spare + invulnerability shields | miscellaneous | supplies & ID wands |
| bottom | polearms | bone armour | studded | helms | gems | plain gear |

Every chest and every bag inside one is labelled in `labels.json`; `python3 layout.py` prints what each chest holds.
Each bag has a marker item under it showing its kind (except GM set bags). Empty as of 2026-11-01: leather + caps
and studded (they'll take invulnerability leather and studded, the only kind kept now), bone armour, the spare in
column 4, miscellaneous (crystal balls and other odds and ends); the gems chest is mostly free.

**Crates and the rest:**
- Potion crates: a stack of six at 1758,1404 (z 26 up: heal, cure, refresh, agility, strength, poison) and
  explosion at 1758,1405. One mixed pile each (strengths are hidden).
- By the door, a stack of six at 1758,1411: smelting 6 (bottom), 1, 3, 4, 5, 2 (top) since 2026-11-08 (the user
  restacked them). They hold about 400 stones
  each (not locked down; the user won't lock them, since the metal gets smelted soon), roughly 55-75 metal pieces.
- Trash barrel at 1758,1410: deletes after 3 minutes, or at once on the 50th item.
- New backpacks crate at 1763,1405: empty bags for sorting, and where emptied loot bags go.
- Spares pouch for ID wands and staves inside the supplies chest (top left). 220 charges on 2026-11-01.
- Johnny ("Here's Johnny", 0x0003E672): backpack 0x4079CC26 holds the user's scissors (for cutting), a saw (logs
  into boards, from 2026-11-09) and a dagger; leave all three. The user plays Johnny too: on 2026-11-08 both were gone, so cutting waited (the skill, "Where rejects go").

## Open items (2026-11-01)

- **Mining** is under way (MINING.md): the bridge now has per-character rules files (`rules/rules-<name>.json`,
  copied into the client's Agent folder), several areas, trades, casting, Hiding, mounts and the guard. For sorting
  while they're logged in, set `UO_CHAR=Johnny`: every tool then uses Johnny's bridge only (2026-11-04).
- **Bridge fix for the next client build**: in `Move`, count any message from the drop target as an answer (the
  barrel's "The trash is full! Emptying!" is spoken by the barrel, not a system message, so it causes a false stop
  that the scripts resume with `uo.resume_after_barrel_emptied`). The vault's barrel also says "The item will be
  deleted in three minutes." after every drop (2026-11-07), so each drop there stops the bridge.
- **Bridge fix for the next client build** (2026-11-21): `Open` doesn't call `CheckReachable`, so `/open` ignores
  the rules' offLimits (and areas) for carried containers; Clem opened the user's trapped pouches that way. Until
  then `uo.call` refuses `/open` of an offLimits serial.
- **`uo.wait_out_world_save` is too trusting** (found 2026-11-05 by the cartography session): it takes any 423 stop
  for a world save while a save's messages are among the last 15, so a real stop shortly after a save gets resumed
  and the action re-sent (12 double-clicks in a row for Clem). Fix: only count save messages newer than the stop.
  It's shared with `mine.py`, so it wasn't changed while the mining loop runs; `carto.py` guards against it itself.
- **GM sets 2 and 3** have plain (non-GM) gorgets. sortbatch puts the next GM gorgets into those sets and sends the
  plain ones to smelting.
- The effect recorder can be dropped from the client once the user is happy with the buff tracker.
- Not built: an MCP server wrapping the bridge, and an in-client "sort now" button (the user prefers asking Claude).

## History

The full working notes from those first two days are in `HISTORY.md` (a log; this file and the skill win where
they differ). Summary:

- 2026-10-31: bridge built in steps (read only, then actions, pacing, art sizes). Around 23:00 the server stalled for
  everyone just after a burst of about 55 fast opens; it wasn't the bridge, but that's why the pacing and the
  stop-on-silence rule exist.
- 2026-11-01: first sort and a re-sort under Emetah's keep list; batches 2-6 (about 1,300 items); the chest survey and
  map; GM sets; the trash barrel; crate groups; shields, leather and studded cut back to invulnerability only; the
  smelting chest replaced by crates; chest labels fixed to count rows from the top. Installed client: build cuo-agent7.
