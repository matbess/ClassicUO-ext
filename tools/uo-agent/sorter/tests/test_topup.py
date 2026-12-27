"""The entrance reagent chest topped up, alone and in the same trip as a sort (the user, 2026-11-28: "If you want to
do 1 trip that tops up reagents and then sorts the remaining loot, you'd walk over to the reagents and top them up
and then walk directly to the loot and sort it (not walk back to the great hall)")."""
import unittest

import castle_plan
from sorter import items as I
from sorter import site as S
from sorter.tests import world
from sorter.tests.test_regressions import assert_done, trip_for
from sorter.trip import BACKUP, ENTRANCE, TOPUP

PLAN = castle_plan.plan()
MAIN = next(s for s, e in PLAN.items() if e['what'] == 'reagents' and e['side'] == 'east')
BY_NAME = {v: g for g, v in I.REAGENTS.items()}
# the entrance chest before the 2026-11-26 top-up, and the backup chest then (reagents-topup.json)
BEFORE = {'black pearl': 150, 'blood moss': 219, 'garlic': 137, 'ginseng': 197, 'mandrake root': 108,
          'nightshade': 189, "spider's silk": 160, 'sulfurous ash': 250}
BACKUP_HAS = {'black pearl': 1161, 'blood moss': 20, 'garlic': 996, 'ginseng': 1000, 'mandrake root': 1612,
              'nightshade': 1957, "spider's silk": 3220, 'sulfurous ash': 3147}


def counts(c, chest):
    out = {g: 0 for g in I.REAGENTS}
    stack = [chest]
    while stack:
        for i in c.children(stack.pop()):
            if i['graphic'] in I.REAGENTS:
                out[i['graphic']] += i['amount']
            elif i['graphic'] in ('0x0E75', '0x0E76'):
                stack.append(i['serial'])
    return out


def stocked(loot=False):
    c = world.build(loot=loot)
    for name, n in BEFORE.items():
        c.add({'graphic': BY_NAME[name], 'type': name, 'amount': n, 'weight': 0.1, 'stackable': True}, parent=ENTRANCE)
    # the main chest's blood moss as counted on 2026-11-28 (the fixture's last count had none)
    c.add({'graphic': BY_NAME['blood moss'], 'type': 'Blood Moss', 'amount': 351, 'weight': 0.1, 'stackable': True},
          parent=MAIN)
    bag = c.add({'graphic': '0x0E75', 'type': 'backpack', 'hue': 33, 'weight': 3}, parent=BACKUP)  # as on 11-22
    for name, n in BACKUP_HAS.items():
        c.add({'graphic': BY_NAME[name], 'type': name, 'amount': n, 'weight': 0.1, 'stackable': True}, parent=bag)
    return c


class TestTopUp(unittest.TestCase):
    def test_every_reagent_ends_at_250_from_the_backup_first_then_the_main_chest(self):
        c = stocked()
        main0, backup0 = counts(c, MAIN), counts(c, BACKUP)
        report = trip_for(c).run(sort=False, topup=True)
        now = counts(c, ENTRANCE)
        self.assertEqual(now, {g: max(TOPUP, BEFORE[n]) for g, n in I.REAGENTS.items()})
        backup, main = counts(c, BACKUP), counts(c, MAIN)
        moss = BY_NAME['blood moss']
        self.assertEqual(backup0[moss] - backup[moss], 20)          # all the backup had
        self.assertEqual(main0[moss] - main[moss], 250 - 219 - 20)  # the rest from the main chest
        for name in BEFORE:
            g = BY_NAME[name]
            if name != 'blood moss':
                self.assertEqual(backup0[g] - backup[g], max(0, TOPUP - BEFORE[name]), name)
                self.assertEqual(main0[g], main[g], name)
        # nothing left in his pack: what was over went back
        self.assertEqual([i for i in c.children(c.me['pack']) if i['graphic'] in I.REAGENTS], [])
        rows = {r['reagent']: r for r in report['reagent top-up']}
        self.assertEqual(rows['blood moss']['from main'], 11)
        self.assertEqual(rows['garlic']['backup left'], 996 - 113)
        assert_done(self, c, report)

    def test_a_top_up_and_a_sort_in_one_trip(self):
        both = stocked(loot=True)
        report = trip_for(both).run(sort=True, topup=True)
        assert_done(self, both, report)
        self.assertEqual(counts(both, ENTRANCE)[BY_NAME['garlic']], TOPUP)
        # never back to the great hall in the middle (with the table gate: the table opened once)
        hall = [k for k, e in enumerate(both.log) if e[1] == 'step' and e[2][:2] == S.PARK]
        if S.TABLE_GATE:
            self.assertTrue(hall and min(hall) > max(k for k, e in enumerate(both.log) if e[1] == 'house'))
            self.assertEqual([e[2] for e in both.events('house')], ['i wish to release this', 'i wish to lock this down'])
        else:
            dump = [k for k, e in enumerate(both.log) if e[1] == 'step' and e[2][:2] == S.DEPOT]
            self.assertTrue(hall and dump and min(hall) > max(dump), 'back to the great hall only at the end')
        # and less walking than the two done one after the other
        one, two = stocked(), world.build()
        trip_for(one).run(sort=False, topup=True)
        trip_for(two).run(sort=True)
        self.assertLess(len(both.events('step')), len(one.events('step')) + len(two.events('step')))
        self.assertLess(both.time, one.time + two.time)


if __name__ == '__main__':
    unittest.main()
