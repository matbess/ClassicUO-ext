"""The one way the sorter talks to Clem: a thin client over a call(method, endpoint, **params) function, which is
uo.call live and FakeCastle.call in the tests (DESIGN.md, "Modules"). Everything that can go wrong comes back as a
Stop: the trip stops where it is and says why; nothing is retried blindly.

The quirks every tool has met are handled here, once:
- the user taking over (423 "the user took over"): UserHas, and nothing more is sent. Razor's AutoSearch
  double-clicks a bag that lands in his pack and the bridge takes that for a takeover: when `razor(serial)` says
  that's what it was, it's handed back and the request sent again (razor.py, castle_move.razor_opened);
- a world save (423 with the save's messages): waited out, then the request again;
- the barrel emptying itself at its 50th item (the bridge stops: the barrel's words aren't a system message): the
  item is gone, as it was meant to be;
- anything off limits (the user's trapped pouches, the friend's chests) is never opened: the bridge's /open doesn't
  check (AGENTS.md, "Open items"), so this does.
"""
import time

import uo


class Stop(Exception):
    """The trip stops here; the message says why, for the user."""


class UserHas(Stop):
    """The user has taken Clem over: nothing more is sent to him."""


class Bridge:
    def __init__(self, call, labels=None, razor=None, say=print, sleep=time.sleep):
        self._call, self.razor, self.say, self.sleep = call, razor, say, sleep
        self._labels = labels
        self._rules = None
        self.dropped_bag = None  # the last bag put into his pack (Razor clicks those)

    # ---- the plumbing ----
    def call(self, method, endpoint, **params):
        for _ in range(4):
            try:
                return self._call(method, endpoint, **params)
            except uo.TakenOver as e:
                if self.razor and self.razor(params.get('serial') or self.dropped_bag):
                    self.say("Razor's AutoSearch opened a bag in his pack: not the user; carrying on")
                    if method == 'POST' and endpoint == '/move' and params.get('to') and not params.get('amount'):
                        # Razor clicked the bag as it landed, before the move had its answer: if it's there, the
                        # move is done; sent again, the server says nothing and the bridge stops (2026-12-06 17:21)
                        it = self.item(params['serial'])
                        if it and (it.get('insideOf') or [{}])[0].get('serial') == params['to']:
                            return {'moved': True, 'messages': [], 'razor': True}
                    continue
                raise UserHas(f'the user took Clem over ({e.message}); nothing more is sent to him')
            except uo.BridgeError as e:
                if e.code == 423 and self.world_save():
                    continue
                if e.code == 423:
                    raise Stop(f'the bridge stopped: {e.message}')
                raise
        raise Stop(f'{method} {endpoint} kept being interrupted')

    def world_save(self):
        """A stop that is a world save: wait for "World save complete", resume, True."""
        texts = [m['text'].lower() for m in self._call('GET', '/messages')['messages'][-6:]]
        if not any('world will save' in t or 'world is saving' in t for t in texts):
            return False
        for _ in range(60):
            texts = [m['text'].lower() for m in self._call('GET', '/messages')['messages'][-6:]]
            if any('save complete' in t for t in texts):
                self._call('POST', '/resume')
                self.say('a world save; carrying on')
                return True
            self.sleep(5)
        return False

    def rules(self):
        if self._rules is None:
            self._rules = self.call('GET', '/rules')
        return self._rules

    def labels(self):
        return self._labels() if callable(self._labels) else (self._labels or {})

    # ---- reading (nothing is sent to the server) ----
    def status(self):
        return self.call('GET', '/status')

    def item(self, serial):
        """The item and what holds it, or None when his client doesn't know it."""
        try:
            return self.call('GET', '/item', serial=serial)
        except uo.BridgeError as e:
            if e.code == 404:
                return None
            raise

    def contents(self, serial, depth=1):
        try:
            return self.call('GET', '/contents', serial=serial, depth=depth)
        except uo.BridgeError as e:
            if e.code == 404:
                return None
            raise

    def messages(self):
        return self.call('GET', '/messages')['messages']

    # ---- acting ----
    def open(self, serial):
        if serial in set(self.rules().get('offLimits', [])):
            raise Stop(f'{serial} is off limits: never opened')
        r = self.call('POST', '/open', serial=serial)
        if not r.get('opened'):
            raise Stop(f'{serial} did not open: ' + '; '.join(m['text'] for m in r.get('messages', [])))
        return r['contents']

    def name(self, serials):
        """{serial: [lines]} for up to ten at a time."""
        out = {}
        serials = list(serials)
        for k in range(0, len(serials), 10):
            for a in self.call('POST', '/name', serial=','.join(serials[k:k + 10])):
                out[a['serial']] = a.get('lines', [])
        return out

    def move(self, serial, to, x=None, y=None, amount=None, barrel=None):
        """One move; the answer as the bridge gives it ({"moved": ..., "messages": [...]}). Into the trash barrel
        (`barrel`), its 50th item empties it and the bridge stops: that one's gone too, as meant."""
        try:
            return self.call('POST', '/move', serial=serial, to=to, x=x, y=y, amount=amount)
        except Stop as e:
            if to != barrel or isinstance(e, UserHas):
                raise
            if any('trash is full' in m['text'].lower() for m in self.messages()[-3:]):
                self._call('POST', '/resume')
                self.say('the trash barrel was full and emptied itself; carrying on')
                return {'moved': True, 'messages': [], 'emptied': True}
            # the barrel by Icepick's square takes a drop without a word, which stops the bridge as if the server
            # went quiet (2026-12-06, twice in the first live sort): the item in the barrel says it was only that
            if 'no answer after dropping' in str(e):
                # in the barrel, or unknown to his client (it doesn't see into the closed barrel: 17:35:54, a 404;
                # tinkering's tink.py takes it the same way)
                it = self.item(serial)
                if it is None or barrel in [c.get('serial') for c in it.get('insideOf') or []]:
                    self._call('POST', '/resume')
                    return {'moved': True, 'messages': [], 'silent': True}
            raise

    def put_down(self, serial, x, y):
        return self.call('POST', '/move', serial=serial, ground=1, x=x, y=y)

    def travel(self, points):
        return self.call('POST', '/travel', path=';'.join(f'{x},{y}' for x, y in points))

    def steps(self, tiles):
        """Bridge 18: an exact path, every tile, each next to the one before; one request however long."""
        return self.call('POST', '/steps', path=';'.join(f'{x},{y}' for x, y in tiles), run=1)

    def walk(self, x, y, distance=0):
        return self.call('POST', '/walk', x=x, y=y, distance=distance)

    def use(self, serial, target):
        return self.call('POST', '/use', serial=serial, target=target)

    def equip(self, serial):
        return self.call('POST', '/equip', serial=serial)

    def say_words(self, text):
        return self.call('POST', '/say', text=text)

    def target(self, serial):
        return self.call('POST', '/target', serial=serial)

    def texts(self, answer):
        return ' | '.join(m.get('text', '') for m in answer.get('messages', []))
