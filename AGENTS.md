# Notes for agents working on this fork

This is the user's fork of ClassicUO (github.com/matbess/ClassicUO-ext). All of the user's changes are on the branch
**`extensions`**, on top of upstream commit `ee79d7e` (ClassicUO 1.1.0.347). Remotes: `fork` is the user's repository
(push here), `origin` is upstream ClassicUO (never push there).

## The user's setup

- They play Ultima Online on an Intel Mac through the Sikarugir Wine wrapper `~/Applications/Sikarugir/ClassicUO-Wine10.app`.
  The client lives in its Wine prefix at `drive_c/ClassicUO`, with Razor CE (`~/Games/Razor`); `Play.bat` starts several
  clients sharing one `settings.json`. The accounts are burgers (Icepick), burgers2 (Burgers) and burgers3 (Clem).
  **`tools/uo-agent/relaunch.py`** kills every client and logs the three in again with the saved password (the user,
  2026-12-20: for frozen clients and failed logins after the nightly reboot): `ClassicUO.exe -username ACCOUNT
  -autologin true -skiploginscreen`, the wrapper's own Wine and settings; autologin is put back to false after.
  `wineserver -k` doesn't close the wrapper's wineserver from outside (seen 2026-12-20), so it SIGKILLs what's left.
- The server is a private one based on the UOSA (Second Age, T2A-era) server code, hosted elsewhere by someone who no
  longer plays. Besides the user's brother (who cooperates) there are now a couple of other players (2026-11-01).
  There's no moderation now. Mining and lumberjacking out in town had a slow, human-like pacing in case old rules come
  back; since 2026-11-13 it's behind a flag and **off** (see "Pacing" below).
  Staff get the normal guard like anyone
  else (the user, 2026-11-04: the old stand-still-and-tell-the-user rule for staff is gone).
- `UOSecondAge.app` is the original UOSA launcher: leave it untouched. Game data files: `~/Games/UOSA-data`.
- "Crashes" have turned out to be server-side disconnects before; check the macOS log (tcp_connection_summary) before
  assuming the client crashed. Razor.exe is IL-patched for a runebook gump crash; WINEDEBUG is `fixme-all`.

## Rules from the user

- **Don't mess up the running game.** Never install, smoke test or run `wineserver -k` while their clients run; ask
  them to close the clients, and ask before installing. Back up `cuo.dll`/`cuo.pdb` first (`tools/build/install.sh`).
