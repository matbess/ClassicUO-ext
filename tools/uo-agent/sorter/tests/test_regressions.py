"""One test for each thing that went wrong in the game, set up the way it happened (DESIGN.md, "The tests")."""
import unittest

import castle_plan
from sorter import site as S
from sorter.bridge import Bridge, Stop, UserHas
from sorter.tests import world
from sorter.trip import Trip

PLAN = castle_plan.plan()
INTAKE = sorted(s for s, e in PLAN.items() if e['what'] == 'intake (east)')
MAIN_REAGENTS = next(s for s, e in PLAN.items() if e['what'] == 'reagents' and e['side'] == 'east')


def razor_for(castle):
    """The live check (castle_move.razor_opened) in the test castle: a double-click takeover is Razor's; resume."""
    def razor(serial):
        if (castle.taken_over or '').startswith('a double-click'):
            castle.post_resume()
            return True
        return False
    return razor


def trip_for(castle, state=None):
    names = lambda: {s: i['name'] for s, i in castle.items.items() if i.get('name')}  # noqa: E731
    bridge = Bridge(castle.call, labels=lambda: castle.labels, say=lambda t: None, razor=razor_for(castle))
    return Trip(bridge, site=castle.site, say=lambda t: None, names=names, state=state,
                save_label=lambda s, t: castle.labels.__setitem__(s, t))


def assert_tables(test, castle):
    """With the table gate (to 2026-12-26): the table back in its place, locked down. Without it (the user's new
    layout): no table touched, no house command said."""
    t = castle.items[S.TABLE]
    if S.TABLE_GATE:
        test.assertEqual(((t['x'], t['y']), t['locked']), (S.TABLE_HOME, True))
        return
    test.assertEqual(castle.events('house'), [])
    test.assertEqual([e for e in castle.events('move') if e[2] in (S.TABLE, S.TABLE_OTHER)], [])


def assert_done(test, castle, report):
    for ch in INTAKE:
        test.assertEqual(castle.children(ch), [], ch)
    test.assertEqual(castle.events('OVERWEIGHT'), [])
    test.assertEqual(castle.events('PATHFINDER'), [])
    test.assertEqual(castle.here(), S.PARK)
    assert_tables(test, castle)
    for k in ('NO ROOM', 'could not put away', 'left where it was', 'bags still holding things'):
        test.assertEqual(report.get(k, []), [], k)


class TestWeight(unittest.TestCase):
    def test_a_bag_that_fits_is_carried_whole(self):
        # 2026-11-27: a 30-stone margin left the user's 277-295 stone bags behind ("each of those loot bags I had in
        # clems inventory just fine"): with 327 stones free, a 293-stone bag goes in one move
        c = world.build(loot=False)
        bag = c.add({'graphic': '0x0E75', 'type': 'backpack', 'weight': 3}, parent=INTAKE[0])
        for _ in range(29):
            c.add({'graphic': '0x1415', 'type': 'platemail', 'weight': 10, 'name': 'platemail'}, parent=bag)
        self.assertGreaterEqual(c.me['weightMax'] - c.weight(), 293 + 1)
        report = trip_for(c).run(sort=True)
        into_pack = [e for e in c.events('move') if e[3] == c.me['pack']]
        self.assertIn(bag, [e[2] for e in into_pack])
        self.assertEqual([e for e in into_pack if c.items.get(e[2], {}).get('type') == 'platemail'], [])
        assert_done(self, c, report)

    def test_loose_reagents_never_take_him_over(self):
        # 2026-11-26: 1,030 loose reagents from the dump chests took him to 415/390 and nothing could be picked up
        c = world.build(loot=False)
        for gr, n in (('0x0F88', 1620), ('0x0F86', 1000), ('0x0F84', 900), ('0x0F85', 800)):
            c.add({'graphic': gr, 'type': 'reagent', 'amount': n, 'weight': 0.1, 'stackable': True}, parent=INTAKE[1])
        before = {i['graphic']: i['amount'] for i in c.children(MAIN_REAGENTS)}
        report = trip_for(c).run(sort=True)
        after = {i['graphic']: i['amount'] for i in c.children(MAIN_REAGENTS)}
        self.assertEqual(after['0x0F88'] - before['0x0F88'], 1620)
        self.assertEqual(after['0x0F85'] - before['0x0F85'], 800)
        assert_done(self, c, report)


