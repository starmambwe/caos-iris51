#!/usr/bin/env python3
"""Compare two mounted filesystem trees without modifying either."""
import argparse
import hashlib
import os
import stat
from collections import defaultdict
from pathlib import Path


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def scan(root):
    entries = {}
    links = defaultdict(list)
    def visit(path, rel):
        st = path.lstat()
        attrs = {name: os.getxattr(path, name, follow_symlinks=False)
                 for name in os.listxattr(path, follow_symlinks=False)}
        if stat.S_ISREG(st.st_mode):
            payload = (st.st_size, sha(path))
        elif stat.S_ISLNK(st.st_mode):
            payload = os.readlink(path)
        elif stat.S_ISCHR(st.st_mode) or stat.S_ISBLK(st.st_mode):
            payload = st.st_rdev
        else:
            payload = None
        entries[rel] = (st.st_mode, st.st_uid, st.st_gid, attrs, payload)
        if not stat.S_ISDIR(st.st_mode) and st.st_nlink > 1:
            links[(st.st_dev, st.st_ino)].append(rel)
        if stat.S_ISDIR(st.st_mode):
            for child in sorted(path.iterdir()):
                if rel == '.' and child.name == 'lost+found':
                    continue
                visit(child, child.name if rel == '.' else rel + '/' + child.name)
    visit(root, '.')
    groups = {tuple(sorted(paths)) for paths in links.values() if len(paths) > 1}
    return entries, groups


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('target', type=Path)
    a = p.parse_args()
    for path in (a.source, a.target):
        if not path.is_dir() or path.is_symlink() or not os.path.ismount(path):
            p.error(f'Expected a real mounted directory: {path}')
    if a.source.resolve() == a.target.resolve():
        p.error('Mounts must be distinct.')
    s, sl = scan(a.source)
    t, tl = scan(a.target)
    missing, extra = sorted(s.keys() - t.keys()), sorted(t.keys() - s.keys())
    different = sorted(k for k in s.keys() & t.keys() if s[k] != t[k])
    for tag, keys in [('MISSING', missing), ('EXTRA', extra), ('DIFFERENT', different)]:
        for k in keys[:30]:
            print(f'{tag}: {k}')
    print(f'Source: {len(s)} entries; target: {len(t)} entries (includes root).')
    for label, entries in [('Source', s), ('Target', t)]:
        print(label, 'SELinux labels:', sum('security.selinux' in v[3] for v in entries.values()),
              'capabilities:', sum('security.capability' in v[3] for v in entries.values()))
    print(f'Missing: {len(missing)}; extra: {len(extra)}; different: {len(different)}; hardlink groups match: {sl == tl}')
    if missing or extra or different or sl != tl:
        raise SystemExit('Comparison failed. Do not flash.')
    print('[PASS] Compared paths, contents and metadata match (timestamps excluded).')

if __name__ == '__main__':
    main()
