"""Run a single broadcast worker. Studio can request a restart, never a command."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


def icecast():
    path = Path('/etc/icecast2/station.xml')
    if not path.exists():
        path = Path('/tmp/icecast.xml')
        tree = ET.parse('icecast.xml')
        auth = tree.find('authentication')
        auth.find('source-password').text = os.environ.pop('ICECAST_SOURCE_PASS')
        auth.find('admin-password').text = os.environ.pop('ICECAST_ADMIN_PASS')
        auth.find('relay-password').text = secrets.token_hex(24)
        os.umask(0o077)
        tree.write(path)
        os.umask(0o022)
    return ['icecast2', '-c', str(path)]


def liquidsoap():
    path = Path('config/radio.liq')
    for _ in range(120):
        if path.is_file():
            break
        time.sleep(1)
    os.environ["LD_PRELOAD"] = 'libjemalloc.so.2'
    subprocess.run(['liquidsoap', '--check', str(path)], check=True)
    return ['liquidsoap', str(path)]


def compact():
    try:
        stats = dict(line.split() for line in Path('/sys/fs/cgroup/memory.stat').read_text().splitlines())
        if int(stats['anon']) > 384 * 1024**2:
            with socket.create_connection(('127.0.0.1', 8004), timeout=5) as sock:
                sock.sendall(b'runtime.gc.compact\nquit\n')
                if b'Done!' not in sock.recv(4096):
                    print('GC did not confirm compaction', file=sys.stderr)
    except (KeyError, OSError, ValueError) as exc:
        print('GC unavailable:', exc, file=sys.stderr)


def revision(path):
    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        return None


if __name__ == '__main__':
    role = sys.argv[1]
    marker = Path('/control') / role
    initial = revision(marker)
    if role == "icecast2" and not Path("/etc/icecast2/station.xml").exists():
        if not os.getenv("ICECAST_ADMIN_PASS") or os.getenv("ICECAST_ADMIN_PASS") == os.getenv("ICECAST_SOURCE_PASS"):
            raise SystemExit("Set distinct Icecast passwords")
    command = {'icecast2': icecast, 'faerofm-engine': liquidsoap}[role]()
    child = subprocess.Popen(command)
    deadline = time.monotonic() + 120
    while child.poll() is None:
        if revision(marker) != initial:
            child.terminate()
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill()
            break
        if role == 'faerofm-engine' and time.monotonic() >= deadline:
            compact()
            deadline = time.monotonic() + 120
        time.sleep(1)
    sys.exit(child.wait())