class TestWhatHisClientKnows(unittest.TestCase):
    def test_a_bag_in_his_pack_forgotten_is_opened_again(self):
        # 2026-11-27 01:08: after a round of the east wall his client had forgotten what a loot bag in his pack held
        # (a 404 on the hat to cut)
        dry = world.build()
        trip_for(dry).run(sort=True)
        k = next(e for e in dry.log if e[1] == 'request' and e[3] == '/move' and e[4].get('to') == dry.me['pack']
                 and dry.items.get(e[4]['serial'], {}).get('graphic') == '0x0E75')
        bag = k[4]['serial']
        n = sum(1 for e in dry.log[:dry.log.index(k)] if e[1] == 'request' and e[2] == 'POST') + 3
        c = world.build()
        c.faults.append((n, 'forget', bag))
        report = trip_for(c).run(sort=True)
        self.assertIn(('forgot', bag), [e[1:3] for e in c.log])
        assert_done(self, c, report)


class TestStopping(unittest.TestCase):
    def test_after_a_takeover_running_it_again_finishes_the_job(self):
        c = world.build()
        state = {}
        c.faults.append((150, 'takeover', 'a step at 01:10:39'))
        with self.assertRaises(UserHas):
            trip_for(c, state).run(sort=True)
        steps = len(c.events('step'))
        self.assertEqual(c.taken_over, 'a step at 01:10:39')  # never resumed over the user
        c.taken_over = None  # the user hands him back
        report = trip_for(c, state).run(sort=True)
        self.assertGreater(len(c.events('step')), steps)
        assert_done(self, c, report)

    @unittest.skipUnless(S.TABLE_GATE, 'no table gate since 2026-12-26 (the user\'s new layout)')
    def test_any_other_stop_still_locks_the_table_on_the_way_out(self):
        # the user, 2026-11-20: "LOCK THE TABLE DOWN RIGHT WHEN YOU LEAVE": doors and the table always end locked
        c = world.build()
        c.people |= {(948, 2340), (949, 2340)}  # someone standing across the east walkway: no way to the dump chests
        trip = trip_for(c)
        with self.assertRaises(Stop):
            trip.run(sort=True)
        self.assertTrue(trip.report['STOPPED'])
        t = c.items[S.TABLE]
        self.assertEqual(((t['x'], t['y']), t['locked']), (S.TABLE_HOME, True))
        self.assertEqual(c.here(), S.PARK)

    def test_a_quiet_server_stops_everything_where_it_is(self):
        # 2026-11-27 01:10: the server went quiet (423); the rule: stop and tell the user, resume only when they say
        c = world.build()
        c.faults.append((120, 'quiet', 'no answer after dropping 0x40954627'))
        with self.assertRaises(Stop) as e:
            trip_for(c).run(sort=True)
        self.assertIn('no answer', str(e.exception))
        sent = c.actions
        self.assertTrue(c.halted)  # nothing resumed it
        self.assertEqual(len([x for x in c.log if x[1] == 'step' and x[0] > c.time]), 0)

    def test_the_barrel_emptying_itself_is_carried_on_from(self):
        c = world.build()
        c.barrel_count = 47
        report = trip_for(c).run(sort=True)
        self.assertGreaterEqual(c.barrel_count, 50)
        assert_done(self, c, report)


class TestKeepRules(unittest.TestCase):
    def test_a_gm_piece_fills_the_first_set_missing_it(self):
        c = world.build(loot=False)
        gm = next(s for s, e in PLAN.items() if e['what'] == 'GM armour sets')
        sets = sorted((i for i in c.children(gm) if c.labels.get(i['serial'], '').startswith('bag: GM set ')),
                      key=lambda i: c.labels[i['serial']])
        self.assertTrue(sets)
        bag = c.add({'graphic': '0x0E75', 'type': 'backpack', 'weight': 3}, parent=INTAKE[0])
        piece = c.add({'graphic': '0x1413', 'type': 'platemail gorget', 'weight': 2,
                       'name': 'an exceptional platemail gorget crafted by Icepick'}, parent=bag)
        report = trip_for(c).run(sort=True)
        holder = c.where(piece)
        self.assertTrue(c.labels.get(holder, '').startswith('bag: GM set '), (holder, report.get('tell the user')))
        assert_done(self, c, report)


