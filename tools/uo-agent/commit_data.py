#!/usr/bin/env python3
"""Commit and push the data files the UO tools write by themselves.

The tools change files in this repo while they run, without any session editing them: uo.py adds every new name it
sees to names.json, sorting and the Burgers top-ups relabel bags in labels.json and layout.json, the tools room count
lives in castle/tools-room.json, the vault page in vault/. No session thought of those as its own work, so they sat
uncommitted for days (the user, 2026-11-28: "commit all the files, i don't know why they're getting left uncommited
by agents ... add a rule ... so the work always gets committed and pushed to git").

    python3 -I commit_data.py [-m TEXT]... [--no-push]

Commits only the tracked data files below that have changed (never code, docs, or anything another session is
writing by hand), one commit, a message listing them, then pushes `extensions` to `fork` (never `origin`). Each -m
adds a paragraph to the message (what the run was; the session's attribution lines). Does nothing when nothing has
changed. Safe to run from any session at any time, also while a loop runs.
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))

# Files and folders (relative to tools/uo-agent) that tools write at runtime.
DATA = [
    'names.json', 'labels.json', 'layout.json', 'thieves.json', 'trapped.json', 'pacing.json',
    'castle/', 'vault/', 'routes/',
]


def git(*args, check=True):
    r = subprocess.run(['git', '-C', REPO, *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit('git %s failed: %s' % (' '.join(args), (r.stderr or r.stdout).strip()))
    return r.stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('-m', action='append', default=[], help='a paragraph for the commit message')
    ap.add_argument('--no-push', action='store_true')
    a = ap.parse_args()

    paths = [os.path.join('tools/uo-agent', p) for p in DATA]
    # Tracked files only: a new untracked file is someone's work in progress, not tool output.
    changed = [l[3:] for l in git('status', '--porcelain', '--untracked-files=no', '--', *paths).splitlines()
               if l[:2].strip()]
    if not changed:
        print('nothing to commit')
        return
    if git('rev-parse', '--abbrev-ref', 'HEAD').strip() != 'extensions':
        sys.exit('not on the extensions branch: not committing')

    names = [p.replace('tools/uo-agent/', '') for p in changed]
    subject = 'Tool data: %s' % ', '.join(names)
    if len(subject) > 72:
        subject = 'Tool data: %d files written by the UO tools' % len(names)
    body = ['Written by the tools as they ran (commit_data.py): %s.' % ', '.join(names)] + a.m
    git('add', '--', *changed)
    r =subprocess.run(['git', '-C', REPO, 'commit', '-q', '-F', '-', '--', *changed],
                       input='\n\n'.join([subject] + body) + '\n', capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('git commit failed: %s' % (r.stderr or r.stdout).strip())
    print(git('log', '--oneline', '-1').strip())
    if not a.no_push:
        r = subprocess.run(['git', '-C', REPO, 'push', '-q', 'fork', 'extensions'], capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('push to fork failed: %s' % (r.stderr or r.stdout).strip())
        print('pushed to fork')


if __name__ == '__main__':
    main()
