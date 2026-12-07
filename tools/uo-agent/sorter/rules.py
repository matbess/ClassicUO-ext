"""Where each thing goes: the user's keep rules (version 1's plan.decide and plan.castle_home, called, not copied)
and the castle's homes for every kind (DESIGN.md, "A trip"). Pure: an item and its name in, a destination out.

A destination is a tuple:
  ('bag', BAG KIND, CHEST KIND)   into the bag of that kind in the first chest of that kind with it (or a new one)
  ('chest', CHEST KIND)           loose in the first chest of that kind with room (onto its pile if it has one)
  ('pile', CHEST KIND)            onto its pile in the first chest of that kind (reagents, gold, ingots ...)
  ('potion', CHEST KIND)          on the potions pile in the first potions chest of that strength with room
  ('limit', KEY, BAG KIND, CHEST KIND, SCRAP)  gear the user doesn't mind losing: at most 2 of each piece type
                                  in its bag (KEY: (defense|guarding, material, slot)); past that, SCRAP
  ('trash',) ('smelt',) ('cut',)  the barrel, the smelting chests, the scissors (then cloth & leather)
  ('spares',)                     the spare ID wands pouch
  ('sets',)                       a GM armour set bag missing that piece
  ('tools room', KIND)            shovels, and axes for lumberjacking
  ('backpacks',)                  an emptied loot bag: the spare backpacks chest (the user's own loot bag: never)
"""
import re

import plan
from sorter import items as I

LUMBER_AXES = plan.LUMBER_AXES
SPELLBOOK = '0x0EFA'


def gear(item, name):
    """A gear item's destination, by the keep rules (plan.decide, then the castle's homes, plan.castle_home)."""
    action, detail = plan.decide(item, name)
    action, detail = plan.castle_home(action, detail, item, name)
    t = plan.base(item['type'])
    if t in LUMBER_AXES and (action in ('smelt', 'trash') or (t == 'hatchet' and re.fullmatch(r'(an? )?hatchet',
                                                                                           name.lower()))):
        return ('tools room', 'axes')
    if t == 'shovel':
        return ('tools room', 'shovels')
    if t.endswith('ingots'):
        return ('pile', 'ingots')
    if action == 'keep':
        what = detail[0]
        if what in ('deeds', 'house deeds', 'cooking', 'tools', 'ingots'):
            return ('chest', what)
        if what == 'best weapon':
            return ('bag', detail[1], 'best weapons')
        if what == 'best armour':
            return ('bag', plan.armour_bag(t, True)[0], 'best armour')
        if what == 'misc':
            return ('chest', 'miscellaneous')
        if what == 'supplies':
            return ('chest', 'supplies')
        if what == 'maps':
            return ('bag', 'treasure maps', 'treasure maps')
        if what == 'cooked':
            return ('bag', 'cooked food', 'miscellaneous')
        if what == 'wand':
            return ('bag', detail[1], detail[1])
        if what == 'jewellery':
            return ('bag', detail[1], 'jewellery')
        if what == 'clothing':
            return ('bag', detail[1], 'magic clothing')
        if what == 'weapon':
            return ('bag', detail[1], detail[2])
        if what == 'gm weapon':
            chest = plan.WEAPON_BAG[detail[1]][1]
            return ('bag', f'exceptional {chest}', chest)
        if what == 'gm armour':
            return ('bag', f'exceptional {detail[1]}', plan.GM_CHEST[detail[1]])
        return ('bag',) + plan.armour_bag(t, True)
    if action == 'limit':
        m = 'chain' if t.startswith('chain') else plan.material(t)
        bag, chest = plan.armour_bag(t, detail == 'guarding')
        return ('limit', (detail, m, plan.slot(t)), bag, chest, plan.scrap(t))
    if action == 'decide':
        return ('chest', 'needs your decision')
    if action == 'set':
        return ('sets',)
    if action == 'spares':
        return ('spares',)
    return (action,)  # trash, smelt, cut


def destination(item, name=''):
    """Where an item goes, from its kind (stackables, potions, bags) or, for gear, the keep rules."""
    k = I.kind(item)
    gr = I.g(item)
    if k == 'scroll':
        c = I.scroll_circle(item)
        return ('bag', f'circle {c} scrolls', 'scrolls, circles 1-4' if c <= 4 else 'scrolls, circles 5-8')
    if k == 'reagent':
        return ('pile', 'reagents')
    if k == 'gem':
        return ('bag', 'gems', 'gems')
    if k == 'gold':
        return ('pile', 'gold')
    if k == 'ore':
        return ('pile', 'smelting')
    if k == 'hides':
        return ('cut',)
    if k in ('logs', 'boards'):
        return ('pile', 'boards & logs')  # no saw in the castle: logs stay logs (version 1)
    if k == 'supplies':
        return ('pile', 'cloth & leather' if gr in I.LEATHER_CLOTH else 'supplies')
    if k == 'potion':
        p = I.potion(item)
        return ('potion', f'{p} potions') if p else ('trash',)  # Night Sight: the barrel
    if k == 'container':
        return ('backpacks',)
    if 'runebook' in (name or '').lower() or 'runebook' in item.get('type', '').lower():
        # 2026-12-06: a runebook in Clem's pack (hue 1121) says "spellbook" for its type; it isn't one
        return ('chest', 'needs your decision')
    if gr == SPELLBOOK or plan.base(item.get('type', '')) == 'spellbook':
        # the user, 2026-12-05: "yes, add the spellbooks bag" (in the scrolls chest, circles 1-4)
        return ('bag', 'spellbooks', 'scrolls, circles 1-4')
    return gear(item, name)