class TestWhereHeStarts(unittest.TestCase):
    @unittest.skipUnless(S.TABLE_GATE, 'no table gate since 2026-12-26 (the user\'s new layout)')
    def test_behind_the_table_with_it_locked_in_its_place(self):
        # 2026-12-05: another job left Clem at the dump chests, behind the table, and locked the table at home: he
        # goes out by moving it aside from behind, and locks it back as he passes
        c = world.build()
        c.me.update(x=S.DEPOT[0], y=S.DEPOT[1], z=6)
        report = trip_for(c).run(sort=True)
        self.assertEqual([e[2] for e in c.events('house')], ['i wish to release this', 'i wish to lock this down'])
        assert_done(self, c, report)

    def test_the_scissors_in_his_pack_are_used_and_stay_there(self):
        # 2026-12-05: the scissors were in his pack, none in the tools chest
        c = world.build()
        c.items[world.SCISSORS]['parent'] = c.me['pack']
        c._kids_key = None
        report = trip_for(c).run(sort=True)
        self.assertEqual(c.where(world.SCISSORS), c.me['pack'])
        self.assertNotIn('no scissors in the tools chest: the cloth and leather wait', report.get('tell the user', []))
        assert_done(self, c, report)

    def test_his_own_things_are_never_sorted_even_when_counted_as_loot(self):
        # 2026-12-06 run 8: a spellbook in his pack was in the state's 'carried' and went into the spellbooks bag;
        # the user, 2026-12-07: remember the IDs of his spellbook, hatchet, scissors, dagger, instrument, boots
        c = world.build()
        own = list(world.OWN) + [world.HATCHET, world.HOTBAG] + world.TRAPPED
        report = trip_for(c, state={'carried': list(own), 'empties': []}).run(sort=True)
        for s in own:
            self.assertEqual(c.where(s), c.me['pack'], s)
        assert_done(self, c, report)


class TestStacking(unittest.TestCase):
    def test_a_scroll_into_his_pack_beside_a_pile_of_its_kind(self):
        # 2026-12-06 17:21 and 17:28: Ginseng and a Weaken Scroll into his pack, where a pile of each lay already; the
        # server stacked them and the bridge stopped with no answer
        c = world.build()
        for gr, t in (('0x1F34', 'Weaken Scroll'), ('0x1F31', 'Heal Scroll'), ('0x0F85', 'Ginseng'),
                      ('0x1F4A', 'Lightning Scroll'), ('0x0F7A', 'Black Pearl')):
            c.add({'graphic': gr, 'type': t, 'amount': 1, 'weight': 0.1, 'stackable': True}, parent=c.me['pack'])
            c.add({'graphic': gr, 'type': t, 'amount': 3, 'weight': 0.1, 'stackable': True}, parent=INTAKE[0])
        report = trip_for(c).run(sort=True)
        assert_done(self, c, report)


GEMS_CHEST = next(s for s, e in PLAN.items() if e['what'] == 'gems')


def gems_loot(c):
    """Gems of every kind in a dump chest: stacks and singles, two singles of a kind among them."""
    from sorter import items as I
    for k, gr in enumerate(I.GEMS):
        c.add({'graphic': gr, 'type': 'gem', 'amount': 1 + k % 3, 'weight': 0.1, 'stackable': True}, parent=INTAKE[0])
        c.add({'graphic': gr, 'type': 'gem', 'amount': 1, 'weight': 0.1, 'stackable': True}, parent=INTAKE[1])


