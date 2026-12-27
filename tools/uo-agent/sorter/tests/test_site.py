"""The castle map and the walking: routes, legs, standing spots (DESIGN.md, "Walking")."""
import unittest

import castle_plan
from sorter import site as S

SITE = S.Site()
PLAN = castle_plan.plan()


def node(p, f='g'):
    return (p[0], p[1], f)


def chest_spot(serial):
    e = PLAN[serial]
    return (e['x'], e['y'], e['z'])


def chests(what=None, side=None):
    return [s for s, e in PLAN.items() if (what is None or e['what'] == what) and (side is None or e['side'] == side)]


class TestMap(unittest.TestCase):
    def test_the_map_agrees_with_every_tile_really_walked(self):
        # the castle multi from the game's data against the 173 tiles the user and Clem stood on (2026-11-18/19).
        # The only differences: the stairs' top landings (no floor piece at z 26), the central doorway (walked
        # with the door open) and the table's spot (walked before the user put it there, 2026-11-20)
        known = {(921, 2322, 26), (922, 2322, 26), (928, 2332, 26), (928, 2333, 26), (935, 2341, 6), (943, 2323, 6)}
        for x, y, z in SITE.data['walked']:
            if z not in (6, 26) or (x, y, z) in known:
                continue
            f = S.floor_of(z)
            self.assertEqual(SITE.char(x, y, f), '.', (x, y, z))
            self.assertNotIn((x, y, f), SITE.blocking, (x, y, z))

    def test_the_doors_are_where_the_real_ones_are(self):
        self.assertEqual(SITE.char(935, 2341, 'g'), 'D')  # the central door
        self.assertEqual(SITE.char(935, 2351, 'g'), 'D')  # the front door
        self.assertEqual(SITE.char(934, 2325, 'g'), 'D')  # the north doors

    def test_every_chest_is_furniture_that_blocks_its_tile(self):
        for s, e in PLAN.items():
            self.assertIn((e['x'], e['y'], 'g'), SITE.blocking, s)

    def test_the_forge_corner(self):
        self.assertIn((948, 2323, 'g'), SITE.blocking)  # the anvil
        self.assertIn((948, 2324, 'g'), SITE.blocking)  # the barrel (moved by Icepick, 2026-12-05)
        self.assertTrue(SITE.free((949, 2323, 'g')))  # the pocket beside the barrel (where he got stuck)


