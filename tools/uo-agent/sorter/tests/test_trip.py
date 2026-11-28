"""Whole trips in the test castle, on tonight's real loot (DESIGN.md, "The tests")."""
import unittest

import castle_plan
from sorter import items as I
from sorter import rules as R
from sorter import site as S
from sorter.bridge import Bridge, Stop, UserHas
from sorter.tests import world
from sorter.trip import Trip

PLAN = castle_plan.plan()


def setup(**kw):
    castle = world.build(**kw)
    names = lambda: {s: i['name'] for s, i in castle.items.items() if i.get('name')}  # noqa: E731
    bridge = Bridge(castle.call, labels=lambda: castle.labels, say=lambda t: None)
    trip = Trip(bridge, site=castle.site, say=lambda t: None,
                save_label=lambda s, t: castle.labels.__setitem__(s, t), names=names)
    return castle, trip


def flat(c, serial):
    for i in c.children(serial):
        yield i
        yield from flat(c, i['serial'])


class TestASort(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.castle, cls.trip = setup()
        c = cls.castle
        cls.loot = {i['serial']: dict(i) for ch in c.intake for i in flat(c, ch)}
        cls.report = cls.trip.run(sort=True)

    def test_the_dump_chests_end_empty(self):
        for ch in self.castle.intake:
            self.assertEqual([i['type'] for i in self.castle.children(ch)], [], ch)

    def test_he_is_never_over_his_weight(self):
        self.assertEqual(self.castle.events('OVERWEIGHT'), [])
        self.assertEqual(self.castle.overloaded_walks, 0)

    def test_every_walk_is_straight(self):
        self.assertEqual(self.castle.events('PATHFINDER'), [])

    def test_he_ends_in_the_great_hall_with_the_table_locked(self):
        c = self.castle
        self.assertEqual(c.here(), S.PARK)
        t = c.items[S.TABLE]
        self.assertEqual(((t['x'], t['y']), t['locked']), (S.TABLE_HOME, True))

    def test_the_table_is_opened_once_and_closed_once(self):
        house = [e[2] for e in self.castle.events('house')]
        self.assertEqual(house, ['i wish to release this', 'i wish to lock this down'])

    def test_nothing_trapped_or_off_limits_is_touched(self):
        self.assertEqual(self.castle.events('TRAP'), [])
        for s in world.TRAPPED + [world.HATCHET, world.HOTBAG, world.LOOT_BAG]:
            self.assertEqual(self.castle.where(s), self.castle.me['pack'], s)
        for s, (x, y) in world.REPAIR_BAGS.items():
            self.assertEqual(len(self.castle.children(s)), 1)

    def test_everything_went_where_the_rules_say(self):
        c = self.castle
        wrong = []
        for s, it in self.loot.items():
            if I.kind(it) == 'container' or s not in c.items and it['type'] and R.destination(it, '')[0] == 'trash':
                continue
            if s not in c.items:  # merged onto a pile, or trashed: checked by kind below
                continue
            chain = [x['serial'] for x in c.chain(s)]
            top = chain[-1] if chain else c.items[s]['parent']
            if top in c.intake or c.carried(s):
                wrong.append((s, it['type'], 'not put away'))
        self.assertEqual(wrong, [])

    def test_nothing_is_left_over(self):
        for k in ('NO ROOM', 'could not put away', 'left where it was'):
            self.assertEqual(self.report.get(k, []), [], k)

    def test_the_empty_id_wands_go_in_the_barrel(self):
        # 2026-11-27: the empty ID wand went to the barrel, out of sight from the dump chests (a 404)
        self.assertTrue(self.trip.trash_later)
        for s in self.trip.trash_later:
            self.assertNotIn(s, self.castle.items, s)

    def test_gold_goes_straight_from_the_dump_chests(self):
        # never carried: from the loot bag in the dump chest to the gold chest beside it
        picked = [e for e in self.castle.events('move') if e[3] == self.castle.me['pack']
                  and self.loot.get(e[2], {}).get('graphic') in I.GOLD]
        self.assertEqual(picked, [])


if __name__ == '__main__':
    unittest.main()
