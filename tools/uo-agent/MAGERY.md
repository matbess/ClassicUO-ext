# Magery: Icepick casts at Bananas, Machete heals (from 2026-11-28)

Three of the user's characters train together at the castle, at 936,2336 (map 0). The loop is `magery.py`. It needs
**bridge 16** (build cuo-agent35): spells, skills and target cursors aimed at the user's own characters named in
the rules' `"aimAt"`, and `/status` with str/dex/int and their locks, plus `/statlock`.

## The user's plan (2026-11-28)

- **Icepick** raises Magery by casting at **Bananas**. The spell for each level comes from the user's Razor macro
  `~/Games/Razor/Macros/magery-leveling.macro` and its restock agents (Razor profile `icepick.xml`):

  | Magery (shown value) | Spell | Reagents (1 of each from the crate, loaded before each cast) |
  |---|---|---|
  | below 62.7 | Lightning (30) | mandrake root, sulfurous ash |
  | below 82.9 | Energy Bolt (42) | black pearl, nightshade |
  | from 82.9 | Flamestrike (51) | sulfurous ash, spider's silk |

  The macro casts at 55 mana or more and meditates otherwise. The crate is `0x40830DE3` at 936,2335.
- **The scrolls first**: the piles on the floor next to him (Lightning 936,2337, Energy Bolt 935,2337,
  Flamestrike 935,2336; 75, 72 and 75 on 2026-11-28). The user: "scrolls are considered 2 spell levels below the
  spell ... it will succeed more often and you get less experience gains from it ... use all the scrolls first ...
  Use them in order, so lighting, then energy bolt, then flamestrike. When the scrolls are out we move on to spells."
  Claude pointed out that, on the standard T2A difficulty, a Lightning scroll can't fail (so can't teach) above
  about 34 Magery, and Icepick was at 38.8 (an inference: SKILLGAIN.md's "too easy means no gains" and the macro's
  62.7 matching Lightning's top; not measured for Magery, and his base is 28.1 under the shown 38.8). Offered: test
  15-20 Lightning scrolls on the first run and count fizzles and gains. `--scrolls useful` (Energy Bolt scrolls below 62.9, Flamestrike scrolls
  from 37.1 to 77.1) and `--scrolls ordered` (the user's order) are both there. **The user decided** (2026-11-28):
  "test out 20 lightning scrolls first so we learn if there's any gains. If there are gains then just use them all,
  if not then skip to energy bolt." That's `--scrolls tested`, the default: 20 Lightning scrolls (the log says
  `LIGHTNING TEST:` with the fizzles and gains), then every pile in order to the end (Energy Bolt, Flamestrike).
- **Bananas** "should just be standing there doing Evaluating Intelligence on Machete". He alternates that with
  **Snooping** on Machete's pack "until his Dex reaches 35, then he should stop doing that, we need to lock his dex
  at 35". The bridge locks it (`/statlock`). If the server doesn't confirm the lock, the loop says so and the user
  locks it. Int too (the user, 2026-11-28, Bananas at Int 82): "When int gets to 90 lock it" (`INT_TO`). If the server doesn't confirm it, the loop stops: "if the server doesn't allow it then stop. I
want it locked at 90".
- **The skills cap** (the user, 2026-11-29): Magery went 58 minutes without a gain (14:05-15:02) because Icepick's
  skills totalled 700, the server's cap, with nothing set to go down; the user set Hiding down. "make it stop if that
  ever happens so we don't just waste reagents": before every cast the loop stops if Magery's lock isn't up, or if
  the skills total 700 and no skill with points is set down (`SKILL_CAP`, `Char.capped`).
- **Machete** is the healer: "doing bandages on Bananas whenever his HP gets <= 45. So he needs to be checking
  bananas HP a lot." The loop reads Bananas' exact hits from Bananas' own bridge several times a second. Reads send
  nothing to the server and aren't paced.
- **Icepick stops casting** "whenever Bananas HP <= 35 so he doesn't kill him". Bananas has 81 hits. Raised to
  **45** for now (the user: "We could raise it to 45 to be safer for now until we have more data"). The loop logs
  every hit (exact) per spell; decide the line from those numbers.
- **Machete bandages at 45, then up to full while Icepick holds** (the user, 2026-11-28, after 21 bandages in 10 min at 60: "let's try it at 45 instead and hold the casting at 45 until it comes back up higher"; `--heal-at 45 --stop-at 45`). Before that: **Machete bandaged at 60** so Icepick rarely waits (the user, 2026-11-28: "Yes you can start bandaging at 60";
  `--heal-at 60`, the default).
- **Meditation as the macro does it** (the user, 2026-11-28: "Follow the macro for meditation"): cast at 55 mana
  or more, otherwise meditate up to 55 (`--meditate-to 55`, the default). While Bananas is too low to cast at, he
  meditates meanwhile.

## Safety

- **Bananas' rules have no guard.** A guard's "callGuards" would yell for the guards at every hit he takes. For the
  same reason they have `"guardsOnHits": false`: bridge 19's always-on town guard call (AGENTS.md) would otherwise
  yell at every one of Icepick's hits.
- Icepick checks Bananas' hits right before every cast. If Machete's loop stops for any reason, all three stop:
  Icepick never casts without a healer.
- The user taking over any of the three stops all three, and nothing more is sent to anyone.
- The pouches on the tables beside Icepick are in his `offLimits`.

## Running it

```
python3 -I magery.py run [--scrolls tested|ordered|useful] [--heal-at 60] [--stop-at 45] [--meditate-to 55|full]
python3 -I magery.py stop        # after the actions under way
python3 -I magery.py report
```

Run it in the background and watch `~/claude/uo-agent-work/magery/magery.log` with Monitor. It puts the three rules
files in (`rules/rules-{Icepick,Bananas,Machete}-magery.json`) and Icepick's mining rules back at the end. Icepick
is mining's character: tell the mining session when this starts and when it ends.

## Not tested yet

Everything up to the bridge install. The first run should be small (a few casts, watched). Check that: a scroll can
be used where it lies (if this server says it must be in the pack, the loop switches to taking one into the pack
each time); Eval Int's answer on Machete; a snoop's answer; Machete's bandage end messages; the Dex lock.

## Learned on the first runs (2026-11-28)

- **Hold until healed.** The user: "you're supposed to hold your casts until his HP is back up. Forget about the
  bandages, watch his HP." At `--stop-at` (45) or under, Icepick casts nothing until Bananas is back to full
  (`--resume-at full`, the default).
- **Scrolls from the pack, aimed through the cursor.** The user picked up the Lightning scrolls: "they have to be
  in my backpack to use scrolls". The loop double-clicks the scroll in the pack, waits for the cursor (about 1.2 s
  after the words) and aims it with `/target`, which checks "aimAt" at spell range. (`/use target=` checks a
  character as a bandage patient, 2 tiles: that refused every scroll on the first run.) A floor pile is moved into
  the pack whole when its turn comes. Eval Int goes the same way (`/skill cursor=1`, then `/target`), because its
  only answer is often Machete's own line, which halted Bananas' bridge.
