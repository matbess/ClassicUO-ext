// SPDX-License-Identifier: BSD-2-Clause

using ClassicUO.Game.Data;
using ClassicUO.Game.GameObjects;
using ClassicUO.Utility.Logging;
using System;
using System.Buffers.Binary;
using System.Collections.Concurrent;
using System.Collections.Generic;

namespace ClassicUO.Game.Managers
{
    // Bridge 19 (the user, 2026-12-23, after Burgers was robbed and then killed by a criminal troll at the Ocllo bank
    // with nobody calling the guards): "There should be a general over-arching rule that is always in effect: if someone
    // attacks or steals from you while you're inside town (within the protection of the guards) then you yell guards!"
    //
    // The town guard call is always on while the bridge runs: whatever the rules say, guard on or off, loop running or
    // not, taken over or not. It yells "Guards!" (the rules' guard "callGuards" words, if set):
    //   - the moment the character loses hits;
    //   - when the server says someone is attacking him, or that he noticed someone trying to steal from him;
    //   - when something in his backpack goes missing, or a stack in it gets smaller, that nothing he sent explains
    //     (a steal that worked says nothing: Ulani's took 35 black pearl from Burgers' pack without a word). What he
    //     handled himself is a double-click, pick-up, drop, equip or target on the item or on a bag it was in.
    // Rules "guardsOnHits": false leaves out the lost hits, only where they're training (Bananas, MAGERY.md).
    // Outside the guards' protection the words do nothing, so it doesn't try to tell town from country.
    internal sealed partial class AgentBridge
    {
        private const int TOUCH_WINDOW = 15000;  // milliseconds: a decrease of something the character touched this recently is his own
        private const int SPELL_WINDOW = 10000;  // milliseconds after casting: reagents used up (one of each)
        private const int BULK_WINDOW = 15000;   // milliseconds after a craft, a sale, a purchase or a trade: anything may change

        private int _townLastHits = -1;
        private DateTime _nextTownCheck;
        private Dictionary<uint, (int Amount, uint Parent)> _packAmounts; // what the backpack held at the last check, and in which container
        private readonly Dictionary<uint, DateTime> _touched = new Dictionary<uint, DateTime>(); // UTC
        private DateTime _lastSpellSent = DateTime.MinValue; // UTC
        private DateTime _lastBulkSent = DateTime.MinValue;  // UTC
        private readonly ConcurrentQueue<(uint Serial, int Kind)> _sentTouches = new ConcurrentQueue<(uint, int)>();
        private string _lastGuardsReason; // for /status: why and when the town guard call last yelled

        private const int TOUCH_ITEM = 0, TOUCH_SPELL = 1, TOUCH_BULK = 2;

        // any thread (the send path): what the client sent that may use up or move what the character carries, whoever
        // sent it (the bridge, the user, Razor)
        private void NoteSentForTownGuard(ReadOnlySpan<byte> d)
        {
            switch (d[0])
            {
                case 0x06 when d.Length >= 5: // double-click: a tool, a potion, bandages, food, a scroll
                case 0x07 when d.Length >= 5: // pick up
                case 0x08 when d.Length >= 5: // drop
                case 0x13 when d.Length >= 5: // equip
                    _sentTouches.Enqueue((BinaryPrimitives.ReadUInt32BigEndian(d.Slice(1)) & 0x7FFFFFFF, TOUCH_ITEM));

                    break;

                case 0x6C when d.Length >= 11: // a target: the ore aimed at the forge, an item for a tool
                    _sentTouches.Enqueue((BinaryPrimitives.ReadUInt32BigEndian(d.Slice(7)), TOUCH_ITEM));

                    break;

                case 0x12 when d.Length >= 4 && (d[3] == 0x56 || d[3] == 0x27):
                case 0xBF when d.Length >= 5 && BinaryPrimitives.ReadUInt16BigEndian(d.Slice(3)) == 0x1C:
                    _sentTouches.Enqueue((0, TOUCH_SPELL));

                    break;

                case 0xB1: // a gump button: crafting uses up ingots and the like
                case 0x7D: // a menu choice (the old menus)
                case 0x3B: // buying: gold
                case 0x9F: // selling
                case 0x6F: // a trade
                    _sentTouches.Enqueue((0, TOUCH_BULK));

                    break;
            }
        }

        private void ResetTownGuard()
        {
            _townLastHits = -1;
            _packAmounts = null;
            _touched.Clear();
            _lastSpellSent = DateTime.MinValue;
            _lastBulkSent = DateTime.MinValue;

            while (_sentTouches.TryDequeue(out _))
            {
            }
        }

        // game thread, every update while the bridge runs
        private void TownGuardTick()
        {
            DateTime now = DateTime.UtcNow;

            while (_sentTouches.TryDequeue(out (uint Serial, int Kind) t))
            {
                if (t.Kind == TOUCH_SPELL)
                {
                    _lastSpellSent = now;
                }
                else if (t.Kind == TOUCH_BULK)
                {
                    _lastBulkSent = now;
                }
                else
                {
                    _touched[t.Serial] = now;
                }
            }

            if (now < _nextTownCheck)
            {
                return;
            }

            _nextTownCheck = now.AddMilliseconds(GUARD_INTERVAL);
            PlayerMobile p = _world.Player;

            if (p == null || p.IsDead || _logoutRequest != null)
            {
                _townLastHits = -1;
                _packAmounts = null;

                return;
            }

            if (p.HitsMax > 0)
            {
                // not where the hits are training: Bananas under Icepick's spells ("guardsOnHits": false; MAGERY.md)
                if (_townLastHits >= 0 && p.Hits < _townLastHits && _rules?.GuardsOnHits != false)
                {
                    Rules rules = _rules;
                    Mobile near = rules == null ? null : NearestEnemy(rules, 18) ?? NearestStranger(rules, 12);
                    TownGuardYell($"hit points went down from {_townLastHits} to {p.Hits}{(near != null ? $", {Describe(near, near.Serial)} near" : "")}", now);
                }

                _townLastHits = p.Hits;
            }

            CheckPackForTheft(p, now);

            if (_touched.Count > 200)
            {
                var old = new List<uint>();

                foreach (KeyValuePair<uint, DateTime> kv in _touched)
                {
                    if ((now - kv.Value).TotalMilliseconds > TOUCH_WINDOW)
                    {
                        old.Add(kv.Key);
                    }
                }

                foreach (uint serial in old)
                {
                    _touched.Remove(serial);
                }
            }
        }

