---
name: uo-ingots
description: Bring ingots from Burgers' Ocllo bank to the castle in Ultima Online - Burgers stays at the bank and trades Clem what he can carry (about 2,800 ingots a trip), Clem recalls on the skara rune to the castle's north yard, in by the north door, and puts them in the ingot chest by the forge for Icepick's Tinkering; every colour, his reagents checked before every trip. Use when the user asks to bring, carry, move or haul ingots from the bank to the castle, the forge or the ingot chest, or says Icepick needs ingots for Tinkering or smithing.
---

# Ingots from Burgers' bank to the castle

First done 2026-12-04: 85,436 ingots (52,806 iron, 32,630 coloured) in 26 trips of about 35 s each. The user: "Burgers
will need to bring the ingots to the castle for icepick to use ... They're in his bank"; "no.. bring them ALL";
"bring all the ingots, not just iron".

## Who, where

- **Burgers stays at the Ocllo bank** (3686,2506) the whole time; he banks, takes from his ingot bag `0x4045C032`
  what Clem can carry, trades it to Clem, hides. He does no trips: GM Magery but no Meditation and 40 mana, so he
  waits minutes for mana between recalls (the user: "he doesn't have enough mana. Leave burgers at the bank and use
  clem").
- **Clem carries.** His "Ocllo Bank" rune (`0x408F827E`) lands him at 3686,2505. Home on the **skara rune**
  (`0x406EAA74`, the north yard, 935,2328), in by the north door (locked behind him), to the ingot chest
  `0x4058C67C` (944,2326 top; stand at 945,2325).
- **The skara rune lives in the user's chest** (938 top, `0x406E70A6`). Clem takes it out for the job and puts it
  back at the end (the user: "you're not supposed to be holding onto the courtyard rune for a long time").
- **The ingot chest is locked down: no weight limit** (the user: "it's a locked down chest, there is no weight
  limit"). Never cap it.
- Ingots weigh 0.1 stone. Clem carries `(weightMax - 10 - weight) * 10`, about 2,800-2,880.

## Before running

1. **Burgers belongs to the mining session** (mine.py, lumber.py bank with him). Message `mining` first (the
   `uo-team` skill) and wait until its loop is stopped; tell it when you're done and how many left his ingot bag.
2. Burgers must be at the Ocllo bank; Clem anywhere inside the castle (or at the bank already holding ingots).
3. Clem's things in his pack stay: never open his pouches `0x408558A0`, `0x4085588D`, `0x4085589F` (trapped); the
   user's loot bag and his hatchet `0x4084BB01` stay. If he carries tools (axes), put them away first
   (`tools_room.py`) so he has room.

## Running it

```
cd ~/claude/uo-agent-work/ingots && python3 -I ~/claude/ClassicUO/tools/uo-agent/clem_ingots.py run >> clem.out 2>&1   # run_in_background
python3 -I ~/claude/ClassicUO/tools/uo-agent/clem_ingots.py stop     # no more trips after this one
```

Watch with a Monitor on `clem.out` filtered to `trip [0-9]+:|FINAL|STOPPED|Traceback|Error|out of|TOPUP|has no|table`
and end the turn. Each trip logs `trip N: X ingots into the ingot chest (it holds T); L left in the bank`. Tell the
user only stops, surprises and the end; a total now and then is enough.

It ends by itself when the bank bag is empty: the rune back in the user's chest, Clem inside, Burgers hidden at the
bank with his rules put back and guard off. Then run `commit_data.py`, message `mining`, and tell the user the
totals (iron and coloured separately, what the chest holds now).

`ingots.py` is the old Burgers-alone version (front door by his "Forest Near Skara Brae" rune `0x406EAA81`): too
slow, kept only for reference.

## What the script does every trip, and why

- **Reagents before every trip out** (the user: "You're supposed to check for reagents way before you end up running
  out"; Clem ran dry at the bank on trip 16): while inside, any reagent under 25 is topped up from the user's
  entrance chest (938 2nd, `0x406F2466`); fewer than 2 of each Recall reagent stops the run **inside**. The count
  walks every bag in his pack (loose reagents the user hands him count too).
- **The entrance chest runs out → top it up** (the user: "you need to look for more bloodmoss if the chest is
  out"): `reagents_topup.py` from the user's personal chest by the forge (2327 2nd, `0x4059020A`), then the main
  chest (east 2336 3rd). Report the two full tables (entrance chest; what's left in the forge chest).
- **Every colour** of ingot (`ingots.ALL_COLOURS = True`), all into the same chest.
- **The chest takes a drop without a word**, which halts the bridge ("went quiet"): the script checks the ingots left
  his pack, then `/resume`s. Not the user.
- The bank is checked before Clem leaves, so he never recalls there for nothing; ingots he already holds (a stopped
  run) go straight to the chest when it starts again.

## Known stops

- **The user's lockdown table is gone** (they removed it 2026-12-04 so Burgers could pass): `finish.py` and the tools
  room walk want to lock it down and stop with "the table is not on the ground" / "the table may still be aside".
  The script treats that as done (nothing to lock). If the table is back, it locks it as usual.
- **False takeovers on the west stairs**: a "step" Clem's own ramp walk triggered (2026-12-04 21:55, the user: "no,
  i didn't"). If the user says it wasn't them, `uo --char Clem handback` and run again. Otherwise it's theirs: stop,
  touch nothing, tell them.
- **Out of reagents outside**: shouldn't happen now; if it does, Clem is stranded where he is. Tell the user; never
  recall him from somewhere else on another character's reagents without asking.

## Files

- `tools/uo-agent/clem_ingots.py` (the job), `ingots.py` (constants, `ingots_in`, Burgers-alone version),
  `burgers.py` (Burgers at the bank, trades), `shovels.py` (Clem's recalls, north door, reagents, the rune),
  `reagents_topup.py`.
- Log: `~/claude/uo-agent-work/ingots/clem.out` and `ingots.log`.
