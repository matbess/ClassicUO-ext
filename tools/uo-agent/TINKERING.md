# Tinkering: Icepick to GM at the castle forge (from 2026-12-04)

The user, 2026-12-04: "icepick is done with magery, he's going to get GM tinkering now". The point of it: hatchets
(crafted only; nobody sells them) for the tools room. He was trained to 30 at an NPC first.

## The user's guide (by the displayed value, not the base)

| Tinkering | Item | Materials |
|---|---|---|
| 0 - 30 | the NPC tinker (done) | |
| 30 - 45 | clock parts (under Parts) | 1 ingot |
| 45 - 90 | lockpicks | |
| 90 - 100 | heating stands | |

At the start: 31.3 displayed, base 25.0. Skill total at the 700 cap: **Meditation 99.9 pointed down** gives the
points; **Hiding is pointed down once Tinkering's base reaches 99.9** (the user; bridge 17's `/skilllock`). Herding is
pointed down too but has 0 real skill, so it gives nothing (checked 2026-12-04, the user: "You have to check these
things").

## Where everything is

- Icepick works on the square the user put him on by the forge, 947,2325 ("stand where I have him right now, it's
  a safe square"), next to a trash barrel the user set down for him (948,2324). The ingot chest and the tools chest are
  out of reach from there: he steps back one tile (946,2324, his first square) only to restock.
- **Iron ingots only**, plain (hue 0), from the ingot chest by the forge (top of its column; `clem_ingots.py` filled
  it, the `uo-ingots` skill): "Use only the iron ingots for now, not the colored. I don't want you using any shadow or
  valorite ingots, those are saved for crafting armor." 300 at a time in his pack.
- **Tinker's tools**: the user's pouch of 20 (from the tower's chest by the stairs; it had ended up in the user's
  runes and bags chest in their vault room), now in the chest directly under the ingot chest. One at a time into his
  pack; each counted until it wears out. The user: "you need to figure out how long they last and then we have to
  buy a lot more so you have enough" (the Tinkers runebook's 7 tinkers sell them; `shovels.py`'s trips).
- **What he makes** (the user, 2026-12-04, after first saying three piles: "Throw clock parts and heating stands in
  teh trash and put lockpicks on a pile on the ground"): clock parts and heating stands into the trash barrel next to
  him; lockpicks onto one pile on the floor (948,2326), stacked (a single one shows no amount, so stacking is by kind).
- Rules: `rules/rules-Icepick-tink.json` (the forge corner, the other forge chests offLimits, `skillLocks`).

## Buying tinker's tools (Clem, `tinktools.py`)

The user, 2026-12-04: "have Clem buy tinker's tools from the tinkers" ... "put them in some backpacks on the ground
near you by the forge". A tool lasts about 64-72 crafts. `tinktools.py` is `shovels.py` with the goods changed
(tinker's tools, 8 gold, 20 per tinker, its own clocks and state in `~/claude/uo-agent-work/tinktools/`): the tools go
into backpacks on the floor beside Icepick (946,2325, where the user put the first one), 50 a bag, empty backpacks
from the spare backpacks chest set out ahead of each load. Clem keeps 4 places free in his pack (the user: "he's at
125 already and can't carry any more. you're supposed to watch that"). It stops at TARGET (300) in the bags.
Icepick takes his next tool from the chest under the ingot chest, then from those backpacks, on his own; with none
anywhere he waits for Clem's next load (the user: "You need to be able to figure it out and keep running while i'm
away").

```
python3 -I tinktools.py run      # run_in_background; stop | pause | resume | status
```

## Known bug: /skilllock (bridge 17)

2026-12-06 05:38: tink.py pointed Hiding down at base 99.9 and the bridge answered `"lock": "up", "set": false`.
`SetSkillLock` only sends the request (`GameActions.ChangeSkillLockStatus`) and waits for the client's lock to change,
but this server doesn't echo lock changes, and the client's own skill gump sets `skill.Lock` itself after sending. So
the server has most likely taken the change, and the client just doesn't show it. Fix for the next bridge build: set
`_world.Player.Skills[id].Lock = state` after sending, as SkillGump does. Until then the user checks the arrow by
hand.

## How this server does it (2026-12-04)

- Double-click the tinker's tools: "What materials would you like to work with?" with a target cursor: target the
  iron ingots in his pack. Then a category menu (clock parts are under "Parts"), then the item menu
  ("clock parts: 1 Ingots"). No Make Last; about 8 s a craft.
- "You create the item." or "You failed to create the item, and some of your materials are lost." At 31 most fail
  (1 of 11).
- An /open of a chest that's already open clears what the client knows of it until the server sends it again: each
  chest is opened once a run.

## Running it

```
python3 -I tink.py run        # run_in_background
python3 -I tink.py stop       # after the current craft
python3 -I tink.py report
```

Log `~/claude/uo-agent-work/tink/tink.log`. Watch with a Monitor on `now making|is under|STOPPED|WAITING|wore out|tools
low|-> [0-9]+\.0 \(|Hiding|Traceback|Error`. It waits (sends nothing) when the tools or the iron run out, and stops
on a takeover, on anything it doesn't recognise in his pack, or at base 100.

## Progress

- 2026-12-04 23:17: started on clock parts at 31.3 (base 25.0).
- 2026-12-05 01:54: 45, lockpicks (under Tools, 1 ingot). 18:59: 90, heating stands (under Miscellaneous, 4 ingots).
- **2026-12-06 05:40: GM (100.0)**, after about 10,950 crafts in 30.5 hours (including a reboot rollback each night and
  one hung connection the user reconnected). About 16,500 plain iron ingots used (53,381 at the start, 36,889 left in
  the chest); 183 tinker's tools worn out, about 60 crafts each; 143 spares left by the forge. Rough pace: 31-45 about
  10 min a point, 45-90 4 to 1 points an hour, 90-100 about an hour a point.