- Never expose the account password: don't copy their `settings.json`, and don't use `-packetlog` (it logs the password).
- Check source out under `~/claude`, not a temporary folder.
- Commit and push to `fork` when the user asks (they have said yes to pushing tool and doc changes as they settle).
- **Every change gets committed and pushed, always** (the user, 2026-11-28: "add a rule ... so the work always gets
  committed and pushed to git"). Nothing a session did is left uncommitted when its turn ends: your own code and
  docs as they settle, and the data files the tools write by themselves (`names.json`, `labels.json`, `layout.json`,
  `castle/`, `vault/`, `routes/`, `thieves.json`): run `python3 -I tools/uo-agent/commit_data.py` after every
  tool run, loop stop or finished step, and before ending any turn in which a UO tool ran (it commits only those
  files and pushes to `fork`). Before ending a turn, `git status --short` should be clean of your work.
  Commit identity is set in the repository: matbess <1884731+matbess@users.noreply.github.com>. Push access is a
  repo-only deploy key (`~/.ssh/github_classicuo`, ssh host alias `github-classicuo`). No `gh` CLI on the Mac.
- Don't draft feedback reports about the session.
- **Clem outside the tower** (the user, 2026-11-06; `tools/uo-agent/COMBAT.md`): the front door always ends locked
  and closed; never stop watching him while he's out unless the user is controlling him; always park him back
  inside; never leave him standing among creatures; once the user takes over, only they hand him back.
- **Pacing** (the user, 2026-11-05: "for johnny too, for everyone"; 2026-11-13: "remove that pacing for lumberjacking
  and for mining. There should be a flag around it so we can enable/disable it. Disable it for now."). Everything
  runs at **full speed**: inside the tower or house (Johnny's sorting, Clem's cartography, Icepick's smithing), the
  bank, and now mining and lumberjacking out in town too. Full speed is the bridge's floor of 1.1 s between requests,
  no breaks, and no waits added in scripts: in the rules file `"pacing": { "gap": [1100, 1100], "burst": 1000,
  "break": [1100, 1100], "aim": [0, 0] }`. The town pacing (mining's and lumberjacking's slow, human-like gaps,
  MINING.md "Pacing") is kept in their rules files behind a flag: `python3 -I tools/uo-agent/pacing.py on|off`
  (`tools/uo-agent/pacing.json`; off since 2026-11-13). mine.py and lumber.py write full-speed rules while it's off.

## What the fork adds (one commit per feature)

| Feature | Profile key | Where |
|---|---|---|
| Forgiving item pick-up range | `forgiving_pick_up_range` | item pick-up |
| Info bar items one per line | `info_bar_vertical` | info bar gump |
| Buff tracker: works out buffs and debuffs on servers that send no buff packets (UOSA), from stat changes, flags, light, body, spell sounds and effects, words and messages | `track_buffs` (on by default) | `Game/Managers/BuffTracker.cs` |
| Option to hide the buff bar frame and rotate gem | `buff_bar_frame` (on by default) | buff gump |
| Tip of the day hidden at login (the user, 2026-12-05: "I don't want to see Tips when I log into CUO"); tick it in Options > Experimental to see them again | `show_tips` (off by default) | `Network/PacketHandlers.cs` TipWindow |
| Two counter bars (the user, 2026-12-07): Options > Counters has Enable Counters 1 and Enable Counters 2, each with its own "Highlight red when amount is below"; the other counter settings apply to both, and the UseCounterBarSlot macro uses bar 1 | `counter_bar2_enabled`, `counter_bar2_highlight_on_amount`, `counter_bar2_highlight_amount` | `Game/UI/Gumps/CounterBarGump.cs`, `OptionsGump.cs` |
| Effect recorder for studying buff signals (logs to `Logs/Effects`); can be dropped once the tracker is settled | `record_effects` | `Network/EffectRecorder.cs` |
| **Agent bridge**: a local HTTP API that lets an agent such as Claude see the game and act as one character | `agent_bridge` (Options > Experimental) | `Game/Managers/AgentBridge.cs`, hooks in `World.cs` and `Network/PacketHandlers.cs` |

The agent bridge and its tools are how Claude sorts the user's loot (as Johnny), mines (as Icepick, with
Burgers banking), trains Cartography (as Clem), fights (as Clem, a bard-mage, outside the tower) and trains Healing
(Burgers bandaging Isabel's ghost: **`tools/uo-agent/HEALING.md`**, `heal.py`), and is starting on lumberjacking
(Icepick: **`tools/uo-agent/LUMBERJACKING.md`**). Everything
about the bridge and sorting lives in **`tools/uo-agent/AGENTS.md`**; mining is in **`tools/uo-agent/MINING.md`**
(the user's rules, the route, the guard, everything tested) and `mine.py`; cartography is in
**`tools/uo-agent/CARTO.md`** and `carto.py`; fighting and the front door in **`tools/uo-agent/COMBAT.md`**,
`fight.py` and `door.py`.

## Other tools in this repository

- `tools/uo-agent/`: the agent tools for sorting, mining, cartography, smithing and fighting (see its AGENTS.md).
- `tools/build/`: building, smoke testing and installing the client on the Mac.
- `tools/effects/`: the effect recorder's log decoder and a replay harness for the buff tracker.

## Building and installing

See **`tools/build/README.md`**: `build.sh NAME`, `smoke.sh NAME`, `install.sh NAME BACKUP_NAME`. The installed build
is the latest `cuo-agentN` in `~/claude/builds` (cuo-agent36, bridge 17, installed 2026-12-04); backups of every earlier install are in
`~/Games/backups/classicuo-1.1.0.347-*`.
