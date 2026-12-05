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

- Icepick stands where the user put him, by the forge (946,2324), and never walks ("stand on the square I have him on
  right now").
- **Iron ingots only**, plain (hue 0), from the ingot chest by the forge (top of its column; `clem_ingots.py` filled
  it, the `uo-ingots` skill): "Use only the iron ingots for now, not the colored. I don't want you using any shadow or
  valorite ingots, those are saved for crafting armor." 300 at a time in his pack.
- **Tinker's tools**: the user's pouch of 20 (from the tower's chest by the stairs; it had ended up in the user's
  runes and bags chest in their vault room), now in the chest directly under the ingot chest. One at a time into his
  pack; each counted until it wears out. The user: "you need to figure out how long they last and then we have to
  buy a lot more so you have enough" (the Tinkers runebook's 7 tinkers sell them; `shovels.py`'s trips).
- **What he makes goes on three piles on the floor beside him** (the user: "a pile on the ground, 1 pile for clock
  parks, lockpics and heating stands each"): clock parts right next to him to the east (947,2324), lockpicks one tile
  further (948,2324), heating stands just south-east (947,2325). Stackables merge onto their pile.
- Rules: `rules/rules-Icepick-tink.json` (the forge corner, the other forge chests offLimits, `skillLocks`).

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