def assert_one_gems_bag(test, c, markers):
    """One bag in the gems chest holding every gem, one pile a kind; loose in the chest only the markers."""
    from sorter import items as I
    kids = c.children(GEMS_CHEST)
    bags = [i for i in kids if i['container']]
    test.assertEqual(len(bags), 1, [c.labels.get(b['serial']) for b in bags])
    loose = [i for i in kids if not i['container']]
    test.assertEqual(len(loose), markers, loose)
    test.assertTrue(all(i['amount'] == 1 for i in loose), loose)
    piles = [i['graphic'] for i in c.children(bags[0]['serial'])]
    test.assertEqual(sorted(piles), sorted(set(piles)), 'one pile of each kind of gem')
    test.assertTrue(set(I.GEMS) <= set(piles))


class TestGems(unittest.TestCase):
    # the user, 2026-12-07: "There should be a single bag with gems in it and a single marker gem to show what's in
    # it" ... "1 bag for ALL gems"
    def test_every_gem_goes_in_the_one_gems_bag(self):
        c = world.build(loot=False)
        markers = len([i for i in c.children(GEMS_CHEST) if not i['container']])
        gems_loot(c)
        report = trip_for(c).run(sort=True)
        assert_done(self, c, report)
        assert_one_gems_bag(self, c, markers)

    def test_no_second_bag_when_the_chest_is_slow_to_show_its_bags(self):
        # 2026-12-06 17:05: a second "gems" bag was made beside the first
        c = world.build(loot=False)
        markers = len([i for i in c.children(GEMS_CHEST) if not i['container']])
        c.slow_open.add(GEMS_CHEST)
        gems_loot(c)
        report = trip_for(c).run(sort=True)
        assert_done(self, c, report)
        assert_one_gems_bag(self, c, markers)

    def test_a_new_gems_bag_gets_a_single_gem_as_its_marker(self):
        c = world.build(loot=False)
        for i in list(c.children(GEMS_CHEST)):  # an empty gems chest
            for j in [i] + list(c.children(i['serial'])):
                c.items.pop(j['serial'], None)
        c._kids_key = None
        gems_loot(c)
        report = trip_for(c).run(sort=True)
        assert_done(self, c, report)
        assert_one_gems_bag(self, c, 1)


class TestRazor(unittest.TestCase):
    def test_a_bag_opened_by_razor_as_it_lands_is_not_dropped_again(self):
        # 2026-12-06 17:21: Razor opened each backpack as it landed in his pack, before the move had its answer; the
        # move was sent again, the server said nothing to the second drop, and the trip stopped as if it went quiet
        c = world.build()
        c.razor_autosearch = True
        report = trip_for(c).run(sort=True)
        assert_done(self, c, report)

    def test_a_second_run_uses_the_empty_backpacks_already_in_his_pack(self):
        # 2026-12-06: each run after a stop took more spare backpacks, and the ones from before stayed in his pack
        c = world.build()
        state = {}
        c.faults.append((200, 'quiet', 'no answer after dropping 0x40765064'))
        with self.assertRaises(Stop):
            trip_for(c, state).run(sort=True)
        c.halted = None
        report = trip_for(c, state).run(sort=True)
        assert_done(self, c, report)
        empty = [i for i in c.children(c.me['pack']) if i['graphic'] in ('0x0E75', '0x09B2') and not c.children(i['serial'])
                 and i['serial'] != world.LOOT_BAG]
        self.assertEqual(empty, [])


class TestTheUsersLootBag(unittest.TestCase):
    def test_sorted_in_his_pack_and_left_there(self):
        # the user, 2026-11-24: "that's my loot bag, leave it alone ... once I fill it up with loot ill have you
        # sort the loot"
        c = world.build(loot=False, loot_bag_contents=[
            {'graphic': '0x0EED', 'type': 'gold coin', 'amount': 3000},
            {'graphic': '0x0F26', 'type': 'diamonds', 'amount': 4},
            {'graphic': '0x1F4A', 'type': 'Lightning Scroll', 'amount': 3}])
        report = trip_for(c).run(sort=True)
        self.assertEqual(c.where(world.LOOT_BAG), c.me['pack'])
        self.assertEqual(c.children(world.LOOT_BAG), [])
        assert_done(self, c, report)


if __name__ == '__main__':
    unittest.main()
