"""Where an item goes inside a container's window, so every bag and marker stays visible and clickable (the uo-sort
skill, "Layout conventions"). Version 1's free_spot (sortbatch.py), as a pure function over what's already there.

An item is put by the top left of its art; `art` is the bridge's {"w", "h", "visible": [x, y, w, h]}.
"""
AREA = (18, 105, 162, 178)   # a wooden chest's window (x1, y1, x2, y2)
BAG_AREA = (44, 65, 186, 159)


def rect(item, x=None, y=None):
    vx, vy, vw, vh = item['art']['visible']
    return ((item['x'] if x is None else x) + vx, (item['y'] if y is None else y) + vy, vw, vh)


def overlaps(a, b, margin=2):
    return not (a[0] + a[2] + margin <= b[0] or b[0] + b[2] + margin <= a[0] or
                a[1] + a[3] + margin <= b[1] or b[1] + b[3] + margin <= a[1])


class Layout:
    """What a container's window already holds, and free spots in it."""

    def __init__(self, items, area=AREA):
        self.area = area
        self.taken = [rect(i) for i in items if 'art' in i]

    def free_spot(self, art, ys=None, xs=None):
        x1, y1, x2, y2 = self.area
        vx, vy, vw, vh = art['visible']
        for y in (ys or range(y1, y2 - art['h'] + 1, 3)):
            for x in (xs or range(x1, x2 - art['w'] + 1, 3)):
                if not (x1 <= x <= x2 - art['w'] and y1 <= y <= y2 - art['h']):
                    continue
                r = (x + vx, y + vy, vw, vh)
                if all(not overlaps(r, o) for o in self.taken):
                    self.taken.append(r)
                    return x, y
        return None

    def spot(self, art):
        """A free spot, or (when the window is full) the top left: everything still goes in."""
        return self.free_spot(art) or (self.area[0], self.area[1])

    def bag_spot(self, art):
        """A new bag goes along the top row first."""
        return self.free_spot(art, ys=[self.area[1], self.area[1] + 1]) or self.spot(art)

    def marker_spot(self, bag_at, bag_art, art):
        """A marker right under its bag."""
        bx, by = bag_at
        bvx, bvy, bvw, bvh = bag_art['visible']
        mvx, mvy = art['visible'][:2]
        return self.free_spot(art, ys=range(by + bvy + bvh + 3 - mvy, self.area[3] - art['h'] + 1, 3),
                              xs=range(bx + bvx - mvx - 6, bx + bvx - mvx + 16)) or self.spot(art)