class TestRoutes(unittest.TestCase):
    def assertLegsSound(self, legs, blocked=None):
        for leg in legs:
            self.assertLessEqual(len(leg.tiles) - 1, S.MAX_LEG, leg)
            a, b = leg.start, leg.end
            if leg.kind == 'ride':
                self.assertEqual(leg.tiles, S.line(a, b), f'{leg} is not straight')
                for t in leg.tiles:
                    self.assertTrue(SITE.free((t[0], t[1], leg.floor), blocked), f'{leg}: {t} is not free')
            else:
                self.assertEqual(S.cheb(a, b), 1, leg)
        for p, n in zip(legs, legs[1:]):
            self.assertEqual(p.end, n.start)

    def test_legs_are_straight_short_and_free(self):
        for a, b in [((933, 2336), (941, 2323)), ((944, 2323), (939, 2349)), ((939, 2349), (948, 2337)),
                     ((948, 2341), (946, 2324)), ((939, 2349), (949, 2323))]:
            legs = SITE.way(node(a), node(b))
            self.assertIsNotNone(legs, (a, b))
            self.assertLegsSound(legs)

    def test_the_gems_chest_to_the_east_wall_goes_straight_there(self):
        # 2026-11-27: from the gems chest he went round by the forge corner and stuck beside the trash barrel at
        # 949,2323, every time ("he opens the gem bag, then walks to the trash barrel on the other side")
        path = SITE.route(node(S.DEPOT), node((948, 2337)))
        self.assertTrue(all(p[1] >= 2337 for p in path), path)
        self.assertLessEqual(len(path) - 1, 18)

    def test_an_l_shaped_walk_is_two_legs_not_one_ride(self):
        # the ride's "no progress" check measures the distance to its last point: along the first arm of an L that
        # distance doesn't shrink, so one ride for both arms can stop after 6 s
        legs = SITE.way(node((948, 2349)), node((939, 2349)))
        self.assertEqual(len(legs), 2)  # 8 + 1: no leg longer than MAX_LEG
        legs = SITE.way(node((948, 2341)), node((944, 2349)))
        for leg in legs:  # every leg gets nearer its own end at every step
            d = [S.cheb(t, leg.end) for t in leg.tiles]
            self.assertEqual(d, sorted(d, reverse=True))

    def test_across_the_great_hall_never_takes_the_stairs(self):
        # 2026-11-21 16:10: a walk across the hall took him up above the grey chests at x 928
        path = SITE.route(node(S.PARK), node((935, 2340)))
        self.assertTrue(all(p[2] == 'g' for p in path), path)

    def test_the_stairs_are_taken_end_to_end(self):
        legs = SITE.way(node(S.PARK), node(S.TABLE_FRONT))
        stairs = [leg for leg in legs if leg.kind == 'stairs']
        self.assertEqual(len(stairs), 10)  # 5 steps up the great hall stairs, 5 down the west stairs
        self.assertEqual(stairs[0].start, (933, 2333))
        self.assertEqual(stairs[4].end, (928, 2332))
        self.assertEqual(stairs[5].start, (921, 2322))
        self.assertEqual(stairs[-1].end, (921, 2327))
        self.assertEqual(legs[-1].end, S.TABLE_FRONT)

    @unittest.skipUnless(S.TABLE_GATE, 'no table gate since 2026-12-26 (the user\'s new layout)')
    def test_behind_the_tables_only_with_the_table_aside(self):
        self.assertIsNone(SITE.route(node(S.TABLE_FRONT), node(S.TABLE_BEHIND)))
        aside = dict(SITE.blocking)
        del aside[node(S.TABLE_HOME)]
        aside[node(S.TABLE_ASIDE)] = S.TABLE
        path = SITE.route(node(S.TABLE_FRONT), node(S.TABLE_BEHIND), aside)
        self.assertEqual([p[:2] for p in path], [(941, 2323), (942, 2323), (943, 2323), (944, 2323)])


class TestStands(unittest.TestCase):
    def test_the_depot_reaches_the_dump_chests_and_the_vault_chests_beside_them(self):
        stand = node(S.DEPOT)
        for what in ('intake (east)', 'spare backpacks', 'yours: reagents and supplies', 'gems', 'house deeds',
                     'gold'):
            for s in chests(what):
                if PLAN[s]['side'] in ('vault', 'east') and PLAN[s]['x'] < 945:
                    self.assertTrue(SITE.reaches(stand, chest_spot(s)), (what, s, chest_spot(s)))

    def test_three_spots_reach_the_whole_east_wall(self):
        wall = [chest_spot(s) for s in chests(side='east') if PLAN[s]['x'] == 947]
        walkway = [(948, y, 'g') for y in range(2326, 2350)]
        cover = SITE.cover(wall, walkway)
        self.assertEqual(len(cover), 3, cover)
        self.assertTrue(all(st[0] == 948 for st, _ in cover), cover)

    def test_the_forge_chests_are_really_in_reach(self):
        # 2026-11-21 22:37: 945,2325 is 3 tiles from the smelting chest at 944,2322
        for s in chests(side='forge'):
            stands = SITE.stands_for(chest_spot(s))
            self.assertTrue(stands, s)
            for st in stands:
                self.assertLessEqual(S.cheb(st, chest_spot(s)), S.REACH)
        self.assertNotIn((945, 2325, 'g'), SITE.stands_for(chest_spot(chests('smelting 1')[0])))

    def test_the_barrel_is_reached_from_beside_it(self):
        stands = SITE.stands_for(S.BARREL_AT)
        self.assertTrue(stands)
        self.assertNotIn((948, 2323, 'g'), stands)  # the anvil


if __name__ == '__main__':
    unittest.main()
