#!/usr/bin/env python3
"""Reconstruction helper: patch a verified, unmodified 1400 MiB CAOS v224 rebuild.
Requires root in Linux/WSL with loop-mount support. Never flashes a phone.
New implementation, not tested on the original ROM; validate before flashing.
"""
import argparse
import hashlib
import os
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

SIZE = 1468006400
LIB = 'android.hidl.memory@1.0-impl.so'
PATCH_SHA = '7404585d8ce3cc309348e82bc25c0e1e8a7c781e67953dba5048ff81beda6c3f'


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def run(*args):
    subprocess.run(args, check=True)


def ordinary(path, directory=False):
    mode = path.lstat().st_mode
    if not (stat.S_ISDIR(mode) if directory else stat.S_ISREG(mode)):
        raise RuntimeError(f'Unexpected file type: {path}')
    return path


def within(root, relative, directory=False):
    parts = Path(relative).parts
    current = root
    for part in parts[:-1]:
        current = ordinary(current / part, directory=True)
    return ordinary(current / parts[-1], directory=directory)


def metadata(path):
    s = path.lstat()
    return (s.st_mode, s.st_uid, s.st_gid,
            {k: os.getxattr(path, k, follow_symlinks=False)
             for k in os.listxattr(path, follow_symlinks=False)})


def write_checked(path, data):
    old = metadata(path)
    if path.lstat().st_nlink != 1:
        raise RuntimeError(f'Unexpected hard link: {path}')
    with path.open('r+b') as f:
        f.write(data)
        f.truncate()
        f.flush()
        os.fsync(f.fileno())
    if path.read_bytes() != data or metadata(path) != old:
        raise RuntimeError(f'Content or metadata verification failed: {path}')


def copy_label(source, target):
    label = os.getxattr(source, 'security.selinux', follow_symlinks=False)
    if not label:
        raise RuntimeError(f'Missing SELinux label: {source}')
    os.setxattr(target, 'security.selinux', label, follow_symlinks=False)
    if os.getxattr(target, 'security.selinux', follow_symlinks=False) != label:
        raise RuntimeError(f'SELinux label mismatch: {target}')


