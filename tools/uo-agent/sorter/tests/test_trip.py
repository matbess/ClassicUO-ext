"""Whole trips in the test castle, on tonight's real loot (DESIGN.md, "The tests")."""
import unittest

import castle_plan
import castle_site
from sorter import items as I
from sorter import rules as R
from sorter import site as S
from sorter.bridge import Bridge, Stop, UserHas
from sorter.tests import world
from sorter.trip import Trip
from sorter.tests.test_regressions import assert_tables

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
        assert_tables(self, c)

    @unittest.skipUnless(S.TABLE_GATE, 'no table gate since 2026-12-26 (the user\'s new layout)')
    def test_the_table_is_opened_once_and_closed_once(self):
        house = [e[2] for e in self.castle.events('house')]
        self.assertEqual(house, ['i wish to release this', 'i wish to lock this down'])

    def test_nothing_trapped_or_off_limits_is_touched(self):
        self.assertEqual(self.castle.events('TRAP'), [])
        for s in world.TRAPPED + [world.HATCHET, world.HOTBAG, world.LOOT_BAG] + list(world.OWN):
            self.assertEqual(self.castle.where(s), self.castle.me['pack'], s)
        for s, (x, y) in world.REPAIR_BAGS.items():
            self.assertEqual(len(self.castle.children(s)), 1)

    def test_everything_went_where_the_rules_say(self):
        c = self.castle
        wrong = []
        for s, it in self.loot.items():
            name = (c.items.get(s) or {}).get('name') or it.get('true_name') or it.get('name') or ''
            d = R.destination(it, name)
            if s not in c.items:  # trashed, cut, or merged onto a pile
                if d[0] not in ('trash', 'cut', 'pile', 'bag', 'limit', 'smelt') or \
                        d[0] in ('bag', 'limit') and not it.get('stackable') and d[1:2] != ('gems',) and \
                        I.kind(it) != 'scroll' and d[0] != 'limit':
                    wrong.append((name or it['type'], d, 'gone'))
                continue
            chain = [x['serial'] for x in c.chain(s)]
            top = chain[-1] if chain else c.items[s]['parent']
            kind = {'bag': lambda: d[2], 'chest': lambda: d[1], 'pile': lambda: d[1], 'potion': lambda: d[1],
                    'smelt': lambda: 'smelting', 'spares': lambda: 'supplies', 'backpacks': lambda: 'new backpacks',
                    'limit': lambda: d[3]}.get(d[0], lambda: None)()
            ok = kind and top in castle_site.targets(kind, 'east') or d[0] == 'trash' and top == S.BARREL
            if d[0] == 'limit':
                ok = ok or top in castle_site.targets('smelting', 'east')
            if d[0] == 'cut':  # what the scissors can't cut (a robe, a wizard's hat: 2026-12-06) is trash (2026-12-07)
                ok = ok or top == S.BARREL
            if d[0] == 'backpacks' and s == world.LOOT_BAG:
                ok = c.carried(s)
            if not ok:
                wrong.append((name or it['type'], d, PLAN.get(top, {}).get('what', top)))
        self.assertEqual(wrong, [])

    def test_nothing_is_left_over(self):
        for k in ('NO ROOM', 'could not put away', 'left where it was'):
            self.assertEqual(self.report.get(k, []), [], k)

    def test_the_empty_id_wands_go_in_the_barrel(self):
        # 2026-11-27: the empty ID wand went to the barrel, out of sight from the dump chests (a 404)
        self.assertTrue(self.trip.trash_later)
        for s in self.trip.trash_later:  # in the barrel (gone after three minutes), or gone with its 50th item
            self.assertIn(self.castle.where(s) if s in self.castle.items else S.BARREL, (S.BARREL,), s)

    def test_the_id_wands_are_put_away_at_the_end(self):
        # the user, 2026-12-07: "the sorting is supposed to put the ID wand away at the end"
        c = self.castle
        self.assertIsNone(c.me['hands'])
        wands = [s for s, i in c.items.items() if 'identification' in (i.get('name') or '') and c.carried(s)]
        self.assertEqual(wands, [])
        if world.WAND in c.items and c.items[world.WAND].get('charges'):
            self.assertEqual(c.where(world.WAND), world.SPARES)

    def test_gold_goes_straight_from_the_dump_chests(self):
        # never carried: from the loot bag in the dump chest to the gold chest beside it
        picked = [e for e in self.castle.events('move') if e[3] == self.castle.me['pack']
                  and self.loot.get(e[2], {}).get('graphic') in I.GOLD]
        self.assertEqual(picked, [])


if __name__ == '__main__':
    unittest.main()
