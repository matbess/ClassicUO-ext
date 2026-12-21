#!/usr/bin/env python3
"""Kill every game client and log the three back in, with the password saved in settings.json.

The user, 2026-12-20: "I want you to be able to kill all the clients and relaunch them and to log in with the saved
password ... if the log-in fails after the nightly reboot then you'll have to kill them all and re-login about 15
minutes later and try every 15 min". Their own way in is the app (Play.bat, the "ClassicUO Launcher" window: Enter
starts one more client) and typing each account name at the login screen.

  python3 -I relaunch.py status        which clients run, and each character's bridge (in the world since when)
  python3 -I relaunch.py kill          wineserver -k (every client, Razor, Play.bat), then SIGKILL whatever is left
  python3 -I relaunch.py start         start the clients that aren't in the world, one at a time, and wait for each
  python3 -I relaunch.py restart       kill, then start
  python3 -I relaunch.py retry         restart every 15 minutes until all three are in the world (--every MINUTES)

How a client logs itself in: ClassicUO.exe -username ACCOUNT -autologin true -skiploginscreen. -skiploginscreen
connects at once with the username given and the password already saved (encrypted) in the shared settings.json,
so the password is never on a command line or in a log (never -password, never -packetlog). -autologin true picks
the server and the account's last character (Data/Profiles/lastcharacter.json; -lastcharactername makes sure). The
client saves -autologin into settings.json when it connects, so it is put back to false afterwards (only that one
key is changed, in place; the file is never copied or printed).

Wine is started the way the Sikarugir wrapper starts it (Info.plist: WINEDEBUG fixme-all, WINEESYNC and WINEMSYNC
on), from the wrapper's own Wine, so a client the user adds later from the app joins the same wineserver.
"""
import argparse
import glob
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.realpath(__file__))
APP = os.path.expanduser('~/Applications/Sikarugir/ClassicUO-Wine10.app/Contents')
PREFIX = os.path.join(APP, 'SharedSupport/prefix')
GAME = os.path.join(PREFIX, 'drive_c/ClassicUO')
SETTINGS = os.path.join(GAME, 'settings.json')
AGENT_DIR = os.path.join(GAME, 'Agent')
WINE = os.path.join(APP, 'SharedSupport/wine/bin/wine')
WINESERVER = os.path.join(APP, 'SharedSupport/wine/bin/wineserver')
LOG = os.path.expanduser('~/claude/uo-agent-work/relaunch/relaunch.log')

# in the order the user logs them in (Play.bat, then Enter for each next one)
ACCOUNTS = [('burgers', 'Icepick'), ('burgers2', 'Burgers'), ('burgers3', 'Clem')]
LOGIN_WAIT = 240   # seconds for one client to reach the world
GAP = 15           # seconds between one client in the world and starting the next


def say(text):
    line = f'{datetime.now():%Y-%m-%d %H:%M:%S} {text}'
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, 'a') as fh:
        fh.write(line + '\n')


def env():
    e = dict(os.environ)
    e.update(WINEPREFIX=PREFIX, WINEDEBUG='fixme-all', WINEESYNC='1', WINEMSYNC='1',
             DYLD_FALLBACK_LIBRARY_PATH=f'{APP}/Frameworks:{APP}/SharedSupport/wine/lib:/usr/lib')
    return e


def game_pids():
    out = subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout
    pids = []
    for line in out.splitlines():
        pid, _, cmd = line.strip().partition(' ')
        if re.search(r'ClassicUO\.exe|Razor\.exe|Play\.bat|ClassicUO-Wine10\.app|winedevice\.exe|wineserver|'
                     r'C:\\windows\\system32\\', cmd, re.I) and 'relaunch.py' not in cmd:
            pids.append((int(pid), cmd))
    return pids


def bridges():
    """character -> bridge info (port, token, started) from Agent/NAME.json."""
    out = {}
    for path in glob.glob(os.path.join(AGENT_DIR, '*.json')):
        try:
            with open(path, encoding='utf-8-sig') as fh:
                info = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(info, dict) and 'port' in info and 'token' in info and info.get('character'):
            out[info['character']] = info
    return out


