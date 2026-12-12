#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Resume-capable FTP uploader for the IHC shared hosting.

Mirrors a local directory tree into a remote directory, skipping remote files
whose size already matches the local file. Safe to re-run after an interrupt.

Usage:
  FTP_HOST=... FTP_USER=... FTP_PASS=... python ftp_upload.py <local_dir> <remote_dir>
"""
import os
import sys
import time
from ftplib import FTP, error_perm


def remote_index(ftp, root):
    """Return {absolute remote path: size} for every file under root."""
    idx = {}

    def walk(path):
        try:
            lines = []
            ftp.retrlines('LIST ' + path, lines.append)
        except Exception:
            return
        for line in lines:
            parts = line.split(None, 8)
            if len(parts) < 9:
                continue
            perm, size, name = parts[0], parts[4], parts[8]
            if name in ('.', '..'):
                continue
            full = path.rstrip('/') + '/' + name
            if perm.startswith('d'):
                walk(full)
            else:
                idx[full] = size

    walk(root)
    return idx


def missing_dirs(ftp, path):
    """Create each missing component of path; ignore 'already exists'."""
    current = ''
    for part in [p for p in path.split('/') if p]:
        current += '/' + part
        try:
            ftp.mkd(current)
        except error_perm:
            pass


def main():
    if len(sys.argv) != 3:
        print('usage: ftp_upload.py <local_dir> <remote_dir>')
        sys.exit(2)
    local = sys.argv[1].rstrip('\\/')
    remote = sys.argv[2].rstrip('/')
    host = os.environ.get('FTP_HOST')
    user = os.environ.get('FTP_USER')
    pwd = os.environ.get('FTP_PASS')
    if not (host and user and pwd):
        print('FTP_HOST / FTP_USER / FTP_PASS must be set')
        sys.exit(2)
    if not os.path.isdir(local):
        print('local dir not found: ' + local)
        sys.exit(2)

    ftp = FTP()
    ftp.connect(host, 21, timeout=60)
    ftp.login(user, pwd)
    ftp.set_pasv(True)
    existing = remote_index(ftp, remote)
    print('remote files already present: %d' % len(existing), flush=True)

    started = time.time()
    uploaded = skipped = failures = 0
    for root, _dirs, files in os.walk(local):
        rel = os.path.relpath(root, local)
        remote_dir = remote if rel == '.' else remote + '/' + rel.replace(os.sep, '/')
        missing_dirs(ftp, remote_dir)
        for name in files:
            local_path = os.path.join(root, name)
            remote_path = remote_dir + '/' + name
            try:
                size = os.path.getsize(local_path)
            except OSError:
                continue
            if existing.get(remote_path) == str(size):
                skipped += 1
                continue
            try:
                with open(local_path, 'rb') as fh:
                    ftp.storbinary('STOR ' + remote_path, fh, blocksize=65536)
                uploaded += 1
            except Exception as exc:  # noqa: BLE001 - report and continue
                failures += 1
                print('FAIL %s: %s' % (remote_path, exc), flush=True)
            if uploaded and uploaded % 50 == 0:
                print('  ... uploaded %d in %.0fs' % (uploaded, time.time() - started), flush=True)

    print('DONE uploaded=%d skipped=%d failures=%d in %.0fs'
          % (uploaded, skipped, failures, time.time() - started), flush=True)
    ftp.quit()
    if failures:
        sys.exit(1)


if __name__ == '__main__':
    main()
