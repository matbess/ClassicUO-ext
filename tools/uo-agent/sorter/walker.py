"""Clem's walks in the castle, leg by leg, and the user's table (DESIGN.md, "Walking").

Every walk is the site's route cut into straight legs; each leg is one /travel with a waypoint every 2 tiles (the
stairs: one /walk a tile), and after each one his position is read back (/status sends nothing to the server). He
must be on the leg's end on the right floor; one tile short (someone in the way) is put right with one step, and
anything else stops the trip and says where he is.

The table (943,2323) shuts off everything the sorter works on. It's opened once on the way in and closed once on
the way out, from in front, right as he passes it (the user, 2026-11-20: "LOCK THE TABLE DOWN RIGHT WHEN YOU
LEAVE"), and both tables are checked to say "locked down".
"""
from sorter import site as S
from sorter.bridge import Stop


class Walker:
    def __init__(self, bridge, site, say=print):
        self.bridge, self.site, self.say = bridge, site, say
        self.legs = []           # every leg walked, for the tests and the log
        self.table_aside = None  # where the table stands when he moved it
        home = dict(site.blocking)
        self.behind = self.region(S.DEPOT, home)

    def region(self, start, blocked):
        seen, todo = {(start[0], start[1], 'g')}, [(start[0], start[1], 'g')]
        while todo:
            n = todo.pop()
            for m in self.site.neighbours(n, blocked):
                if m not in seen:
                    seen.add(m)
                    todo.append(m)
        return seen

    # ---- where he is ----
    def here(self):
        st = self.bridge.status()
        x, y, z = st['x'], st['y'], st['z']
        if 6 < z < 26:
            # on the stairs: the great hall stairs are two tiles wide, and the client may put him on the row beside
            # the one the map has (2026-12-06 17:45: 929,2333 at z 23); the step he's on is the nearest one
            for s in S.STAIRS:
                near = [t for t in s['tiles'][1:-1] if S.cheb(t, (x, y)) <= 1 and (t[0] == x or t[1] == y)]
                if near:
                    t = min(near, key=lambda t: (S.cheb(t, (x, y)), t != (x, y)))
                    return (t[0], t[1], 's')
        return (x, y, S.floor_of(z))

    def is_behind(self, node=None):
        return (node or self.here()) in self.behind

    def blocked(self):
        """The furniture as recorded, with the table where it stands now."""
        b = dict(self.site.blocking)
        t = self.bridge.item(S.TABLE)
        if t and not t.get('insideOf'):
            at = (t['item']['x'], t['item']['y'])
            if at != S.TABLE_HOME:
                b.pop((S.TABLE_HOME[0], S.TABLE_HOME[1], 'g'), None)
                b[(at[0], at[1], 'g')] = S.TABLE
        return b

    # ---- walking ----
    def can_step(self):
        """Bridge 18 and up walks an exact path in one request (/steps)."""
        if getattr(self, '_steps', None) is None:
            self._steps = (self.bridge.status().get('bridge') or 0) >= 18
        return self._steps

    def go(self, goal, what='', accept=None):
        if self.can_step():
            return self.go_steps(goal, what, accept)
        return self.go_legs(goal, what, accept)

    def go_steps(self, goal, what='', accept=None):
        """To goal along the route, every tile handed to the bridge in one /steps: he walks it as the user would,
        without stopping, and with no path-finder to cut corners or take its own way (the user, 2026-12-07: "Why can't
        you simply record what I do and play it back exactly?"). The route keeps to the tiles the user walked. A stop
        (someone in the way) is worked out again from where he is."""
        goal = (goal[0], goal[1], goal[2] if len(goal) > 2 else 'g')
        tries = {}
        for _ in range(12):
            here = self.here()
            tries[here] = tries.get(here, 0) + 1
            if tries[here] > 2:
                raise Stop(f"the way {what} keeps coming back to {here[0]},{here[1]}")
            if here == goal or accept and here[2] == goal[2] and S.cheb(here, goal) <= 1 and accept(here):
                return
            path = self.site.route(here, goal, self.blocked())
            if path is None:
                raise Stop(f"no way {what or 'to %d,%d' % goal[:2]} from {here[0]},{here[1]}")
            tiles = [p[:2] for p in path]
            self.legs.append(S.Leg('steps', tiles, goal[2]))
            r = {}
            for k in range(1, len(tiles), 399):  # the bridge takes up to 400 tiles a call
                r = self.bridge.steps(tiles[k - 1:k + 399])
                if r.get('stopped'):
                    break
            after = self.here()
            if after == goal:
                return
            if r.get('stopped') and after[2] == goal[2] and S.cheb(after, goal) <= 1 and \
                    (accept is None or accept(after)):  # someone stands on the last tile
                self.say(f'{goal[0]},{goal[1]} is taken; next to it at {after[0]},{after[1]}')
                return
        raise Stop(f'too many stops on the way {what}')

    def go_legs(self, goal, what='', accept=None):
        """To goal, one straight leg at a time, the route worked out again from wherever each leg ends: the bridge's
        ride stops a tile short of its last point, and the next leg starts from there (no step spent on that tile).
        Only the last one is made exact, unless `accept(here)` says where he is will do (still in reach)."""
        goal = (goal[0], goal[1], goal[2] if len(goal) > 2 else 'g')
        tries = {}
        for _ in range(60):
            here = self.here()
            tries[here] = tries.get(here, 0) + 1
            if tries[here] > 3:  # going round in circles (2026-12-06: back and forth by the tables 60 times)
                raise Stop(f"the way {what} keeps coming back to {here[0]},{here[1]}")
            if here == goal or accept and here[2] == goal[2] and S.cheb(here, goal) <= 1 and accept(here):
                return
            legs = self.site.way(here, goal, self.blocked())
            if legs is None:
                raise Stop(f"no way {what or 'to %d,%d' % goal[:2]} from {here[0]},{here[1]}")
            leg = legs[0]
            self.legs.append(leg)
            if leg.kind == 'stairs':
                self.bridge.walk(leg.end[0], leg.end[1], 0)
                if self.here()[:2] != leg.end:
                    self.bridge.walk(leg.end[0], leg.end[1], 0)
                    if self.here()[:2] != leg.end:
                        raise Stop(f"stuck on the stairs going {what} at {self.here()[:2]} (next {leg.end})")
                continue
            if S.TABLE_GAP & {t[:2] for t in leg.tiles} or {leg.tiles[0][:2], leg.tiles[-1][:2]} & S.STAIR_ENDS:
                # a step at a time: the gap past the tables (the client's path-finder won't ride it, 2026-12-06), and
                # off or onto the stairs' ends (a ride from the top of the west stairs went back down, 2026-12-07)
                for t in leg.tiles[1:]:
                    self.bridge.walk(t[0], t[1], 0)
                    if self.here()[:2] != tuple(t[:2]):
                        raise Stop(f"could not step onto {t[0]},{t[1]} going {what}: he is at "
                                   f"{self.here()[0]},{self.here()[1]}")
                continue
            if S.cheb(here, leg.end) == 1:
                # one tile: a plain step (a ride to its last point stops a tile short, so it wouldn't move)
                self.bridge.walk(leg.end[0], leg.end[1], 0)
                if len(legs) > 1 and self.here()[:2] == leg.end:
                    continue
            else:
                r = self.bridge.travel(leg.waypoints())
                after = self.here()
                if after[2] == leg.floor and S.cheb(after, leg.end) <= 1:
                    continue
                if after == here:
                    raise Stop(f"the way {what} stopped at {here[0]},{here[1]} ({r.get('stopped') or 'no progress'}); "
                               f"the leg was {leg.start} to {leg.end}")
                continue
            after = self.here()
            if after[:2] != leg.end:
                if S.cheb(after, leg.end) <= 1 and (accept is None or accept(after)):  # someone stands there
                    self.say(f'{leg.end[0]},{leg.end[1]} is taken; next to it at {after[0]},{after[1]}')
                    return
                raise Stop(f"could not get onto {leg.end[0]},{leg.end[1]} going {what}: he is at {after[0]},{after[1]}")
        raise Stop(f'too many legs on the way {what}')

    def leg(self, leg, what, last=False):  # kept for callers that walk one leg
        self.go((leg.end[0], leg.end[1], leg.floor), what)

    # ---- the table ----
    def table_at(self):
        t = self.bridge.item(S.TABLE)
        if t is None:
            return None
        if t.get('insideOf'):
            raise Stop('the table is not on the ground (in a pack?)')
        return (t['item']['x'], t['item']['y'])

    def locked(self, serial):
        lines = ' '.join(self.bridge.name([serial]).get(serial, [])).lower()
        return 'locked down' in lines

    def house(self, words, want):
        a = self.bridge.say_words(words)
        t = self.bridge.target(S.TABLE)
        said = (self.bridge.texts(t) + ' ' + self.bridge.texts(a)).lower()
        if want not in said:
            raise Stop(f'"{words}" on the table: {said.strip() or "no answer"}')

    def enter(self):
        """Behind the tables: to the stand in front, the table aside, through. Nothing to do if he's behind already
        (or the table is aside: then straight through). With no table gate, nothing: the way is open."""
        if not S.TABLE_GATE or self.is_behind():
            return
        self.go(S.TABLE_FRONT, "to the user's table")
        self.open_table()
        self.go(S.TABLE_BEHIND, 'past the table')

    def open_table(self):
        """The table released and put aside (from in front or from behind: both are in reach of it and of the
        spot aside), unless it stands aside already."""
        if not S.TABLE_GATE:
            return
        if self.table_at() == S.TABLE_HOME:
            if self.locked(S.TABLE):
                self.house('i wish to release this', 'no longer locked down')
            r = self.bridge.put_down(S.TABLE, *S.TABLE_ASIDE)
            if self.table_at() != S.TABLE_ASIDE:
                raise Stop(f"the table did not go aside to {S.TABLE_ASIDE}: {self.bridge.texts(r)}")
            self.say('the table is aside: the way past it is open')
        self.table_aside = self.table_at()

    def leave(self, park=S.PARK):
        """Out past the tables, the table back and locked down from in front as he passes it, then to park."""
        if not S.TABLE_GATE:
            self.go(park, 'to the middle of the great hall')
            return
        if self.is_behind():
            self.go(S.TABLE_BEHIND, "to the user's table")
            self.open_table()  # he may have started behind it, with the table locked in its place (2026-12-05)
            self.go(S.TABLE_FRONT, 'out past the table')
        self.close_table()
        self.go(park, 'to the middle of the great hall')

    def close_table(self):
        if not S.TABLE_GATE:
            return
        at = self.table_at()
        here = self.here()[:2]
        if here not in (S.TABLE_FRONT, S.TABLE_BEHIND):
            self.go(S.TABLE_FRONT, "to the user's table")
        if at != S.TABLE_HOME:
            if self.locked(S.TABLE):  # the user may have locked it down where it stood aside
                self.house('i wish to release this', 'no longer locked down')
            self.bridge.put_down(S.TABLE, *S.TABLE_HOME)
            if self.table_at() != S.TABLE_HOME:
                raise Stop(f'the table did not go back to {S.TABLE_HOME}')
        if not self.locked(S.TABLE):
            self.house('i wish to lock this down', 'locked down')
        for t in (S.TABLE, S.TABLE_OTHER):
            if not self.locked(t):
                raise Stop(f'the table {t} does not say "locked down"')
        self.table_aside = None
        self.say('both tables are in their places and locked down')
