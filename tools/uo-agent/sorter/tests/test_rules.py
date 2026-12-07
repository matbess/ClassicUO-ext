"""Where things go: the keep rules give the same answers version 1 gave tonight, and the castle's homes."""
import json
import os
import unittest

import castle_plan
from sorter import rules as R

HERE = os.path.dirname(os.path.realpath(__file__))
WORK = os.path.expanduser('~/claude/uo-agent-work')
PLAN = castle_plan.plan()
LOOT = json.load(open(os.path.join(HERE, 'fixtures', 'loot-2026-11-27.json')))


def flat(items):
    for i in items:
        yield i
        yield from flat(i.get('items', []))


def item(t, graphic='0x1400', **kw):
    return dict({'type': t, 'graphic': graphic}, **kw)


class TestTheKeepRules(unittest.TestCase):
    def test_tonights_items_go_where_version_1_sent_them(self):
        # every decision batches 34-43 made (spec.json), against the new rules on the same items and names
        seen = 0
        for b in LOOT:
            path = os.path.join(WORK, f"batch{b['batch']}", 'spec.json')
            if not os.path.exists(path):
                continue
            spec = json.load(open(path))
            old = {}
            for k in ('trash', 'smelt', 'cut'):
                old.update({s: (k,) for s in spec[k]})
            for s, what in spec['place_in']:
                old[s] = ('chest', what)
            for chest, s, kind in spec['new_slots']:
                old[s] = ('bag', kind, PLAN[chest]['what'])
            for i in flat(b['items']):
                if i['serial'] in old:
                    d = R.destination(i, i.get('true_name') or i.get('name') or '')
                    want = old[i['serial']]
                    if d[0] == 'limit':  # version 1 had 2 of that type already: the scrap
                        self.assertIn(want, [(d[4],), ('bag', d[2], d[3])], i)
                    elif want[0] == 'bag':
                        self.assertEqual((d[0], d[1]), want[:2], i)
                    else:
                        self.assertEqual(d, want, (i.get('true_name') or i.get('name'), i['type']))
                    seen += 1
        self.assertGreaterEqual(seen, 20)

    def test_the_users_decisions(self):
        cases = [
            (item('wand', '0x0DF2'), 'a wand of harming (12 charges)', ('trash',)),
            (item('wand', '0x0DF2'), 'a wand of fireball (12 charges)', ('bag', 'attack wands', 'attack wands')),
            (item('wand', '0x0DF2'), 'a wand of greater healing (5 charges)', ('bag', 'healing wands', 'healing wands')),
            (item('wand', '0x0DF2'), 'a wand of identification (20 charges)', ('spares',)),
            (item('earrings', '0x1087'), 'earrings of strength', ('trash',)),
            # gear the user doesn't mind losing, 2 of a type; an orc helm can't be smelted, so past 2 it's trash
            (item('orc helm', '0x1F0B'), 'an orc helm of guarding',
             ('limit', ('guarding', 'plate', 'helm'), 'helms', 'helms', 'trash')),
            (item('war fork', '0x1405'), 'a surpassingly accurate war fork of might', ('smelt',)),
            (item('halberd', '0x143E'), 'a halberd of ruin', ('smelt',)),
            (item('viking sword', '0x13B9'), 'a viking sword of vanquishing', ('bag', 'swords', 'best weapons')),
            (item('quarter staff', '0x0E89'), 'a quarter staff of might', ('trash',)),    # wood
            (item('robe', '0x1F03'), 'a robe', ('cut',)),
            (item('wide-brim hat', '0x1714'), 'a wide-brim hat of clumsiness', ('cut',)),
            (item('cuts of raw ribs', '0x09F1', amount=19), '19 cut of raw ribs', ('chest', 'cooking')),
            (item('shovel', '0x0F39'), 'a shovel', ('tools room', 'shovels')),
            (item('hatchet', '0x0F43'), 'a hatchet', ('tools room', 'axes')),
            (item('double axe', '0x0F4B'), 'a double axe of ruin', ('tools room', 'axes')),
            (item('platemail gorget', '0x1413'), 'an exceptional platemail gorget crafted by Icepick', ('sets',)),
            (item('broadsword', '0x0F5E'), 'an exceptional broadsword crafted by Icepick', ('bag', 'exceptional swords', 'swords')),
            (item('crystal ball', '0x0E2E'), 'a crystal ball', ('chest', 'miscellaneous')),
            (item('deed', '0x14F0'), 'a deed to a small stone tower', ('chest', 'house deeds')),
            (item('torch', '0x0F64'), 'a torch', ('trash',)),
        ]
        for it, name, want in cases:
            self.assertEqual(R.destination(it, name), want, name)

    def test_unidentified_and_unknown_go_to_the_user(self):
        self.assertEqual(R.destination(item('longsword', '0x0F61'), 'a magic longsword'),
                         ('chest', 'needs your decision'))
        self.assertEqual(R.destination(item('fishing pole', '0x0DC0'), 'a fishing pole'),
                         ('chest', 'needs your decision'))

    def test_plain_armour_two_of_each(self):
        d = R.destination(item('platemail gloves', '0x1414'), 'platemail gloves of defense')
        self.assertEqual(d[0], 'limit')
        self.assertEqual(d[1], ('defense', 'plate', 'gloves'))
        self.assertEqual(d[4], 'smelt')

    def test_spellbooks_go_in_their_bag_in_the_scrolls_chest(self):
        # the user, 2026-12-05: "yes, add the spellbooks bag"
        self.assertEqual(R.destination({'graphic': '0x0EFA', 'type': 'spellbook', 'weight': 3}, 'a spellbook'),
                         ('bag', 'spellbooks', 'scrolls, circles 1-4'))

    def test_a_runebook_is_not_a_spellbook(self):
        # 2026-12-06: the runebook in Clem's pack went into the spellbooks bag
        self.assertEqual(R.destination({'graphic': '0x0EFA', 'type': 'spellbook', 'hue': 1121, 'weight': 3}, 'runebook'),
                         ('chest', 'needs your decision'))

    def test_the_stackables(self):
        cases = [
            (item('Energy Bolt Scroll', '0x1F56'), ('bag', 'circle 6 scrolls', 'scrolls, circles 5-8')),
            (item('Lightning Scroll', '0x1F4A'), ('bag', 'circle 4 scrolls', 'scrolls, circles 1-4')),
            (item('Flamestrike Scroll', '0x1F5F'), ('bag', 'circle 7 scrolls', 'scrolls, circles 5-8')),
            (item('Nightshade', '0x0F88', amount=3), ('pile', 'reagents')),
            (item('diamonds', '0x0F26', amount=2), ('bag', 'gems', 'gems')),
            (item('gold coin', '0x0EED', amount=10508), ('pile', 'gold')),
            (item('yellow potion', '0x0F0C'), ('potion', 'heal potions')),
            (item('black potion', '0x0F06'), ('trash',)),
            (item('cut cloth', '0x1766', amount=10), ('pile', 'cloth & leather')),
            (item('empty bottles', '0x0F0E', amount=3), ('pile', 'supplies')),
            (item('hides', '0x1078', amount=5), ('cut',)),
            (item('logs', '0x1BDD', amount=20), ('pile', 'boards & logs')),
            (item('backpack', '0x0E75'), ('backpacks',)),
        ]
        for it, want in cases:
            self.assertEqual(R.destination(it, ''), want, it['type'])


if __name__ == '__main__':
    unittest.main()
