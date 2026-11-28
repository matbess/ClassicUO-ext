#!/usr/bin/env python3
"""Run the castle sorter's tests (sorter/tests, standard library unittest). Nothing is sent to the game.

  python3 -I sorter_test.py [-v] [PATTERN]
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)

if __name__ == '__main__':
    verbose = '-v' in sys.argv
    args = [a for a in sys.argv[1:] if a != '-v']
    suite = unittest.defaultTestLoader.discover(os.path.join(HERE, 'sorter', 'tests'), top_level_dir=HERE,
                                                pattern=f'test_{args[0]}*.py' if args else 'test_*.py')
    result = unittest.TextTestRunner(verbosity=2 if verbose else 1).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