- **"This may flag you criminal!"** ClassicUO asks before a harmful spell at an innocent (blue) character, with its
  own popup, which the bridge doesn't answer. Bananas was gray at first (failed snoops), then blue again. Untick
  **Options > Combat > Query before attack** on Icepick, or the loop waits on the popup.
- **Lightning test:** 16 real Lightning scrolls at Magery 28.1 (shown 38.8): 0 fizzles, 0 gains, 3-7 damage. Then
  Energy Bolt scrolls: 43 used, 27 fizzled, 4 gains (28.1 → 28.5), up to 14 damage.
- **Snooping:** Bananas' Snooping lock is down. Every failed snoop lost him karma, and 37 snoops raised no Dex.
  Paused (`--no-snoop`) until the user decides.
- **The rest of the scrolls are saved for spellbooks** (the user, 2026-11-28 16:08, putting the 59 Lightning and
  4 Flamestrike scrolls back on the floor: "I want to save them for spellbooks"). From then on: `--scrolls none`,
  spells with 1 of each reagent from the crate. A scroll or pile that disappears (404) is looked for again, no stop.

## Done (2026-12-01 17:12)

Icepick's Magery reached 100 at 17:12 on 2026-12-01 (from 28.1 base on 2026-11-28 14:57). Lightning to shown 62.7
(2026-11-29 17:26), Energy Bolt to shown 82.9 (2026-11-30 01:31), then Flamestrike. Gains at the top were slow
and lumpy: 94.7 held for 2.5 hours (2026-12-01 00:44-03:15) with nothing wrong, then came in a run. By the end
Bananas had Resisting Spells 90.1, Eval Int 100, Snooping 24.8, Dex locked at 35 and Int locked at 90; Machete
Healing 70, Anatomy 51.5. Stops along the way that the loop now rides through: "That being is not damaged", a
world save during a bandage, a 503, a quiet reagent drop, the crate listing only some piles after the nightly
reboot (wait 15 s), and the other characters' spell words in Bananas' answers.