def in_world(character, since=None):
    """True when the character's bridge answers with a position (and, given since, started after it)."""
    info = bridges().get(character)
    if not info:
        return False
    if since and datetime.fromisoformat(info.get('started', '1970-01-01T00:00:00')) < since:
        return False
    r = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'uo.py'), '--char', character, 'status'],
                       capture_output=True, text=True, timeout=60)
    return r.returncode == 0 and re.search(rf'^{character} 0x[0-9A-F]+ at \d+,\d+', r.stdout, re.M) is not None


def status():
    pids = game_pids()
    clients = [p for p, c in pids if 'ClassicUO.exe' in c]
    say(f'{len(clients)} clients running; wineserver {"up" if any("wineserver" in c for _, c in pids) else "down"}')
    for _, character in ACCOUNTS:
        info = bridges().get(character, {})
        say(f'{character}: {"in the world" if in_world(character) else "not answering"}'
            f' (bridge started {info.get("started", "never")})')


def kill():
    say('killing every client (wineserver -k)')
    subprocess.run([WINESERVER, '-k'], env=env(), capture_output=True, timeout=60)
    for _ in range(20):
        if not game_pids():
            break
        time.sleep(1)
    left = game_pids()
    for pid, cmd in left:
        say(f'still there after wineserver -k, SIGKILL: {pid} {cmd[:80]}')
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    time.sleep(3)
    left = game_pids()
    if left:
        raise SystemExit(f'could not kill: {[p for p, _ in left]}')
    say('every client is closed')


def set_autologin_off():
    """Put "autologin" back to false in settings.json: only that key, in place."""
    try:
        with open(SETTINGS, encoding='utf-8-sig') as fh:
            text = fh.read()
    except OSError as e:
        say(f'settings.json unreadable ({e}); autologin left as it is')
        return
    new, n = re.subn(r'("autologin"\s*:\s*)true', r'\1false', text)
    if n:
        tmp = SETTINGS + '.relaunch-tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            fh.write(new)
        os.replace(tmp, SETTINGS)
        say('settings.json: autologin put back to false')


def launch(account, character):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    out = open(os.path.join(os.path.dirname(LOG), f'wine-{account}.log'), 'a')
    subprocess.Popen([WINE, r'C:\ClassicUO\ClassicUO.exe', '-username', account, '-autologin', 'true',
                      '-skiploginscreen', '-lastcharactername', character],
                     cwd=GAME, env=env(), stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                     start_new_session=True)


def start():
    """Start each character's client that isn't in the world; True when all three are."""
    ok = True
    for account, character in ACCOUNTS:
        if in_world(character):
            say(f'{character} is already in the world')
            continue
        since = datetime.now().replace(microsecond=0)
        say(f'starting a client for {character} (account {account})')
        launch(account, character)
        deadline = time.time() + LOGIN_WAIT
        while time.time() < deadline and not in_world(character, since):
            time.sleep(5)
        if in_world(character, since):
            say(f'{character} is in the world')
            time.sleep(GAP)
        else:
            say(f'{character} did not reach the world within {LOGIN_WAIT // 60} minutes')
            ok = False
    set_autologin_off()
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', choices=['status', 'kill', 'start', 'restart', 'retry'])
    ap.add_argument('--every', type=float, default=15, help='retry: minutes between tries (15)')
    ap.add_argument('--tries', type=int, default=0, help='retry: give up after this many (0: never)')
    a = ap.parse_args()
    if a.what == 'status':
        status()
    elif a.what == 'kill':
        kill()
    elif a.what == 'start':
        sys.exit(0 if start() else 1)
    elif a.what == 'restart':
        kill()
        sys.exit(0 if start() else 1)
    else:
        n = 0
        while True:
            n += 1
            kill()
            if start():
                say(f'all three in the world (try {n})')
                return
            if a.tries and n >= a.tries:
                say(f'RELAUNCH FAILED after {n} tries')
                sys.exit(1)
            say(f'try {n} failed; next try in {a.every:g} minutes')
            time.sleep(a.every * 60)


if __name__ == '__main__':
    main()
