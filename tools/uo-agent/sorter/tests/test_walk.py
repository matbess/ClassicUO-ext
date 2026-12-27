"""Walking in the test castle: in past the table, along the line, out again (DESIGN.md, "Walking")."""
import unittest

from sorter import site as S
from sorter.bridge import Bridge, Stop, UserHas
from sorter.tests import world
from sorter.walker import Walker


def setup(**kw):
    castle = world.build(**kw)
    bridge = Bridge(castle.call, labels=castle.labels, say=lambda t: None)
    return castle, bridge, Walker(bridge, castle.site, say=lambda t: None)


class TestWalking(unittest.TestCase):
    @unittest.skipUnless(S.TABLE_GATE, 'no table gate since 2026-12-26 (the user\'s new layout)')
    def test_in_and_out_past_the_table(self):
        castle, bridge, w = setup(loot=False)
        w.enter()
        self.assertTrue(w.is_behind())
        self.assertEqual(castle.items[S.TABLE]['x'], S.TABLE_ASIDE[0])
        w.go(S.DEPOT)
        self.assertEqual(castle.here(), S.DEPOT)
        w.leave()
        self.assertEqual(castle.here(), S.PARK)
        t = castle.items[S.TABLE]
        self.assertEqual(((t['x'], t['y']), t['locked']), (S.TABLE_HOME, True))
        self.assertTrue(castle.items[S.TABLE_OTHER]['locked'])
        self.assertEqual(castle.events('PATHFINDER'), [], 'every hop should be a straight line he can walk')
        # 2026-12-06: a ride through the gap past the tables went nowhere, 60 times over: a step at a time there
        self.assertEqual(castle.events('TABLE GAP'), [])

    def test_no_table_to_move_with_the_new_layout(self):
        # the user, 2026-12-26: the tables stand in a row along the north wall, the way to the forge is open: "yes
        # that's my new layout, update the scripts". In along the corridor past 943,2323, out again, no table touched
        if S.TABLE_GATE:
            self.skipTest('the table gate is on')
        castle, bridge, w = setup(loot=False)
        w.enter()
        w.go(S.TABLE_BEHIND)
        w.go(S.DEPOT)
        w.leave()
        self.assertEqual(castle.here(), S.PARK)
        self.assertEqual(castle.events('house'), [])
        self.assertEqual([e for e in castle.events('move') if e[2] in (S.TABLE, S.TABLE_OTHER)], [])
        self.assertEqual(castle.events('PATHFINDER'), [])

    def test_up_the_west_stairs_and_off_them(self):
        # 2026-12-07 12:26: at the top of the west stairs a ride east took him back down beside the top step,
        # three times over ("keeps coming back to 921,2323"); off the stairs' ends he steps
        castle, bridge, w = setup(loot=False)
        w.go((925, 2327, 'g'))
        w.go(S.PARK)
        self.assertEqual(castle.here(), S.PARK)
        self.assertEqual(castle.events('STAIRS RIDE'), [])

    def test_a_walk_is_one_request_on_bridge_18(self):
        # the user, 2026-12-07: "Why does it walk so ridiculously slow and jerky? ... play it back exactly": the
        # route from the great hall to the foot of the west stairs, up and down both stairs, in one /steps
        castle, bridge, w = setup(loot=False)
        n = len(castle.log)
        w.go((925, 2327, 'g'))
        reqs = [e[3] for e in castle.log[n:] if e[1] == 'request' and e[2] == 'POST']
        self.assertEqual(reqs, ['/steps'])
        self.assertEqual(castle.here(), (925, 2327))

    def test_an_older_bridge_still_walks_in_legs(self):
        castle, bridge, w = setup(loot=False)
        castle.version = 17
        w.enter()
        w.go(S.DEPOT)
        w.leave()
        self.assertEqual(castle.here(), S.PARK)
        self.assertEqual(castle.events('steps'), [])
        self.assertTrue(castle.events('travel'))

    @unittest.skipUnless(S.TABLE_GATE, 'no table gate since 2026-12-26 (the user\'s new layout)')
    def test_the_table_is_locked_from_in_front_as_he_passes(self):
        # the user, 2026-11-20: "LOCK THE TABLE DOWN RIGHT WHEN YOU LEAVE. Don't go to the great hall and then back"
        castle, bridge, w = setup(loot=False)
        w.enter()
        w.go(S.DEPOT)
        w.leave()
        steps = [e[2][:2] for e in castle.log if e[1] in ('step', 'house')]
        house = [k for k, e in enumerate(castle.log) if e[1] == 'house' and e[2] == 'i wish to lock this down'][0]
        where = [e[2][:2] for e in castle.log[:house] if e[1] == 'step'][-1]
        self.assertEqual(where, S.TABLE_FRONT)
        hall = [k for k, e in enumerate(castle.log) if e[1] == 'step' and e[2][:2] == S.PARK]
        self.assertTrue(all(k > house for k in hall))

    def test_the_gems_chest_to_the_east_wall_goes_straight_there(self):
        # 2026-11-27: every walk from the gems chest to the east wall went round by the barrel at 949,2323
        castle, bridge, w = setup(loot=False)
        w.enter()
        w.go(S.DEPOT)
        n = len(castle.log)
        w.go((948, 2337))
        steps = [e[2] for e in castle.log[n:] if e[1] == 'step']
        self.assertTrue(all(s[1] >= 2337 for s in steps), steps)
        self.assertLessEqual(len(steps), 18)
        self.assertEqual(castle.events('PATHFINDER'), [])

    def test_someone_on_the_last_tile(self):
        castle, bridge, w = setup(loot=False)
        w.enter()
        w.go(S.DEPOT)
        castle.people.add((948, 2337))
        w.go((948, 2337))
        self.assertEqual(S.cheb(castle.here(), (948, 2337)), 1)

    def test_a_takeover_stops_at_once(self):
        castle, bridge, w = setup(loot=False)
        castle.faults.append((castle.actions + 2, 'takeover', 'a step at 12:00:00'))
        with self.assertRaises(UserHas):
            w.enter()
            w.go(S.TABLE_BEHIND)
            w.go(S.DEPOT)
        steps = len(castle.events('step'))
        with self.assertRaises(UserHas):
            w.go((935, 2338))
        self.assertEqual(len(castle.events('step')), steps)  # not a step more
        self.assertEqual(castle.taken_over, 'a step at 12:00:00')  # never resumed over the user

    def test_a_quiet_server_stops_it(self):
        castle, bridge, w = setup(loot=False)
        castle.faults.append((castle.actions + 2, 'quiet', 'no answer when opening'))
        with self.assertRaises(Stop) as e:
            w.enter()
            w.go(S.TABLE_BEHIND)
            w.go(S.DEPOT)
        self.assertIn('no answer', str(e.exception))
        self.assertTrue(castle.halted)

    def test_a_world_save_is_waited_out(self):
        castle, bridge, w = setup(loot=False)
        bridge.sleep = lambda s: castle.say('World save complete.')
        castle.faults.append((castle.actions + 2, 'save', None))
        w.enter()
        self.assertTrue(w.is_behind())


if __name__ == '__main__':
    unittest.main()