def patch(root, rc):
    # Preflight all intended paths before changing the working copy.
    lib = within(root, 'lib', directory=True)
    versioned = within(root, 'lib/vndk-sp-27', directory=True)
    hw = within(root, 'lib/vndk-sp-27/hw', directory=True)
    target = within(root, f'lib/vndk-sp-27/hw/{LIB}')
    newdir = lib / 'vndk-sp'
    if os.path.lexists(newdir):
        raise RuntimeError('Unversioned VNDK-SP path already exists; inspect manually.')
    files = [(within(root, 'build.prop'), 2), (within(root, 'etc/prop.default'), 1)]
    pending = []
    for path, count in files:
        data = path.read_bytes()
        if data.count(b'ro.adb.secure=0') != count or data.count(b'ro.adb.secure=1'):
            raise RuntimeError(f'Unexpected ADB property configuration: {path}')
        if 'security.selinux' not in metadata(path)[3]:
            raise RuntimeError(f'Missing label: {path}')
        pending.append((path, data.replace(b'ro.adb.secure=0', b'ro.adb.secure=1')))
    rc_path = within(root, 'etc/init/adbd.rc')
    orig = rc_path.read_bytes()
    if (b'service adbd_system /system/bin/adbd' not in orig or
        orig.count(b'socket adbd stream 660 system system') != 1 or
        b'sys.phh.five=true' not in orig or b'sys.boot_completed=' in orig):
        raise RuntimeError('Unexpected original init configuration; stop for review.')
    if 'security.selinux' not in metadata(rc_path)[3]:
        raise RuntimeError('Missing init SELinux label.')
    protected = [within(root, p) for p in ('bin/rw-system.sh', 'phh/secure', 'bin/adbd', 'etc/init/vndk.rc')]
    before = {p: (sha(p), metadata(p)) for p in protected}
    for p in (versioned, hw, target):
        if not os.getxattr(p, 'security.selinux', follow_symlinks=False):
            raise RuntimeError(f'Missing SELinux label: {p}')
    # Video link: directory modes and labels are checked explicitly.
    for dst, src in ((newdir, versioned), (newdir / 'hw', hw)):
        dst.mkdir(mode=0o755)
        os.chown(dst, 0, 0)
        os.chmod(dst, 0o755)
        copy_label(src, dst)
        s = dst.lstat()
        if (stat.S_IMODE(s.st_mode), s.st_uid, s.st_gid) != (0o755, 0, 0):
            raise RuntimeError('Unexpected directory ownership or permissions.')
    link = newdir / 'hw' / LIB
    link_target = '/system/lib/vndk-sp-27/hw/' + LIB
    link.symlink_to(link_target)
    os.chown(link, 0, 0, follow_symlinks=False)
    copy_label(target, link)
    if os.readlink(link) != link_target:
        raise RuntimeError('Video link verification failed.')
    for path, data in pending:
        write_checked(path, data)
    write_checked(rc_path, rc)
    for path, saved in before.items():
        if (sha(path), metadata(path)) != saved:
            raise RuntimeError(f'Protected component changed: {path}')
    print('[PASS] Video link and authenticated ADB configuration verified offline.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--sha256', required=True, help='Independently verified rebuilt source SHA-256')
    a = p.parse_args()
    if os.geteuid() != 0:
        p.error('Run as root in Linux/WSL; not on the phone.')
    if not re.fullmatch(r'[0-9a-fA-F]{64}', a.sha256):
        p.error('Provide a full SHA-256 digest.')
    expected = a.sha256.lower()
    for tool in ('mount', 'umount', 'e2fsck', 'losetup'):
        if not shutil.which(tool):
            p.error(f'Missing {tool}')
    source = ordinary(a.source).resolve()
    output = a.output.absolute()
    partial = output.with_name(output.name + '.building')
    if os.path.lexists(output) or os.path.lexists(partial):
        p.error('Output or partial already exists. Not overwriting.')
    if source.stat().st_size != SIZE or sha(source) != expected:
        p.error('Source size/hash mismatch.')
    if subprocess.check_output(['losetup', '-j', str(source)]).strip():
        p.error('Source is already attached to a loop device.')
    rc = (Path(__file__).resolve().parent / 'patches' / 'adbd.rc').read_bytes()
    if hashlib.sha256(rc).hexdigest() != PATCH_SHA:
        p.error('Init patch checksum mismatch.')
    run('e2fsck', '-fn', str(source))
    if shutil.disk_usage(output.parent).free < SIZE + 128 * 1024 * 1024:
        p.error('Insufficient free space.')
    # Create only a new regular file. Do not overwrite source or output.
    with source.open('rb') as src, partial.open('xb') as dst:
        shutil.copyfileobj(src, dst, 8 * 1024 * 1024)
        dst.flush()
        os.fsync(dst.fileno())
    if sha(partial) != expected:
        raise RuntimeError('Copy checksum mismatch.')
    # A failed unmount leaves the temporary mount directory intact for safe recovery.
    mountpoint = Path(tempfile.mkdtemp(prefix='iris-image-'))
    mounted = False
    try:
        run('mount', '-t', 'ext4', '-o', 'loop,rw', str(partial), str(mountpoint))
        mounted = True
        patch(mountpoint, rc)
        os.sync()
    finally:
        if mounted:
            run('umount', str(mountpoint))
        mountpoint.rmdir()
    run('e2fsck', '-fn', str(partial))
    if partial.stat().st_size != SIZE or sha(source) != expected:
        raise RuntimeError('Image size or original source changed.')
    digest = sha(partial)
    if os.path.lexists(output):
        raise RuntimeError('Output appeared during build; refusing to replace it.')
    partial.rename(output)
    print(f'[SUCCESS] Candidate: {output}\nSHA256: {digest}')
    print('No flashing performed. Hardware and authentication tests are required.')

if __name__ == '__main__':
    main()
