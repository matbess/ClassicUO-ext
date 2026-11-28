"""What an item is, for the sorter: its kind and its weight. Pure (no game).

The kinds follow version 1's (look.STACKABLES, sortbatch's constants), so both sort the same things the same way.
Weights: tiledata's, with the server's own for piles (weights.json, made by tests/fixtures/build.py and checked
against the loot bags' single-click weights of 2026-11-27).
"""
import json
import os

HERE = os.path.dirname(os.path.realpath(__file__))
WEIGHTS = json.load(open(os.path.join(HERE, 'weights.json'), encoding='utf-8'))
STACKABLE = set(json.load(open(os.path.join(HERE, 'stackable.json'), encoding='utf-8')))

REAGENTS = {'0x0F7A': 'black pearl', '0x0F7B': 'blood moss', '0x0F84': 'garlic', '0x0F85': 'ginseng',
            '0x0F86': 'mandrake root', '0x0F88': 'nightshade', '0x0F8C': 'sulfurous ash', '0x0F8D': "spider's silk"}
GEMS = ['0x0F25', '0x0F16', '0x0F15', '0x0F26', '0x0F10', '0x0F13', '0x0F19', '0x0F21', '0x0F2D']
GOLD = {'0x0EED', '0x0EEE', '0x0EEF'}
ORE = {'0x19B7', '0x19B8', '0x19B9', '0x19BA'}
HIDES = {'0x1078', '0x1079'}
LOGS = {'0x1BDD', '0x1BDE', '0x1BDF', '0x1BE0', '0x1BE1', '0x1BE2'}
BOARDS = {'0x1BD7', '0x1BD8', '0x1BD9', '0x1BDA'}
LEATHER_CLOTH = {'0x1067', '0x1068', '0x1081', '0x1082', '0x1766', '0x1767'}
SUPPLIES = {'0x0F0E', '0x0EF3', '0x14FC', '0x0F3F', '0x1BFB', '0x0E21', '0x0EE9', '0x1BD1'} | LEATHER_CLOTH
BAGS = {'0x0E75', '0x0E76', '0x0E79'}   # backpack, bag, pouch
BACKPACKS = {'0x0E75'}
POUCH = '0x0E79'
SCISSORS = {'0x0F9E', '0x0F9F'}
WANDS = {'0x0DF2', '0x0DF3', '0x0DF4', '0x0DF5', '0x0DF0', '0x0DF1', '0x13F8', '0x13F9', '0x0E89', '0x0E8A'}
POTION_COLOURS = {'yellow': 'heal', 'orange': 'cure', 'red': 'refresh', 'blue': 'agility', 'white': 'strength',
                  'green': 'poison', 'purple': 'explosion', 'black': None}  # black: Night Sight, trash


def g(item):
    return item['graphic'].upper().replace('0X', '0x')


def stackable(graphic):
    return graphic.upper().replace('0X', '0x') in STACKABLE


def unit_weight(graphic):
    return WEIGHTS.get(graphic.upper().replace('0X', '0x'), 1)


def weight(item):
    """An item's weight in stones (a pile: all of it), without what's inside a container."""
    return unit_weight(item['graphic']) * item.get('amount', 1)


def scroll_circle(item):
    n = int(item['graphic'], 16)
    return (n - 0x1F2D) // 8 + 1 if 0x1F2D <= n <= 0x1F6C else None


def potion(item):
    """'heal', 'cure', ... for a potion, None for Night Sight (black), False for anything else."""
    t = item.get('type', '').lower()
    if not t.endswith('potion') and ' potion' not in t:
        return False
    colour = t.split(' potion')[0].split()[-1] if ' potion' in t else ''
    return POTION_COLOURS.get(colour, False)


def kind(item):
    """reagent, gem, gold, ore, hides, logs, boards, supplies, scroll, potion, container, or gear."""
    gr = g(item)
    if scroll_circle(item):
        return 'scroll'
    if gr in REAGENTS:
        return 'reagent'
    if gr in GEMS:
        return 'gem'
    if gr in GOLD:
        return 'gold'
    if gr in ORE:
        return 'ore'
    if gr in HIDES:
        return 'hides'
    if gr in LOGS:
        return 'logs'
    if gr in BOARDS:
        return 'boards'
    if gr in SUPPLIES:
        return 'supplies'
    if potion(item) is not False:
        return 'potion'
    if gr in BAGS:
        return 'container'
    return 'gear'