        private void CheckPackForTheft(PlayerMobile p, DateTime now)
        {
            Item pack = p.FindItemByLayer(Layer.Backpack);

            if (pack == null)
            {
                _packAmounts = null;

                return;
            }

            var amounts = new Dictionary<uint, (int Amount, uint Parent)>();
            AddPackAmounts(pack, amounts, 0);

            if (_packAmounts != null)
            {
                bool bulk = (now - _lastBulkSent).TotalMilliseconds < BULK_WINDOW;
                bool spell = (now - _lastSpellSent).TotalMilliseconds < SPELL_WINDOW;
                string missing = null;

                foreach (KeyValuePair<uint, (int Amount, uint Parent)> kv in _packAmounts)
                {
                    int left = amounts.TryGetValue(kv.Key, out (int Amount, uint Parent) now2) ? now2.Amount : 0;
                    int was = kv.Value.Amount;

                    if (left >= was || bulk)
                    {
                        continue;
                    }

                    // the item, or a bag it was in or is in now, was handled by the character: moving a bag of shovels
                    // out of the pack takes everything in it along (the sorting session, 2026-12-26)
                    if (HandledRecently(kv.Key, now))
                    {
                        continue;
                    }

                    // a spell uses up one of each of its reagents
                    if (spell && left == was - 1)
                    {
                        continue;
                    }

                    Item item = _world.Items.Get(kv.Key);
                    string name = item?.Name ?? (item != null ? item.ItemData.Name : null) ?? Hex(kv.Key);
                    missing = (missing == null ? "" : missing + ", ") + $"{was - left} {name}";
                }

                if (missing != null)
                {
                    Rules rules = _rules;
                    Mobile near = rules == null ? null : NearestStranger(rules, 3);
                    TownGuardYell($"gone from the backpack: {missing} (stolen?{(near != null ? $" {Describe(near, near.Serial)} {near.Distance} tiles away" : "")})", now);
                }
            }

            _packAmounts = amounts;
        }

        // the item itself, any container it was in at the last check, or any container it's in now, touched lately
        private bool HandledRecently(uint serial, DateTime now)
        {
            int depth = 0;

            for (uint s = serial; depth < 8; depth++)
            {
                if (TouchedRecently(s, now))
                {
                    return true;
                }

                if (_packAmounts == null || !_packAmounts.TryGetValue(s, out (int Amount, uint Parent) was))
                {
                    break;
                }

                s = was.Parent;
            }

            Item item = _world.Items.Get(serial);
            depth = 0;

            for (uint parent = item?.Container ?? 0; SerialHelper.IsValid(parent) && depth < 8; depth++)
            {
                if (TouchedRecently(parent, now))
                {
                    return true;
                }

                parent = _world.Get(parent) is Item container ? container.Container : 0;
            }

            return false;
        }

        private bool TouchedRecently(uint serial, DateTime now)
        {
            return _touched.TryGetValue(serial, out DateTime at) && (now - at).TotalMilliseconds < TOUCH_WINDOW;
        }

        private void AddPackAmounts(Item container, Dictionary<uint, (int Amount, uint Parent)> amounts, int depth)
        {
            if (depth > 6)
            {
                return;
            }

            for (LinkedObject i = container.Items; i != null; i = i.Next)
            {
                if (i is Item item && !item.IsDestroyed)
                {
                    amounts[item.Serial] = (Math.Max((int) item.Amount, 1), container.Serial);
                    AddPackAmounts(item, amounts, depth + 1);
                }
            }
        }

        // the server: "You see X attacking you!", "You notice X trying to steal from you." Either may come as a system
        // message or over the attacker's head (RunUO sends "attacking you" over the aggressor), so any speaker but
        // the character himself
        private void CheckTownGuardMessage(MessageEventArgs e)
        {
            PlayerMobile p = _world.Player;

            if (string.IsNullOrEmpty(e.Text) || p == null || p.IsDead || e.Parent == p || e.Type == MessageType.Label)
            {
                return;
            }

            string lower = e.Text.ToLowerInvariant();

            if (lower.Contains("attacking you") || lower.Contains("steal from you") || lower.Contains("stealing from you"))
            {
                TownGuardYell($"the server said \"{e.Text}\"", DateTime.UtcNow);
            }
        }

        private void TownGuardYell(string why, DateTime now)
        {
            string words = _rules?.Guard?.CallGuards;

            if (string.IsNullOrEmpty(words))
            {
                words = "Guards!";
            }

            if ((now - _lastGuardsCall).TotalMilliseconds < GUARDS_GAP)
            {
                Log.Warn($"Agent bridge town guard: {why} (yelled less than {GUARDS_GAP / 1000} s ago)");

                return;
            }

            _lastGuardsCall = now;
            _lastGuardsReason = $"{DateTime.Now:HH:mm:ss} {why}";
            Log.Warn($"Agent bridge town guard: {why}; yelling \"{words}\"");
            AddEvent("guards called", ("why", why), ("words", words));
            GameActions.Say(words); // ordinary speech, as a player calls them
        }
    }
}
