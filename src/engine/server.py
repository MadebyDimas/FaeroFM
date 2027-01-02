#!/usr/bin/env python3

import os
import signal
import sys
from logging.handlers import RotatingFileHandler
import math
from automix import annotations as automix_annotations
from playlist_sync import PlaylistSync
from podcasts import Podcasts
import studio_tools
import time
import json
import uuid
import socket
import hashlib
import ipaddress
from html import escape as xml_escape
import asyncio
import random
import functools
import tempfile
import logging
import subprocess
import urllib.request
import urllib.parse
import gzip
import re
import base64
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
import xml.etree.ElementTree as ET

import aiohttp
from aiohttp import web, ClientSession

_MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12
}

def atomic_write_json(path: Path, value: Any) -> None:
    """Replace one JSON file only after its complete new contents are on disk."""
    payload = json.dumps(value, ensure_ascii=False, indent=2)
    try:
        existing = path.stat()
    except FileNotFoundError:
        existing = None
    fd, temporary = tempfile.mkstemp(prefix="." + path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            if existing:
                os.fchmod(stream.fileno(), existing.st_mode & 0o7777)
                os.fchown(stream.fileno(), existing.st_uid, existing.st_gid)
            else:
                os.fchmod(stream.fileno(), 0o644)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

def find_started_queue_index(queue: List[Dict[str, Any]], filename: str, title: str) -> int:
    """Identify the started track without confusing songs with the same title."""
    current_path = str(filename or "").lower()
    if current_path:
        for idx, item in enumerate(queue):
            if str(item.get("path") or "").lower() == current_path:
                return idx
        basename = Path(current_path).name
        matches = [idx for idx, item in enumerate(queue)
                   if item.get("path") and Path(str(item["path"]).lower()).name == basename]
    else:
        current_title = (title or "").strip().lower()
        matches = [idx for idx, item in enumerate(queue)
                   if current_title and (item.get("title") or "").strip().lower() == current_title]
    return matches[0] if len(matches) == 1 else -1

def remove_initial_rotation_duplicate(queue: List[Dict[str, Any]], filename: str) -> bool:
    """Remove a restored rotation item already audible when the panel starts."""
    if not filename:
        return False
    for idx, item in enumerate(queue):
        if (item.get("source") == "Ротация медиатеки"
                and not item.get("is_request")
                and item.get("path") == filename):
            del queue[idx]
            return True
    return False

def parse_access_date(d_str: str) -> Tuple[float, str]:
    if not d_str:
        return 0.0, "—"
    try:
        pieces = d_str.split()
        part = pieces[0]
        date_part, time_part = part.split(":", 1)
        day, mon_str, year = date_part.split("/")
        month = _MONTHS[mon_str]
        h, m, s = [int(x) for x in time_part.split(":")]
        if len(pieces) > 1:
            offset = pieces[1]
            if not re.fullmatch(r"[+-]\d{4}", offset):
                raise ValueError("Invalid timezone")
            minutes = int(offset[1:3]) * 60 + int(offset[3:5])
            if int(offset[3:5]) >= 60 or minutes >= 24 * 60:
                raise ValueError("Invalid timezone")
            if offset[0] == "-":
                minutes = -minutes
            zone = timezone(timedelta(minutes=minutes))
            dt = datetime(int(year), month, int(day), h, m, s, tzinfo=zone).astimezone()
        else:
            dt = datetime(int(year), month, int(day), h, m, s).astimezone()
        ts = dt.timestamp()
        now_dt = datetime.now().astimezone()
        h, m = dt.hour, dt.minute
        if dt.date() == now_dt.date():
            formatted = f"Сегодня в {h:02d}:{m:02d}"
        elif (now_dt.date() - dt.date()).days == 1:
            formatted = f"Вчера в {h:02d}:{m:02d}"
        else:
            formatted = dt.strftime("%d.%m.%Y %H:%M")
        return ts, formatted
    except Exception:
        return 0.0, str(d_str)[:20]

def clean_user_agent(ua: str) -> str:
    if not ua or ua.strip() in ("-", ""):
        return "Аудиоплеер / Поток"
    u = ua.lower()
    if "aimp" in u:
        parts = ua.split()
        for p in parts:
            if "aimp" in p.lower():
                return p.replace("/", " ")
        return "AIMP"
    if "vlc" in u or "libvlc" in u:
        return "VLC Media Player"
    if "foobar2000" in u:
        return "foobar2000"
    if "winamp" in u:
        return "Winamp"
    if "lavf" in u or "ffmpeg" in u:
        return "FFmpeg / Медиаплеер"
    if "mpv" in u:
        return "mpv"
    if "itunes" in u:
        return "Apple Music / iTunes"
    if "iphone" in u or "ipad" in u:
        return "Safari / iOS"
    if "android" in u:
        if "chrome" in u:
            return "Chrome / Android"
        return "Android Web Player"
    if "windows" in u:
        if "edg/" in u or "edge" in u:
            return "Edge / Windows"
        if "chrome" in u:
            return "Chrome / Windows"
        if "firefox" in u:
            return "Firefox / Windows"
        return "Windows Web Player"
    if "macintosh" in u or "mac os" in u:
        if "chrome" in u:
            return "Chrome / macOS"
        if "safari" in u:
            return "Safari / macOS"
        return "macOS Web Player"
    if "linux" in u:
        if "chrome" in u:
            return "Chrome / Linux"
        if "firefox" in u:
            return "Firefox / Linux"
        return "Linux Web Player"
    return ua[:35]

STREAM_PROXY = os.getenv("FM_STREAM_PROXY") or None


def listener_identity(peer, ua):
    # Only the stream proxy on WireGuard prepends this field. Never trust a
    # forwarded address supplied by a direct listener.
    if STREAM_PROXY and peer == STREAM_PROXY and ua.startswith("FM-Client/"):
        tag, _, agent = ua.partition(" ")
        try:
            return str(ipaddress.ip_address(tag[10:])), agent
        except ValueError:
            pass
    return peer, ua


@functools.lru_cache(maxsize=4096)
def resolve_ip_location(ip: str) -> str:
    if not ip:
        return "Неизвестно"
    if ip == STREAM_PROXY:
        return "Адрес не передан"
    if ip.startswith("192.168."):
        return "Локальная сеть"
    if ip == "127.0.0.1" or ip == "::1":
        return "Локальный хост (Localhost)"
    if ip.startswith("10.") or re.match(r"^172\.(1[6-9]|2[0-9]|3[01])\.", ip):
        return "Внутренняя сеть (VPN/LAN)"
    try:
        res = subprocess.check_output(["geoiplookup", ip], text=True, stderr=subprocess.DEVNULL)
        if "GeoIP Country Edition:" in res:
            part = res.split("GeoIP Country Edition:", 1)[1].strip()
            if "IP Address not found" not in part and part:
                return part
    except Exception:
        pass
    return "Интернет"

try:
    from mutagen import File as MutagenFile
    from mutagen.easyid3 import EasyID3
    from mutagen.flac import FLAC
    from mutagen.id3 import TIT2, TPE1, TALB, TDRC
except ImportError:
    MutagenFile = None
    EasyID3 = None
    FLAC = None
    TIT2 = TPE1 = TALB = TDRC = None

ICECAST_SOURCE_PASS = os.environ.get("ICECAST_SOURCE_PASS", "")
ICECAST_ADMIN_USER = os.environ.get("ICECAST_ADMIN_USER", "admin")
ICECAST_ADMIN_PASS = os.environ.get("ICECAST_ADMIN_PASS", "")

CONTAINER = os.environ.get('FM_CONTAINER') == '1'
STATION = os.getenv('FM_NAME') or 'FaeroFM'
DESCRIPTION = os.getenv('FM_DESCRIPTION') or STATION
SITE_URL = os.environ.get('FM_SITE_URL', 'http://127.0.0.1:8080').rstrip('/')
STREAM_URL = os.environ.get('FM_STREAM_URL', SITE_URL + '/radio.mp3')
PANEL_LOG = Path('/var/log/faerofm/panel.log')


def restart_service(service):
    if not CONTAINER:
        subprocess.Popen(['systemctl', 'restart', service])
    elif service == 'faerofm-panel':
        asyncio.get_running_loop().call_later(0.5, os.kill, os.getpid(), signal.SIGTERM)
    else:
        (Path('/control') / service).touch()


BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = Path(os.environ.get("FAEROFM_ROOT_DIR", BASE_DIR.parent))
CONFIG_DIR = ROOT_DIR / "config"
MEDIA_DIR = (ROOT_DIR / "media").resolve()
SITE_DIR = Path(os.environ.get("FAEROFM_SITE_DIR", "/var/www/fm.faero.top/site"))
DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
TEMPLATES_DIR = BASE_DIR / "templates"
PANEL_TEMPLATE_PATH = TEMPLATES_DIR / "panel.html"

LIBRARY_CACHE_FILE = DATA_DIR / "library.json"
HISTORY_CACHE_FILE = DATA_DIR / "history.json"
QUEUE_CACHE_FILE = DATA_DIR / "queue.json"
JINGLES_CACHE_FILE = DATA_DIR / "jingles.json"
STATS_CACHE_FILE = DATA_DIR / "stats.json"
ROTATION_CYCLE_FILE = DATA_DIR / "rotation_cycle.json"
CONFIG_FILE = CONFIG_DIR / "config.json"
LIQ_FILE = CONFIG_DIR / "radio.liq"

MUSIC_DIR = MEDIA_DIR / "Music"
JINGLES_DIR = MEDIA_DIR / "Jingles"
PODCASTS_DIR = MEDIA_DIR / "Podcasts"
if not MUSIC_DIR.is_dir():
    raise RuntimeError("Radio media directory is missing")
SITE_COVERS_DIR = SITE_DIR / "cache/covers"
DEFAULT_COVER_PATH = SITE_DIR / "files/Cover.png" if CONTAINER else BASE_DIR / "Cover.png"
if not DEFAULT_COVER_PATH.exists():
    DEFAULT_COVER_PATH = SITE_DIR / "files/Cover.png"

TELNET_HOST = "127.0.0.1"
TELNET_PORT = 8004
ICECAST_STATUS_URL = "http://127.0.0.1:8000/status-json.xsl"
ICECAST_ADMIN_URL = "http://127.0.0.1:8000/admin"
LIQUIDSOAP_LOG_FILE = Path("/var/log/faerofm/liquidsoap.log")
ICECAST_LOG_FILE = Path("/var/log/icecast2/error.log")
SITE_REQUESTS_LOG = SITE_DIR / "cache/requests_log.json"

FALLBACK_SVG_COVER = f"""<svg xmlns="http://www.w3.org/2000/svg" width="600" height="600" viewBox="0 0 600 600">
  <defs>
    <radialGradient id="grad" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#1c1c1c"/>
      <stop offset="100%" stop-color="#0a0a0a"/>
    </radialGradient>
    <radialGradient id="vinyl" cx="50%" cy="50%" r="50%">
      <stop offset="40%" stop-color="#111"/>
      <stop offset="50%" stop-color="#181818"/>
      <stop offset="70%" stop-color="#111"/>
      <stop offset="90%" stop-color="#1f1f1f"/>
      <stop offset="100%" stop-color="#080808"/>
    </radialGradient>
  </defs>
  <rect width="600" height="600" fill="url(#grad)" rx="4"/>
  <circle cx="300" cy="300" r="230" fill="url(#vinyl)" stroke="#222" stroke-width="4"/>
  <circle cx="300" cy="300" r="190" fill="none" stroke="#2a2a2a" stroke-width="2"/>
  <circle cx="300" cy="300" r="150" fill="none" stroke="#2a2a2a" stroke-width="2"/>
  <circle cx="300" cy="300" r="95" fill="#fcc42e"/>
  <circle cx="300" cy="300" r="22" fill="#111"/>
  <text x="300" y="525" text-anchor="middle" fill="#fcc42e" font-family="'Roboto', sans-serif" font-size="28" font-weight="700" letter-spacing="3">{xml_escape(STATION)}</text>
  <text x="300" y="555" text-anchor="middle" fill="#dedbd2" font-family="'Roboto', sans-serif" font-size="15" font-weight="500">{xml_escape(os.getenv('FM_GENRE') or 'Radio')}</text>
</svg>"""

DEFAULT_SOUND_CONFIG = {
    "crossfade_duration": 4.5,
    "fade_in": 3.5,
    "fade_out": 4.0,
    "silence_threshold": -45.0,
    "silence_max_blank": 1.0,
    "compressor_threshold": -13.0,
    "compressor_ratio": 2.0,
    "compressor_gain": 1.5,
    "limiter_threshold": -1.0,
    "jingle_enabled": True,
    "jingle_interval": 4
}

class RadioController:
    def __init__(self):
        self.scan_lock = asyncio.Lock()
        self.library_revision = 0
        self.library: List[Dict[str, Any]] = []
        self.library_by_id: Dict[str, Dict[str, Any]] = {}
        self.history: List[Dict[str, Any]] = []
        self.jingles: List[Dict[str, Any]] = []
        self.queue: List[Dict[str, Any]] = []
        self.track_stats: Dict[str, Dict[str, Any]] = {}
        self.rotation_order: List[str] = []
        self.rotation_played = set()
        self.current_on_air_rid: Optional[str] = None
        self.current_on_air_path: Optional[str] = None
        # Paths already handed to Liquidsoap but not yet observed at the output.
        self.inflight_paths = set()
        self.no_on_air_since: Optional[float] = None
        self.next_empty_queue_refill = 0.0
        self.last_track_id: Optional[str] = None
        self.last_real_song: Optional[Dict[str, Any]] = None
        self.last_real_song_duration: float = 180.0
        self.now_playing_cache: Dict[str, Any] = {}
        self.listeners: int = 0
        self.listener_peak: int = 0
        self.tracks_since_jingle: int = 0
        self.last_jingle_timestamp: float = 0.0
        self.last_pushed_path: Optional[str] = None
        self.last_icecast_track_id: Optional[str] = None
        self.sound_config: Dict[str, Any] = dict(DEFAULT_SOUND_CONFIG)
        self.load_cache()

    def get_track_stats(self, path: str) -> Dict[str, Any]:
        p = str(path or "").strip()
        if not p:
            return {"play_count": 0, "last_played_at": 0}
        if p in self.track_stats:
            return self.track_stats[p]
        fn = Path(p).name.lower()
        for k, v in self.track_stats.items():
            if Path(k).name.lower() == fn:
                return v
        default_stat = {"play_count": 0, "last_played_at": 0}
        self.track_stats[p] = default_stat
        return default_stat

    def record_track_play(self, path: str):
        if not path:
            return
        st = self.get_track_stats(path)
        st["play_count"] = int(st.get("play_count", 0)) + 1
        st["last_played_at"] = int(time.time())
        self.save_cache()

    def rotation_mark_played(self, path: str):
        if path and path in self.rotation_order:
            self.rotation_played.add(path)

    def rotation_prepare(self):
        """Keep a shuffled cycle across restarts and library rescans."""
        paths = list(dict.fromkeys(
            t["path"] for t in self.library
            if t.get("path") and Path(t["path"]).is_file()
        ))
        available = set(paths)
        self.rotation_order = [p for p in self.rotation_order if p in available]
        self.rotation_played.intersection_update(available)
        existing = set(self.rotation_order)
        added = [p for p in paths if p not in existing]
        random.shuffle(added)
        self.rotation_order.extend(added)
        if self.rotation_order and all(p in self.rotation_played for p in self.rotation_order):
            random.shuffle(self.rotation_order)
            self.rotation_played.clear()

    def send_telnet(self, cmd: str, timeout: float = 2.0) -> str:
        s = None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(timeout)
            s.connect((TELNET_HOST, TELNET_PORT))
            s.sendall(cmd.encode("utf-8") + b"\r\n")
            data = b""
            while True:
                chunk = s.recv(4096)
                if not chunk:
                    break
                data += chunk
                if b"END\r\n" in data or b"END\n" in data:
                    break
            try:
                s.sendall(b"quit\r\n")
            except Exception:
                pass
            return data.decode("utf-8", "ignore")
        except Exception as e:
            return f"ERROR: {e}\n"
        finally:
            if s is not None:
                s.close()

    def send_telnet_batch(self, commands: List[str], timeout: float = 2.0) -> Dict[str, str]:
        results = {}
        s = None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(timeout)
            s.connect((TELNET_HOST, TELNET_PORT))
            for cmd in commands:
                s.sendall(cmd.encode("utf-8") + b"\r\n")
                data = b""
                while True:
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                    if b"END\r\n" in data or b"END\n" in data:
                        break
                results[cmd] = data.decode("utf-8", "ignore")
            try:
                s.sendall(b"quit\r\n")
            except Exception:
                pass
        except OSError:
            logging.warning("Liquidsoap: потеряно соединение при опросе состояния")
        finally:
            if s is not None:
                s.close()
        return results

    def parse_metadata_output(self, raw: str) -> Dict[str, str]:
        meta = {}
        if not raw:
            return meta
        if re.search(r"(?m)^--- \d+ ---\s*$", raw):
            blocks = [b.strip() for b in re.split(r"(?m)^--- \d+ ---\s*$", raw) if b.strip()]
            target = blocks[-1] if blocks else ""
        else:
            target = raw

        for line in target.splitlines():
            line = line.strip()
            if not line or line.startswith("END") or line.startswith("ERROR"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                v = v.strip()
                if len(v) >= 2 and v.startswith('"') and v.endswith('"'):
                    v = v[1:-1]
                # Liquidsoap экранирует кавычки как \" — возвращаем нормальный вид
                v = v.replace('\\"', '"').replace('\\\\', '\\')
                meta[k.strip()] = v
        return meta

    def get_pending_requests(self) -> List[int]:
        res = self.send_telnet("requests.queue", timeout=1.0)
        return [int(t) for t in res.replace("END", "").replace("ERROR", "").split() if t.isdigit()]

    def has_pending_request(self) -> bool:
        return len(self.get_pending_requests()) > 0

    def get_pending_requests_count(self) -> int:
        return len(self.get_pending_requests())

    def get_pending_priority(self) -> List[int]:
        res = self.send_telnet("priority.queue", timeout=1.0)
        return [int(t) for t in res.replace("END", "").replace("ERROR", "").split() if t.isdigit()]

    def has_pending_priority(self) -> bool:
        return len(self.get_pending_priority()) > 0

    def get_pending_jingles(self) -> List[int]:
        res = self.send_telnet("jingles.queue", timeout=1.0)
        return [int(t) for t in res.replace("END", "").replace("ERROR", "").split() if t.isdigit()]

    def has_pending_jingle(self) -> bool:
        return len(self.get_pending_jingles()) > 0

    def skip(self) -> bool:
        return self.send_telnet("studio.skip").splitlines()[:1] == ["ok"]

    def drop_prepared_fallback(self, file_path: str) -> Optional[int]:
        path = str(file_path)
        if not path or any(char in path for char in "\r\n\0"):
            return None
        result = self.send_telnet(f"library.drop_pending {path}")
        first = result.splitlines()[:1]
        if not first:
            return None
        match = re.fullmatch(r"removed=(\d+)", first[0].strip())
        return int(match.group(1)) if match else None

    def push_request(self, file_path: str, artist: str = "", title: str = "", album: str = "") -> bool:
        try:
            clean_path = str(file_path).strip()
            if self.drop_prepared_fallback(clean_path) is None:
                return False
            safe_title = str(title).replace('"', '\\"')
            safe_artist = str(artist).replace('"', '\\"')
            safe_album = str(album).replace('"', '\\"')
            cmd = f'requests.push annotate:{automix_annotations(clean_path)}source="requests",title="{safe_title}",artist="{safe_artist}",album="{safe_album}":{clean_path}'
            res = self.send_telnet(cmd)
            return "ERROR" not in res and any(t.isdigit() for t in res.split())
        except Exception as e:
            print(f"Error pushing request: {e}")
            return False

    def push_priority(self, file_path: str, artist: str = "", title: str = "", album: str = "", is_jingle: bool = False, wait_ready: bool = False) -> str:
        try:
            clean_path = str(file_path).strip()
            safe_title = str(title).replace('"', '\\"')
            safe_artist = str(artist).replace('"', '\\"')
            safe_album = str(album).replace('"', '\\"')
            if is_jingle:
                cmd = f'priority.push annotate:type="jingle",source="jingles",liq_cross_duration="1.0",title="{safe_title or STATION}",artist="{STATION}":{clean_path}'
            else:
                if self.drop_prepared_fallback(clean_path) is None:
                    return ""
                cmd = f'priority.push annotate:{automix_annotations(clean_path)}source="priority",title="{safe_title}",artist="{safe_artist}",album="{safe_album}":{clean_path}'
            res = self.send_telnet(cmd)
            rids = [t for t in res.replace("END", "").replace("ERROR", "").split() if t.isdigit()]
            if not rids:
                return ""
            rid = rids[0]
            if wait_ready:
                for _ in range(40):  # Ждём до 800мс готовности декодера FFmpeg
                    meta = self.send_telnet(f"request.metadata {rid}", timeout=0.5)
                    if 'status="ready"' in meta or 'status="playing"' in meta:
                        break
                    time.sleep(0.02)
            return rid
        except Exception as e:
            print(f"Error pushing priority: {e}")
            return ""

    def push_jingle(self, jingle_id_or_path: Optional[str] = None, title: str = "", force: bool = False) -> bool:
        now = time.time()
        if not force:
            if now - self.last_jingle_timestamp < 90.0:
                return False
            if self.has_pending_jingle():
                return False

        if not self.jingles:
            self.scan_jingles()

        target_path = None
        target_title = title

        if not jingle_id_or_path:
            if self.jingles:
                chosen = random.choice(self.jingles)
                target_path = chosen.get("path")
                target_title = target_title or chosen.get("title", STATION)
        else:
            j_str = str(jingle_id_or_path).strip()
            for j in self.jingles:
                if j.get("id") == j_str or j.get("path") == j_str or j.get("filename") == j_str:
                    target_path = j.get("path")
                    target_title = target_title or j.get("title", STATION)
                    break
        if not target_path or not Path(target_path).exists():
            return False

        # Even a manual request must not enqueue another jingle while one is
        # pending or held by Liquidsoap. Unknown engine state fails closed.
        pending = self.send_telnet("jingles.queue", timeout=1.0)
        if pending.splitlines()[-1:] != ["END"] or pending.startswith("ERROR"):
            return False
        if any(token.isdigit() for token in pending.split()):
            return False
        for jingle in self.jingles:
            path = jingle.get("path")
            if path and self.track_delete_guard(str(path)) is not True:
                return False

        safe_title = str(target_title or STATION).replace('"', '\\"')
        cmd = f'jingles.push annotate:type="jingle",source="jingles",liq_cross_duration="1.0",title="{safe_title}",artist="{STATION}":{target_path}'
        res = self.send_telnet(cmd)
        rids = [t for t in res.replace("END", "").replace("ERROR", "").split() if t.isdigit()]
        ok = "ERROR" not in res and bool(rids)
        if ok:
            if force and rids:
                rid = rids[0]
                for _ in range(40):
                    meta = self.send_telnet(f"request.metadata {rid}", timeout=0.5)
                    if 'status="ready"' in meta or 'status="playing"' in meta:
                        break
                    time.sleep(0.02)
            self.last_jingle_timestamp = now
            self.tracks_since_jingle = 0
        return ok

    async def precache_queue_covers(self):
        try:
            for item in self.queue[:6]:
                artist = item.get("artist", "")
                title = item.get("title", "")
                if not artist or not title or artist.lower() in (STATION.lower(), ""):
                    continue
                cover_hash = hashlib.md5(f"{artist} - {title}".lower().encode("utf-8")).hexdigest()
                local_cover = SITE_COVERS_DIR / f"{cover_hash}.jpg"
                if not local_cover.exists() or local_cover.stat().st_size < 500:
                    await self.resolve_cover_url(artist, title, cover_hash)
        except Exception:
            pass

    def populate_queue(self):
        if not self.library:
            return
        need = 15 - len(self.queue)
        if need <= 0:
            return

        queued_paths = {str(it.get("path", "")).lower() for it in self.queue}
        queued_files = {Path(it.get("path", "")).name.lower() for it in self.queue}

        def normalize_artist(art: str) -> str:
            a = str(art or "").lower().strip()
            for sep in (" feat", " ft.", " ft ", ",", "&", "/", " vs", " featuring"):
                if sep in a:
                    a = a.split(sep)[0].strip()
            return a

        # Собираем артистов из очереди и восьми последних треков.
        recent_artists = set()
        for it in self.queue:
            a = normalize_artist(it.get("artist", ""))
            if a and a != STATION.lower():
                recent_artists.add(a)
        for h in self.history[:8]:
            s = h.get("song") or {}
            a = normalize_artist(s.get("artist", ""))
            if a and a != STATION.lower():
                recent_artists.add(a)

        cur_playing = str(self.current_on_air_path or "").lower()

        # Предпочитаем треки, которых нет среди последних 120 в истории.
        cooldown_paths = set()
        cooldown_files = set()
        cooldown_titles = set()
        for h in self.history[:120]:
            s = h.get("song") or {}
            hp = str(s.get("path") or "").lower()
            if hp:
                cooldown_paths.add(hp)
            hf = str(s.get("filename") or (Path(hp).name if hp else "")).lower()
            if hf:
                cooldown_files.add(hf)
            ht = f"{s.get('artist', '')} - {s.get('title', '')}".strip(" -").lower()
            if ht:
                cooldown_titles.add(ht)

        def is_valid_candidate(t: Dict[str, Any], check_artist: bool = True, check_cooldown: bool = True) -> bool:
            tp = str(t.get("path", "")).lower()
            tf = str(t.get("filename", "")).lower()
            tt = f"{t.get('artist', '')} - {t.get('title', '')}".strip(" -").lower()
            tart = normalize_artist(t.get("artist", ""))

            if not t.get("path") or not Path(t["path"]).is_file():
                return False
            if tp in queued_paths or tf in queued_files:
                return False
            if cur_playing and (tp == cur_playing or tf == Path(cur_playing).name.lower()):
                return False
            if check_cooldown and (tp in cooldown_paths or tf in cooldown_files or tt in cooldown_titles):
                return False
            if check_artist and tart and tart != STATION.lower() and tart in recent_artists:
                return False
            return True

        self.rotation_prepare()
        position = {path: i for i, path in enumerate(self.rotation_order)}
        candidates = [
            t for t in self.library
            if t.get("path") not in self.rotation_played
            and is_valid_candidate(t, check_artist=False, check_cooldown=False)
        ]
        candidates.sort(key=lambda t: position.get(t.get("path"), len(position)))

        # Never start another cycle while unplayed tracks are still queued.
        # Recently played tracks are avoided when alternatives exist, but may
        # be used at the end of a cycle rather than stalling the station.
        while len(self.queue) < 15 and candidates:
            chosen = next((t for t in candidates if is_valid_candidate(
                t, check_artist=True, check_cooldown=True)), None)
            if chosen is None:
                chosen = next((t for t in candidates if is_valid_candidate(
                    t, check_artist=False, check_cooldown=True)), candidates[0])
            candidates.remove(chosen)

            art_url = chosen.get("art") or f"/api/art?h={chosen.get('cover_hash', '')}&artist={urllib.parse.quote(chosen.get('artist', ''))}&title={urllib.parse.quote(chosen.get('title', ''))}"
            q_item = {
                "id": f"q_{uuid.uuid4().hex[:8]}",
                "request_id": chosen["request_id"],
                "media_id": chosen["request_id"],
                "title": chosen.get("title") or "Трек",
                "artist": chosen.get("artist") or STATION,
                "album": chosen.get("album") or "",
                "duration": chosen.get("duration", 180),
                "art": art_url,
                "path": chosen["path"],
                "filename": chosen.get("filename") or Path(chosen["path"]).name,
                "source": "Ротация медиатеки",
                "is_request": False,
                "cued_at": int(time.time()),
                "song": {
                    "id": chosen["request_id"],
                    "request_id": chosen["request_id"],
                    "title": chosen.get("title") or "Трек",
                    "artist": chosen.get("artist") or STATION,
                    "album": chosen.get("album") or "",
                    "art": art_url,
                    "path": chosen["path"],
                    "filename": chosen.get("filename") or Path(chosen["path"]).name
                }
            }
            self.queue.append(q_item)
            queued_paths.add(str(chosen["path"]).lower())
            queued_files.add(str(chosen.get("filename", "")).lower())
            art_norm = normalize_artist(chosen.get("artist", ""))
            if art_norm:
                recent_artists.add(art_norm)

        # Сохраняем пересобранную очередь и прогреваем обложки без «never awaited»
        try:
            self.save_cache()
        except Exception:
            pass
        try:
            _loop = asyncio.get_running_loop()
        except RuntimeError:
            _loop = None
        if _loop is not None:
            _loop.create_task(self.precache_queue_covers())

    def add_to_queue(self, track: Dict[str, Any], source: str = "Заказ слушателя", top: bool = True) -> Dict[str, Any]:
        q_item = {
            "id": f"q_{uuid.uuid4().hex[:8]}",
            "request_id": track["request_id"],
            "media_id": track["request_id"],
            "title": track.get("title") or "Трек",
            "artist": track.get("artist") or STATION,
            "album": track.get("album") or "",
            "duration": track.get("duration", 180),
            "art": track.get("art") or "/api/art?default=1",
            "path": track["path"],
            "source": source,
            "is_request": (source != "Ротация медиатеки"),
            "cued_at": int(time.time()),
            "song": {
                "id": track["request_id"],
                "title": track.get("title") or "Трек",
                "artist": track.get("artist") or STATION,
                "album": track.get("album") or "",
                "art": track.get("art") or "/api/art?default=1"
            }
        }
        if top:
            insert_idx = 0
            for i, it in enumerate(self.queue):
                if it.get("source") != "Ротация медиатеки":
                    insert_idx = i + 1
                else:
                    break
            self.queue.insert(insert_idx, q_item)
        else:
            self.queue.append(q_item)

        self.populate_queue()
        self.save_cache()
        return q_item

    def remove_from_queue(self, q_id: str) -> bool:
        idx = -1
        for i, it in enumerate(self.queue):
            if it["id"] == q_id or it.get("media_id") == q_id or it.get("request_id") == q_id:
                idx = i
                break
        if idx != -1:
            removed = self.queue.pop(idx)
            # Do not immediately reselect the removed track when refilling.
            # This advances the rotation cycle without recording a playback;
            # the track remains in the library for the next cycle.
            self.rotation_mark_played(removed.get("path"))
            self.populate_queue()
            self.save_cache()
            return True
        return False

    def move_queue_item(self, q_id: str, direction: str) -> bool:
        idx = -1
        for i, it in enumerate(self.queue):
            if it["id"] == q_id or it.get("media_id") == q_id or it.get("request_id") == q_id:
                idx = i
                break
        if idx == -1:
            return False

        if direction == "up" and idx > 0:
            self.queue[idx], self.queue[idx - 1] = self.queue[idx - 1], self.queue[idx]
            self.reconcile_waiting_track()
            self.save_cache()
            return True
        elif direction == "down" and idx < len(self.queue) - 1:
            self.queue[idx], self.queue[idx + 1] = self.queue[idx + 1], self.queue[idx]
            self.reconcile_waiting_track()
            self.save_cache()
            return True
        return False

    def reorder_queue(self, order_ids: List[str]) -> bool:
        if not order_ids or not self.queue:
            return False

        id_map = {}
        for it in self.queue:
            id_map[it["id"]] = it
            if it.get("media_id"):
                id_map[it["media_id"]] = it
            if it.get("request_id"):
                id_map[it["request_id"]] = it

        new_queue = []
        seen = set()

        for qid in order_ids:
            item = id_map.get(qid)
            if item and item["id"] not in seen:
                new_queue.append(item)
                seen.add(item["id"])

        for it in self.queue:
            if it["id"] not in seen:
                new_queue.append(it)
                seen.add(it["id"])

        self.queue = new_queue
        self.reconcile_waiting_track()
        self.save_cache()
        return True

    def reconcile_waiting_track(self) -> None:
        """Discard stale waiting audio after a queue edit, never skip the decoder."""
        if not self.queue:
            return
        pending = self.get_pending_requests()
        if not pending:
            return
        paths = {}
        for rid in pending:
            meta = self.parse_metadata_output(self.send_telnet(f"request.metadata {rid}", timeout=0.5))
            if not meta.get("filename"):
                return
            paths[str(rid)] = meta["filename"]
        if paths[str(pending[0])] == self.queue[0].get("path"):
            return
        if self.send_telnet("requests.clear_pending").splitlines()[:1] != ["ok"]:
            return
        active = self.send_telnet("request.on_air", timeout=0.5)
        if active.splitlines()[-1:] == ["END"] and not active.startswith("ERROR"):
            active_ids = set(active.split())
            for rid, path in paths.items():
                if rid not in active_ids:
                    self.inflight_paths.discard(path)

    def refresh_inflight_paths(self) -> bool:
        """Forget only paths no longer held by Liquidsoap or the audible output."""
        if not self.inflight_paths:
            return True
        alive = self.send_telnet("request.all", timeout=1.0)
        if alive.splitlines()[-1:] != ["END"] or alive.startswith("ERROR"):
            return False
        active_paths = set()
        for rid in (token for token in alive.split() if token.isdigit()):
            meta = self.parse_metadata_output(self.send_telnet(f"request.metadata {rid}", timeout=1.0))
            path = meta.get("filename")
            if not path:
                # A request may still be resolving; don't guess its identity.
                return False
            active_paths.add(path)
        if self.current_on_air_path:
            active_paths.add(self.current_on_air_path)
        self.inflight_paths.intersection_update(active_paths)
        return True

    def play_now_from_queue(self, q_id: str) -> bool:
        target = next((item for item in self.queue
                       if q_id in (item.get("id"), item.get("media_id"), item.get("request_id"))),
                      self.library_by_id.get(q_id))
        if not target:
            return False
        path = target["path"]
        if path == self.current_on_air_path or self.get_pending_priority():
            return False
        if not self.refresh_inflight_paths():
            return False
        if path in self.inflight_paths:
            # Skip only when the track is waiting, never when already decoding.
            pending = self.get_pending_requests()
            if not pending:
                return False
            metadata = self.parse_metadata_output(self.send_telnet(f"request.metadata {pending[0]}"))
            return metadata.get("filename") == path and self.skip()
        rid = self.push_priority(path, artist=target.get("artist", ""),
                                 title=target.get("title", ""), album=target.get("album", ""),
                                 wait_ready=True)
        if not rid:
            return False
        self.inflight_paths.add(path)
        # Output metadata commits history, counters and queue removal once audible.
        active = self.send_telnet("request.on_air")
        return rid in active.split() or self.skip()

    def shuffle_queue(self) -> None:
        orders = [it for it in self.queue if it.get("source") != "Ротация медиатеки"]
        rot = [it for it in self.queue if it.get("source") == "Ротация медиатеки"]
        random.shuffle(rot)
        self.queue = orders + rot
        self.reconcile_waiting_track()
        self.last_pushed_path = None
        self.save_cache()

    def clear_queue_orders(self) -> None:
        self.queue = [it for it in self.queue if it.get("source") == "Ротация медиатеки"]
        self.populate_queue()
        self.last_pushed_path = None
        self.save_cache()

    def clear_queue(self) -> bool:
        """Clear pending requests without skipping the playing source."""
        req_result = self.send_telnet("requests.clear_pending")
        prio_result = self.send_telnet("priority.clear_pending")
        if req_result.splitlines()[:1] != ["ok"] or prio_result.splitlines()[:1] != ["ok"]:
            return False
        # Defer the old selection without counting unheard songs as played.
        previous = {item.get("path") for item in self.queue}
        random.shuffle(self.rotation_order)
        self.rotation_order.sort(key=lambda path: path in previous)
        self.queue = []
        self.last_pushed_path = None
        self.refresh_inflight_paths()
        self.populate_queue()
        self.save_cache()
        return bool(self.queue)

    def reload_library_in_engine(self):
        self.send_telnet("library.reload")

    def music_snapshot(self):
        """Return a change fingerprint; do not treat an inaccessible disk as empty."""
        def raise_walk_error(error):
            raise error
        if not MUSIC_DIR.is_dir():
            raise OSError("Music directory is unavailable")
        files = []
        for root, dirs, names in os.walk(MUSIC_DIR, onerror=raise_walk_error):
            dirs[:] = [d for d in dirs if d.lower() != "jingles"]
            for name in names:
                path = Path(root) / name
                if path.suffix.lower() not in (".mp3", ".flac", ".m4a", ".ogg", ".wav"):
                    continue
                stat = path.stat()
                files.append((str(path), stat.st_size, stat.st_mtime_ns))
        return tuple(sorted(files))

    async def refresh_library_after_external_change(self):
        if not await self.rescan(allow_empty=False):
            logging.warning("FaeroFM: automatic library scan found no tracks; not changing the queue")
            return False
        self.rotation_prepare()
        old_queue = self.queue
        self.queue = [item for item in old_queue
                      if not item.get("path") or Path(item["path"]).is_file()]
        changed = len(self.queue) != len(old_queue)
        missing_inflight = {
            item.get("path") for item in old_queue
            if item.get("path") in self.inflight_paths and not Path(item["path"]).is_file()
        }
        if missing_inflight:
            result = self.send_telnet("requests.clear_pending")
            if result.splitlines()[:1] == ["ok"]:
                self.inflight_paths.difference_update(missing_inflight - {self.current_on_air_path})
            else:
                logging.warning("FaeroFM: could not clear unavailable pending tracks")
        self.populate_queue()
        if changed:
            # This clears only waiting requests, never skips the audible track.
            self.reconcile_waiting_track()
        await asyncio.to_thread(self.reload_library_in_engine)
        self.save_cache()
        return True

    async def start_automix_analysis_if_idle(self):
        """Schedule the existing low-priority analyzer, without waiting for it."""
        if CONTAINER:
            task = getattr(self, '_analyzer', None)
            if task is not None and task.returncode is None:
                return False
            self._analyzer = await asyncio.create_subprocess_exec(
                'nice', '-n', '10', sys.executable, str(BASE_DIR / 'automix.py'),
                stdout=asyncio.subprocess.DEVNULL)
            return True
        check = await asyncio.create_subprocess_exec(
            "systemctl", "is-active", "--quiet", "faerofm-automix-analyze.service",
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        status = await check.wait()
        if status == 0:
            return False
        if status != 3:
            logging.warning("FaeroFM: cannot check automix analyzer (status %s)", status)
            return False
        start = await asyncio.create_subprocess_exec(
            "systemctl", "start", "--no-block", "faerofm-automix-analyze.service",
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        if await start.wait() != 0:
            logging.warning("FaeroFM: cannot start automix analyzer")
            return False
        return True

    async def watch_music_library(self):
        """Rescan only after two identical snapshots, so active copies can settle."""
        previous = None
        applied = None
        analysis_pending = False
        while True:
            try:
                snapshot = await asyncio.to_thread(self.music_snapshot)
                if snapshot and snapshot == previous and snapshot != applied:
                    if await self.refresh_library_after_external_change():
                        applied = snapshot
                        analysis_pending = True
                previous = snapshot
                if analysis_pending and await self.start_automix_analysis_if_idle():
                    analysis_pending = False
            except Exception:
                logging.exception("FaeroFM: automatic library check failed")
                previous = None
            await asyncio.sleep(20.0)

    async def rescan(self, allow_empty=True):
        # Only parse files in the worker. Publish both indexes together on the event loop.
        async with self.scan_lock:
            while True:
                revision = self.library_revision
                try:
                    tracks = await asyncio.to_thread(self.read_library)
                except FileNotFoundError:
                    if revision != self.library_revision:
                        continue
                    raise
                if revision == self.library_revision:
                    break
            if not tracks and not allow_empty:
                return False
            self.apply_library(tracks)
            return True

    def scan_library(self):
        self.apply_library(self.read_library())

    @staticmethod
    def read_library():
        if not MUSIC_DIR.is_dir():
            raise OSError("Music directory is unavailable")
        tracks = []
        supported = (".mp3", ".flac", ".m4a", ".ogg", ".wav")
        for root, dirs, files in os.walk(MUSIC_DIR):
            dirs[:] = [d for d in dirs if d.lower() != "jingles"]
            for file in sorted(files):
                p = Path(root) / file
                if p.suffix.lower() in supported:
                    rel_path = str(p.relative_to(MUSIC_DIR))
                    file_id = hashlib.md5(rel_path.encode("utf-8")).hexdigest()

                    artist = ""
                    title = ""
                    album = ""
                    year = ""
                    duration = 0

                    if MutagenFile:
                        try:
                            mf = MutagenFile(str(p), easy=True)
                            if mf is not None and mf.info:
                                duration = int(mf.info.length)
                            if mf is not None and p.suffix.lower() == ".wav":
                                tags = mf.tags or {}
                                artist = str(tags.get("TPE1", ""))
                                title = str(tags.get("TIT2", ""))
                                album = str(tags.get("TALB", ""))
                                year = str(tags.get("TDRC", ""))[:4]
                            elif mf is not None:
                                if "artist" in mf and mf["artist"]:
                                    artist = mf["artist"][0]
                                if "title" in mf and mf["title"]:
                                    title = mf["title"][0]
                                if "album" in mf and mf["album"]:
                                    album = mf["album"][0]
                                if "date" in mf and mf["date"]:
                                    year = mf["date"][0][:4]
                        except Exception:
                            pass

                    if not artist and not title:
                        stem = p.stem
                        if " - " in stem:
                            parts = stem.split(" - ", 1)
                            artist = parts[0].strip()
                            title = parts[1].strip()
                        else:
                            title = stem

                    if not artist:
                        artist = STATION

                    display_text = f"{artist} - {title}".strip(" -")
                    art_hash = hashlib.md5(f"{artist.lower().strip()} - {title.lower().strip()}".encode()).hexdigest()

                    tracks.append({
                        "request_id": file_id,
                        "request_url": f"/api/station/1/request/{file_id}",
                        "song": {
                            "id": file_id,
                            "text": display_text,
                            "artist": artist,
                            "title": title,
                            "album": album,
                            "genre": "Retro Web Radio",
                            "art": f"/api/art?h={art_hash}&artist={urllib.parse.quote(artist)}&title={urllib.parse.quote(title)}",
                            "custom_fields": {"year": year}
                        },
                        "text": display_text,
                        "artist": artist,
                        "title": title,
                        "album": album,
                        "year": year,
                        "duration": duration,
                        "path": str(p),
                        "filename": p.name,
                        "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
                        "format": p.suffix.upper().lstrip(".")
                    })

        return tracks

    def apply_library(self, tracks):
        atomic_write_json(LIBRARY_CACHE_FILE, tracks)
        self.library = tracks
        self.library_by_id = {t["request_id"]: t for t in tracks}

    def scan_jingles(self):
        self.jingles = self.read_jingles()
        try:
            atomic_write_json(JINGLES_CACHE_FILE, self.jingles)
        except OSError:
            logging.exception("Failed to save jingle cache")

    async def rescan_jingles(self):
        async with self.scan_lock:
            self.jingles = await asyncio.to_thread(self.read_jingles)
            await asyncio.to_thread(atomic_write_json, JINGLES_CACHE_FILE, self.jingles)

    @staticmethod
    def read_jingles():
        j_list = []
        supported = (".mp3", ".flac", ".m4a", ".ogg", ".wav")
        if JINGLES_DIR.exists():
            for p in sorted(JINGLES_DIR.iterdir()):
                if p.is_file() and p.suffix.lower() in supported:
                    jid = hashlib.md5(p.name.encode("utf-8")).hexdigest()
                    duration = 0
                    title = p.stem
                    artist = STATION
                    if MutagenFile:
                        try:
                            mf = MutagenFile(str(p), easy=True)
                            if mf is not None and mf.info:
                                duration = int(mf.info.length)
                            if mf is not None:
                                if "title" in mf and mf["title"]:
                                    title = mf["title"][0]
                                if "artist" in mf and mf["artist"]:
                                    artist = mf["artist"][0]
                        except Exception:
                            pass
                    j_list.append({
                        "id": jid,
                        "filename": p.name,
                        "path": str(p),
                        "title": title,
                        "artist": artist,
                        "duration": duration,
                        "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
                        "format": p.suffix.upper().lstrip(".")
                    })
        return j_list

    def edit_track_tags(self, track_id: str, new_title: str, new_artist: str, new_album: str, new_year: str) -> bool:
        item = self.library_by_id.get(track_id)
        if not item or not Path(item["path"]).exists():
            return False

        try:
            p = Path(item["path"])
            if not MutagenFile:
                return False
            mf = MutagenFile(str(p), easy=True)
            if mf is None:
                return False
            if p.suffix.lower() == ".wav":
                if mf.tags is None:
                    mf.add_tags()
                for key, frame, value in (
                    ("TIT2", TIT2, new_title), ("TPE1", TPE1, new_artist),
                    ("TALB", TALB, new_album), ("TDRC", TDRC, new_year),
                ):
                    mf.tags.delall(key)
                    if value:
                        mf.tags.add(frame(encoding=3, text=[value]))
                mf.save()
            else:
                if mf.tags is None:
                    mf.add_tags()
                mf["title"] = [new_title]
                mf["artist"] = [new_artist]
                mf["album"] = [new_album]
                if new_year:
                    mf["date"] = [new_year]
                elif "date" in mf:
                    del mf["date"]
                mf.save()

            item["title"] = new_title
            item["artist"] = new_artist
            item["album"] = new_album
            item["year"] = new_year
            item["text"] = f"{new_artist} - {new_title}".strip(" -")
            item["song"]["title"] = new_title
            item["song"]["artist"] = new_artist
            item["song"]["album"] = new_album
            item["song"]["text"] = item["text"]
            item["song"]["custom_fields"]["year"] = new_year
            self.library_revision += 1

            self.save_cache()
            return True
        except Exception as e:
            print(f"Error editing tags for {track_id}: {e}")
            return False

    def delete_track(self, track_id: str) -> bool:
        item = self.library_by_id.get(track_id)
        if not item:
            return False
        try:
            p = Path(item["path"])
            if p.exists():
                p.unlink()
            self.library = [it for it in self.library if it["request_id"] != track_id]
            self.library_by_id.pop(track_id, None)
            self.library_revision += 1
            self.queue = [it for it in self.queue if it.get("path") != str(p)]
            self.save_cache()
            self.reload_library_in_engine()
            return True
        except Exception as e:
            print(f"Error deleting track {track_id}: {e}")
            return False

    def track_delete_guard(self, path: str) -> Optional[bool]:
        """Reject removal of files held by Liquidsoap; None means state unknown."""
        if path == self.current_on_air_path or path in self.inflight_paths:
            return False
        alive = self.send_telnet("request.all", timeout=1.0)
        if alive.splitlines()[-1:] != ["END"] or alive.startswith("ERROR"):
            return None
        for rid in (token for token in alive.split() if token.isdigit()):
            result = self.send_telnet(f"request.metadata {rid}", timeout=1.0)
            if result.splitlines()[-1:] != ["END"] or result.startswith("ERROR"):
                return None
            metadata = self.parse_metadata_output(result)
            filename = metadata.get("filename")
            if not filename:
                return None
            if filename == path:
                return False
        return True

    def delete_jingle(self, jingle_id: str) -> bool:
        target = None
        for j in self.jingles:
            if j["id"] == jingle_id:
                target = j
                break
        if not target:
            return False
        try:
            p = Path(target["path"])
            if p.exists():
                p.unlink()
            self.scan_jingles()
            return True
        except Exception as e:
            print(f"Error deleting jingle: {e}")
            return False

    def load_cache(self):
        if LIBRARY_CACHE_FILE.exists():
            try:
                data = json.loads(LIBRARY_CACHE_FILE.read_text(encoding="utf-8"))
                for t in data:
                    t_id = t.get("request_id") or t.get("id") or ""
                    t["request_id"] = t_id
                    t["id"] = t_id
                    art_hash = t.get("cover_hash") or hashlib.md5(f"{t.get('artist', '').lower().strip()} - {t.get('title', '').lower().strip()}".encode()).hexdigest()
                    t["cover_hash"] = art_hash
                    art_url = t.get("art") or f"/api/art?h={art_hash}&artist={urllib.parse.quote(t.get('artist', ''))}&title={urllib.parse.quote(t.get('title', ''))}"
                    t["art"] = art_url
                    if "song" not in t or not isinstance(t["song"], dict):
                        t["song"] = {
                            "id": t_id,
                            "text": t.get("text") or f"{t.get('artist', '')} - {t.get('title', '')}".strip(" -"),
                            "artist": t.get("artist", ""),
                            "title": t.get("title", ""),
                            "album": t.get("album", ""),
                            "genre": "Retro Web Radio",
                            "art": art_url,
                            "custom_fields": {"year": t.get("year", "")}
                        }
                self.library = data
                self.library_by_id = {item["request_id"]: item for item in data}
            except Exception:
                pass

        if HISTORY_CACHE_FILE.exists():
            try:
                self.history = json.loads(HISTORY_CACHE_FILE.read_text(encoding="utf-8"))
            except Exception:
                self.history = []

        if QUEUE_CACHE_FILE.exists():
            try:
                self.queue = json.loads(QUEUE_CACHE_FILE.read_text(encoding="utf-8"))
            except Exception:
                self.queue = []

        if JINGLES_CACHE_FILE.exists():
            try:
                self.jingles = json.loads(JINGLES_CACHE_FILE.read_text(encoding="utf-8"))
            except Exception:
                self.jingles = []

        if STATS_CACHE_FILE.exists():
            try:
                self.track_stats = json.loads(STATS_CACHE_FILE.read_text(encoding="utf-8"))
            except Exception:
                self.track_stats = {}

        if ROTATION_CYCLE_FILE.exists():
            try:
                cycle = json.loads(ROTATION_CYCLE_FILE.read_text(encoding="utf-8"))
                if isinstance(cycle.get("order"), list) and isinstance(cycle.get("played"), list):
                    self.rotation_order = [p for p in cycle["order"] if isinstance(p, str)]
                    self.rotation_played = {p for p in cycle["played"] if isinstance(p, str)}
            except (OSError, ValueError, AttributeError, TypeError):
                logging.exception("FaeroFM: failed to load rotation cycle")

        if CONFIG_FILE.exists():
            try:
                self.sound_config.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
            except Exception:
                pass

        if not self.library:
            self.scan_library()
        if not self.jingles:
            self.scan_jingles()
        self.rotation_prepare()
        self.populate_queue()

    def save_cache(self):
        for path, value in (
            (LIBRARY_CACHE_FILE, self.library),
            (HISTORY_CACHE_FILE, self.history),
            (QUEUE_CACHE_FILE, self.queue),
            (STATS_CACHE_FILE, self.track_stats),
            (ROTATION_CYCLE_FILE, {"order": self.rotation_order, "played": list(self.rotation_played)}),
            (CONFIG_FILE, self.sound_config),
            (JINGLES_CACHE_FILE, self.jingles),
        ):
            try:
                atomic_write_json(path, value)
            except Exception:
                logging.exception("FaeroFM: failed to save %s", path)

    def generate_radio_liq(self):
        c = self.sound_config
        xfade = float(c.get("crossfade_duration", 4.5))
        fin = float(c.get("fade_in", 3.5))
        fout = float(c.get("fade_out", 4.0))
        comp_thresh = float(c.get("compressor_threshold", -13.0))
        comp_gain = float(c.get("compressor_gain", 1.5))
        comp_ratio = float(c.get("compressor_ratio", 2.0))
        limit_thresh = float(c.get("limiter_threshold", -1.0))

        liq_content = f"""# Generated by FaeroFM
settings.init.allow_root.set(true)
settings.log.file.path.set("/var/log/faerofm/liquidsoap.log")
settings.log.level.set(2)

settings.server.telnet.set(true)
settings.server.telnet.bind_addr.set("127.0.0.1")
settings.server.telnet.port.set(8004)

music_dir = "{MUSIC_DIR}"

# 1. Jingles queue (station sweepers and ID)
jingle_queue = request.queue()

# 2. Priority queue (instant manual 'Play Now' tracks)
priority_queue = request.queue()

# 3. Request queue (user orders and scheduled tracks in rotation)
req_queue = request.queue()

# Liquidsoap 2.3's stdlib resets the interactive names to request.queue.
source.set_id(jingle_queue, "jingles")
source.set_id(priority_queue, "priority")
source.set_id(req_queue, "requests")

# Clear waiting requests without skipping the currently playing track.
def clear_requests_pending(_) =
  req_queue.set_queue([])
  "ok"
end
def clear_priority_pending(_) =
  priority_queue.set_queue([])
  "ok"
end
req_queue.register_command(description="Clear waiting requests", "clear_pending", clear_requests_pending)
priority_queue.register_command(description="Clear waiting priority tracks", "clear_pending", clear_priority_pending)

# 4. Main Music Library (fallback if request queue is empty)
recent_tracks = ref([])
max_recent = 60

def check_no_repeat(r) =
  uri = request.uri(r)
  if string.contains(substring="/Jingles/", uri) or string.contains(substring="/jingles/", uri) then
    false
  elsif list.mem(uri, recent_tracks()) then
    false
  else
    true
  end
end

library = playlist(music_dir, mode="randomize", reload_mode="never")
source.set_id(library, "library")
def decoder_ids(_) =
  active = [jingle_queue.current(), priority_queue.current(), req_queue.current(), library.current()]
  ids = list.filter_map(fun (r) -> if null.defined(r) then string(request.id(null.get(r))) else null() end, active)
  string.concat(separator=" ", ids)
end
server.register(namespace="request", "on_air", decoder_ids)
def drop_library_pending(uri) =
  queued = library.queue()
  removed = list.filter(fun (r) -> request.uri(r) == uri, queued)
  if list.length(removed) > 0 then
    library.set_queue(list.filter(fun (r) -> request.uri(r) != uri, queued))
    list.iter(fun (r) -> request.destroy(r), removed)
  end
  "removed=#{{list.length(removed)}}"
end
library.register_command(description="Remove a waiting URI", "drop_pending", drop_library_pending)
library.on_track(fun (m) -> begin
  uri = m["filename"]
  if uri != "" then
    recent_tracks := list.prefix(max_recent, [uri, ...recent_tracks()])
  end
end)

# Fallback order: jingles > priority > request queue > library playlist
radio = fallback(track_sensitive=true, [jingle_queue, priority_queue, req_queue, library])
def skip_decoder(_) =
  radio.skip()
  "ok"
end
server.register(namespace="studio", "skip", skip_decoder)

# Equal-power crossfade
def is_jingle_track(m) =
  m["type"] == "jingle" or
  m["source"] == "jingles" or
  string.contains(substring="/Jingles/", m["filename"]) or
  string.contains(substring="/jingles/", m["filename"]) or
  string.contains(substring="/Jingles/", m["initial_uri"]) or
  string.contains(substring="/jingles/", m["initial_uri"])
end

def smart_transition(a, b) =
  is_jingle_a = is_jingle_track(a.metadata)
  is_jingle_b = is_jingle_track(b.metadata)

  if is_jingle_a and not is_jingle_b then
    # Jingle -> Music
    add(normalize=false, [
      fade.in(duration=1.2, type="sin", b.source),
      fade.out(duration=0.5, type="sin", a.source)
    ])
  elsif not is_jingle_a and is_jingle_b then
    # Music -> Jingle
    add(normalize=false, [
      fade.out(duration=1.8, type="sin", a.source),
      fade.in(duration=0.3, type="sin", b.source)
    ])
  else
    # Music -> music: logarithmic fades reduce the middle-level dip.
    add(normalize=false, [
      fade.in(duration={fin:.1f}, type="log", b.source),
      fade.out(duration={fout:.1f}, type="log", a.source)
    ])
  end
end

%include "{BASE_DIR}/automix.liq"
radio = cross(duration={xfade:.1f}, automix_transition, radio)

# Map metadata: strip metadata for station jingles
def filter_jingle_meta(m) =
  if is_jingle_track(m) then
    []
  else
    m
  end
end

# Broadcast Sound Processor
radio = compress(threshold={comp_thresh:.1f}, ratio={comp_ratio:.2f}, attack=35.0, release=300.0, gain={comp_gain:.1f}, radio)
radio = limit(threshold={limit_thresh:.1f}, attack=15.0, release=120.0, radio)

# MP3 encoding headroom (-3 dB)
radio = amplify(override="", 0.7079457844, radio)

# Audio Buffer
radio = buffer(id="engine_buffer", buffer=4.0, max=15.0, radio)

# Capture internal metadata after buffering, before filtering for Icecast.
studio_meta = ref("{{}}")
def capture_track(m) =
  studio_meta := json.stringify(compact=true, {{
    rid=m["rid"], filename=m["filename"], initial_uri=m["initial_uri"],
    artist=m["artist"], title=m["title"], album=m["album"],
    source=m["source"], type=m["type"], on_air_timestamp=time()
  }})
end
radio.on_metadata(capture_track)
server.register(namespace="studio", "metadata", fun (_) -> studio_meta())
radio = metadata.map(update=false, strip=true, filter_jingle_meta, radio)

# Safe fallback against empty silence
radio = mksafe(id="faerofm_stream", radio)

# Output directly to Icecast2
output.icecast(
  id="FaeroFM",
  %mp3(bitrate={int(os.getenv("FM_BITRATE") or 192)}),
  host="127.0.0.1",
  port=8000,
  password="{ICECAST_SOURCE_PASS}",
  mount="/radio.mp3",
  name="{os.getenv('FM_ICY_NAME') or STATION}",
  description="{DESCRIPTION}",
  url="{SITE_URL}",
  genre="{os.getenv('FM_GENRE') or 'Radio'}",
  radio
)
"""
        # This generated file contains the Icecast source password. Never
        # create it with the process's potentially permissive default umask.
        fd, temporary = tempfile.mkstemp(prefix=".radio.", dir=LIQ_FILE.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(liq_content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, LIQ_FILE)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    async def fetch_detailed_listeners(self) -> List[Dict[str, Any]]:
        try:
            auth_header = {"Authorization": "Basic " + base64.b64encode(f"{ICECAST_ADMIN_USER}:{ICECAST_ADMIN_PASS}".encode()).decode("ascii")}
            async with ClientSession(headers=auth_header) as session:
                async with session.get(f"{ICECAST_ADMIN_URL}/listclients?mount=/radio.mp3", timeout=2.0) as resp:
                    if resp.status == 200:
                        text = await resp.text()
                        root = ET.fromstring(text)
                        clients = []
                        for l in root.findall(".//listener"):
                            lid = l.findtext("ID", "")
                            ip = l.findtext("IP", "")
                            if not ip or ip in ("127.0.0.1", "::1", "localhost"):
                                continue
                            ua = l.findtext("UserAgent", "")
                            ip, ua = listener_identity(ip, ua)
                            conn = int(l.findtext("Connected", "0"))
                            net_type = await asyncio.to_thread(resolve_ip_location, ip)
                            clients.append({
                                "id": lid,
                                "ip": ip,
                                "network": net_type,
                                "user_agent": ua,
                                "connected": conn,
                                "connected_str": f"{conn // 60} мин {conn % 60} сек" if conn >= 60 else f"{conn} сек"
                            })
                        return clients
                    raise RuntimeError(f"Icecast listclients: HTTP {resp.status}")
        except Exception as exc:
            raise RuntimeError("Не удалось получить список подключений Icecast") from exc

    async def kick_listener(self, client_id: str) -> bool:
        try:
            token = base64.b64encode(f"{ICECAST_ADMIN_USER}:{ICECAST_ADMIN_PASS}".encode()).decode("ascii")
            async with ClientSession(headers={"Authorization": "Basic " + token}) as session:
                async with session.get(f"{ICECAST_ADMIN_URL}/killclient?mount=/radio.mp3&id={client_id}", timeout=2.0) as resp:
                    return resp.status == 200
        except Exception:
            return False

    async def resolve_cover_url(self, artist: str, title: str, cover_hash: str) -> str:
        default_url = f"{SITE_URL}/files/Cover.png"
        if not artist or not title or artist.lower() in (STATION.lower(), ""):
            return default_url

        local_cover = SITE_COVERS_DIR / f"{cover_hash}.jpg"
        if local_cover.exists() and local_cover.stat().st_size > 500:
            return f"{SITE_URL}/cache/covers/{cover_hash}.jpg"

        query = f"{re.split(r'[,;]', artist, maxsplit=1)[0].strip()} {title}".strip()
        url = f"https://itunes.apple.com/search?term={urllib.parse.quote(query)}&entity=song&limit=1"
        try:
            async with ClientSession() as session:
                async with session.get(url, timeout=2.5, headers={"User-Agent": "FaeroFM/2.5"}) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if data.get("resultCount", 0) > 0:
                            art_url = data["results"][0].get("artworkUrl100", "").replace("100x100bb", "600x600bb")
                            if art_url:
                                async with session.get(art_url, timeout=3.0, headers={"User-Agent": "FaeroFM/2.5"}) as img_resp:
                                    if img_resp.status == 200:
                                        img_bytes = await img_resp.read()
                                        if len(img_bytes) > 500:
                                            try:
                                                SITE_COVERS_DIR.mkdir(parents=True, exist_ok=True)
                                                local_cover.write_bytes(img_bytes)
                                                cached_url = f"{SITE_URL}/cache/covers/{cover_hash}.jpg"

                                                return cached_url
                                            except Exception:
                                                pass
        except Exception:
            pass

        return default_url

    async def sync_icecast_and_playlists(self, song: Dict[str, Any]):
        try:
            artist = song.get("artist") or STATION
            title = song.get("title") or "Прямой Эфир"
            is_station = artist.lower() in (STATION.lower(), "") or title.lower() in (STATION.lower(), "прямой эфир", "загрузка эфира...")
            cover_hash = hashlib.md5(f"{artist} - {title}".lower().encode("utf-8")).hexdigest()

            if is_station:
                cover_url = f"{SITE_URL}/files/Cover.png"
                song_str = STATION
            else:
                local_cover = SITE_COVERS_DIR / f"{cover_hash}.jpg"
                if local_cover.exists() and local_cover.stat().st_size > 500:
                    cover_url = f"{SITE_URL}/cache/covers/{cover_hash}.jpg"
                else:
                    cover_url = f"{SITE_URL}/files/Cover.png"
                    asyncio.create_task(self.resolve_cover_url(artist, title, cover_hash))

                song_str = f"{artist} - {title}".strip(" -")

            # 1. Update Icecast stream metadata immediately
            try:
                auth_header = {"Authorization": "Basic " + base64.b64encode(f"{ICECAST_ADMIN_USER}:{ICECAST_ADMIN_PASS}".encode()).decode("ascii")}
                q_song = urllib.parse.quote(song_str)
                q_url = urllib.parse.quote(cover_url)
                ice_api = f"{ICECAST_ADMIN_URL}/metadata?mount=/radio.mp3&mode=upd&song={q_song}&url={q_url}"
                async with ClientSession(headers=auth_header) as session:
                    async with session.get(ice_api, timeout=2.0):
                        pass
            except Exception:
                pass

            # 2. Update playlist.m3u and playlist.pls on disk immediately
            try:
                m3u_file = SITE_DIR / "playlist.m3u"
                pls_file = SITE_DIR / "playlist.pls"

                m3u_text = (
                    "#EXTM3U\n"
                    f'#EXTINF:-1,{song_str}\n'
                    f'#EXTALB:{STATION}\n'
                    f'#EXTIMG:{SITE_URL}/files/Cover.png\n'
                    f"{STREAM_URL}\n"
                )
                m3u_file.write_text(m3u_text, encoding="utf-8")

                pls_text = (
                    "[playlist]\n"
                    "NumberOfEntries=1\n"
                    f"File1={STREAM_URL}\n"
                    f"Title1={song_str}\n"
                    f"Album1={STATION}\n"
                    f"Cover1={SITE_URL}/files/Cover.png\n"
                    "Length1=-1\n"
                    "Version=2\n"
                )
                pls_file.write_text(pls_text, encoding="utf-8")
            except Exception:
                pass
        except Exception:
            pass

    async def poll_status_loop(self):
        while True:
            try:
                batch = await asyncio.to_thread(self.send_telnet_batch, [
                    "request.on_air",
                    "requests.queue",
                    "jingles.queue",
                    "priority.queue",
                    "studio.metadata"
                ])

                # 1. Текущий RID
                on_air_raw = batch.get("request.on_air", "")
                on_air_rids = [int(t) for t in on_air_raw.replace("END", "").replace("ERROR", "").split() if t.isdigit()]
                current_rid = str(on_air_rids[0]) if on_air_rids else ""

                # 3. Содержимое очередей Liquidsoap
                req_queue_raw = batch.get("requests.queue", "")
                pending_req_ids = [int(t) for t in req_queue_raw.replace("END", "").replace("ERROR", "").split() if t.isdigit()]

                jingle_queue_raw = batch.get("jingles.queue", "")
                pending_jingle_ids = [int(t) for t in jingle_queue_raw.replace("END", "").replace("ERROR", "").split() if t.isdigit()]

                # Read metadata at the broadcast output: request.on_air also includes
                # tracks decoded ahead of the audible crossfade/buffer.
                raw = batch.get("studio.metadata", "").splitlines()
                meta = json.loads(raw[0]) if raw and raw[0].startswith("{") else {}
                output_metadata_available = bool(meta)
                if meta:
                    current_rid = str(meta.get("rid") or current_rid)
                elif current_rid:
                    req_meta_raw = await asyncio.to_thread(self.send_telnet, f"request.metadata {current_rid}", timeout=1.0)
                    meta = self.parse_metadata_output(req_meta_raw)

                filename = meta.get("filename") or meta.get("initial_uri") or ""
                artist = meta.get("artist") or meta.get("ARTIST") or ""
                title = meta.get("title") or meta.get("TITLE") or ""
                album = meta.get("album") or meta.get("ALBUM") or ""
                on_air_ts = float(meta.get("on_air_timestamp", 0) or time.time())

                # Идентификация джингла
                is_jingle = (
                    meta.get("type") == "jingle"
                    or meta.get("source") == "jingles"
                    or "/jingles/" in filename.lower()
                    or "/jingles/" in str(meta.get("initial_uri", "")).lower()
                )

                now = time.time()
                elapsed = 0.0

                if is_jingle:
                    # Джингл в эфире
                    self.last_jingle_timestamp = max(self.last_jingle_timestamp, now)
                    self.tracks_since_jingle = 0

                    if self.last_real_song:
                        current_song = dict(self.last_real_song)
                        duration = self.last_real_song_duration
                        elapsed = duration
                    else:
                        current_song = {
                            "id": "faerofm_stream",
                            "text": DESCRIPTION,
                            "artist": STATION,
                            "title": "Прямой Эфир",
                            "album": "",
                            "art": "/api/art?default=1",
                            "is_jingle": True
                        }
                        duration = 180.0
                        elapsed = 0.0

                else:
                    # Обычный музыкальный трек
                    if not artist and not title and filename:
                        p = Path(filename)
                        if " - " in p.stem:
                            parts = p.stem.split(" - ", 1)
                            artist, title = parts[0].strip(), parts[1].strip()
                        else:
                            title = p.stem

                    track_text = f"{artist} - {title}".strip(" -")
                    track_id = hashlib.md5(track_text.lower().encode("utf-8")).hexdigest()
                    cover_hash = track_id

                    elapsed = max(0.0, now - on_air_ts) if on_air_ts > 0 else 0.0
                    duration = 180.0

                    for it in self.library:
                        if (filename and it["filename"] in filename) or it["text"].lower() == track_text.lower():
                            if not album and it.get("album"):
                                album = it["album"]
                            if it.get("duration", 0) > 0:
                                duration = it["duration"]
                            break
                    podcast = next((item for item in podcasts.items if item["path"] == filename), None)
                    if podcast and podcast.get("duration"):
                        duration = podcast["duration"]
                    elapsed = min(duration, elapsed)

                    current_song = {
                        "id": track_id,
                        "text": track_text or STATION + " - Прямой Эфир",
                        "artist": artist or STATION,
                        "title": title or "Прямой Эфир",
                        "album": album or "",
                        "path": filename,
                        "filename": Path(filename).name if filename else "",
                        "art": f"/api/art?h={cover_hash}&artist={urllib.parse.quote(artist)}&title={urllib.parse.quote(title)}",
                        "is_jingle": False
                    }
                    if podcast:
                        current_song.update({key: podcast.get(key, "") for key in podcasts.metadata_limits})

                    # After a panel restart, the already audible rotation track
                    # can still be present in the persisted queue. Remove only
                    # that exact rotation entry, never a listener request.
                    if not self.current_on_air_path and output_metadata_available and filename:
                        self.rotation_mark_played(filename)
                        if remove_initial_rotation_duplicate(self.queue, filename):
                            self.current_on_air_path = filename
                            self.populate_queue()
                        self.save_cache()

                    # Детекция перехода музыкального трека
                    transition_occurred = False
                    if current_rid and self.current_on_air_rid and current_rid != self.current_on_air_rid:
                        transition_occurred = True
                    elif filename and self.current_on_air_path and filename != self.current_on_air_path:
                        transition_occurred = True
                    elif self.last_track_id and track_id != self.last_track_id:
                        transition_occurred = True

                    if transition_occurred:
                        if filename:
                            self.inflight_paths.discard(filename)
                            self.rotation_mark_played(filename)
                        # 1. Сохранение предыдущего трека в историю
                        if self.last_real_song and not self.last_real_song.get("is_jingle"):
                            prev_text = self.last_real_song.get("text", "")
                            prev_art = self.last_real_song.get("artist", "").lower()
                            prev_tit = self.last_real_song.get("title", "").lower()
                            if prev_art not in (STATION.lower(), "") and prev_tit not in ("прямой эфир", "загрузка эфира...", STATION.lower()):
                                if not self.history or self.history[0].get("song", {}).get("text") != prev_text:
                                    self.history.insert(0, {
                                        "song": dict(self.last_real_song),
                                        "played_at": int(now)
                                    })
                                    self.history = self.history[:150]
                                self.tracks_since_jingle += 1

                        # 2. Удаление начавшего играть трека из self.queue
                        match_idx = find_started_queue_index(self.queue, filename, title)

                        if match_idx >= 0:
                            # A prefetched track can start below newly reordered
                            # items. Remove only the track that actually started;
                            # all earlier items (orders and rotation) still await air.
                            del self.queue[match_idx]
                        if filename:
                            # A listener may request a track already present in
                            # rotation. Once it starts, discard stale rotation
                            # copies, but never discard other listener requests.
                            self.queue = [
                                item for item in self.queue
                                if not (item.get("path") == filename
                                        and item.get("source") == "Ротация медиатеки"
                                        and not item.get("is_request"))
                            ]
                        # Exclude the newly started track when replenishing:
                        # it is not in history until the next transition.
                        self.current_on_air_path = filename
                        # A fallback track can start after the queue was cleared.
                        # Refill on every transition, even if it had no queue entry.
                        self.next_empty_queue_refill = 0.0
                        self.populate_queue()
                        self.save_cache()

                        # 3. Обновление состояния и статистики воспроизведений
                        self.current_on_air_rid = current_rid
                        self.current_on_air_path = filename
                        self.last_track_id = track_id
                        self.last_real_song = current_song
                        self.last_real_song_duration = duration
                        if filename:
                            self.record_track_play(filename)

                        # 4. Обновление Icecast и файлов плейлистов
                        asyncio.create_task(self.sync_icecast_and_playlists(current_song))

                    else:
                        self.current_on_air_rid = current_rid
                        self.current_on_air_path = filename
                        self.last_track_id = track_id
                        if artist.lower() not in (STATION.lower(), "") and title.lower() not in (STATION.lower(), "прямой эфир"):
                            self.last_real_song = current_song
                            self.last_real_song_duration = duration

                # Recover from an empty rotation without waiting for a track
                # transition. Throttle retries if no playable files remain.
                if not self.queue and self.library and time.monotonic() >= self.next_empty_queue_refill:
                    self.next_empty_queue_refill = time.monotonic() + 10.0
                    self.populate_queue()

                # Кормление Liquidsoap (поддержание 1 трека в буфере)
                podcasts.dispatch_due(self, filename, now)
                if self.queue:
                    self.refresh_inflight_paths()
                    first_path = self.queue[0].get("path")
                    if (pending_req_ids and first_path and first_path != filename
                            and first_path not in self.inflight_paths):
                        self.reconcile_waiting_track()
                        pending_req_ids = self.get_pending_requests()
                    # 1. Проверка планирования джингла
                    jingle_due = (
                        self.sound_config.get("jingle_enabled", True)
                        and self.tracks_since_jingle >= int(self.sound_config.get("jingle_interval", 4))
                        and (now - self.last_jingle_timestamp > 90.0)
                        and bool(self.jingles)
                        and len(pending_jingle_ids) == 0
                    )
                    if jingle_due:
                        chosen_j = random.choice(self.jingles)
                        self.push_jingle(chosen_j["path"])

                    # 1.5. Убрать устаревший pre-push: если трек из requests.queue больше не
                    # входит в актуальную очередь и сейчас играет не он — очищаем, иначе повторится.
                    if pending_req_ids:
                        _meta0 = self.parse_metadata_output(
                            self.send_telnet(f"request.metadata {pending_req_ids[0]}", timeout=0.5)
                        )
                        pending_path = _meta0.get("filename")
                        if (pending_path and not any(it.get("path") == pending_path for it in self.queue)
                                and str(pending_req_ids[0]) != self.current_on_air_rid):
                            # Output metadata can lag behind the decoder during a
                            # crossfade. Never use flush_and_skip for housekeeping:
                            # it can interrupt an already playing request.
                            if self.send_telnet("requests.clear_pending").splitlines()[:1] == ["ok"]:
                                pending_req_ids = self.get_pending_requests()

                    # 2. Предбуферизация следующей песни в requests.queue
                    if len(pending_req_ids) == 0:
                        blocked = set(self.inflight_paths)
                        if filename:
                            blocked.add(filename)
                        # The decoder can advance before output metadata changes.
                        if on_air_rids:
                            self.no_on_air_since = None
                            identities_known = True
                        else:
                            if self.no_on_air_since is None:
                                self.no_on_air_since = time.monotonic()
                            # Allow recovery from genuinely empty/silent sources,
                            # but do not race the decoder during normal startup.
                            identities_known = time.monotonic() - self.no_on_air_since >= 5.0
                        for rid in on_air_rids:
                            playing_meta = self.parse_metadata_output(
                                self.send_telnet(f"request.metadata {rid}", timeout=0.5)
                            )
                            if playing_meta.get("filename"):
                                blocked.add(playing_meta["filename"])
                            else:
                                identities_known = False
                        next_t = next((item for item in self.queue
                                       if item.get("path") not in blocked), None) if identities_known else None
                        if next_t and self.push_request(
                            next_t["path"],
                            artist=next_t.get("artist", ""),
                            title=next_t.get("title", ""),
                            album=next_t.get("album", "")
                        ):
                            self.inflight_paths.add(next_t["path"])
                            self.last_pushed_path = next_t["path"]

                source = {}
                try:
                    async with ClientSession() as session:
                        async with session.get(ICECAST_STATUS_URL, timeout=1.0) as resp:
                            resp.raise_for_status()
                            sources = (await resp.json(content_type=None)).get("icestats", {}).get("source", [])
                            if isinstance(sources, dict):
                                sources = [sources]
                            source = next((item for item in sources if isinstance(item, dict)
                                           and item.get("listenurl", "").split("?")[0].endswith("/radio.mp3")), {})
                except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                    pass
                self.listeners = int(source.get("listeners", 0))
                self.listener_peak = max(self.listener_peak, int(source.get("listener_peak", self.listeners)))

                self.now_playing_cache = {
                    "is_online": bool(source),
                    "song": current_song,
                    "elapsed": int(elapsed),
                    "duration": int(duration),
                    "remaining": max(0, int(duration) - int(elapsed))
                }

            except Exception as e:
                print(f"Error in poll_status_loop: {e}")

            await asyncio.sleep(1.0)

podcasts = Podcasts(DATA_DIR / "podcasts.json", PODCASTS_DIR, atomic_write_json)
radio = RadioController()

# --- WEB PANEL HANDLERS ---
def studio_assets():
    assets = {name: (TEMPLATES_DIR / name).read_bytes()
              for name in ("studio.css", "panel.css", "panel.js", "trim.js", "tools.js")}
    return assets, hashlib.sha256(b"".join(assets.values())).hexdigest()[:16]


STUDIO_ASSETS, STUDIO_REVISION = studio_assets()


async def handle_studio_asset(request):
    name = request.match_info["name"]
    if name not in STUDIO_ASSETS:
        raise web.HTTPNotFound()
    cache = "private, max-age=31536000, immutable" if request.query.get("v") == STUDIO_REVISION else "no-store"
    return web.Response(body=STUDIO_ASSETS[name], charset="utf-8",
                        content_type="text/css" if name.endswith(".css") else "application/javascript",
                        headers={"Cache-Control": cache})


def get_html_panel() -> str:
    if PANEL_TEMPLATE_PATH.exists():
        logout = '<form action="/logout" method="post"><button class="btn btn-flat btn-sm">Выйти</button></form>' if CONTAINER else ''
        panel = PANEL_TEMPLATE_PATH.read_text(encoding="utf-8")
        if STATION != 'FaeroFM' and not (SITE_DIR/'files/station.png').exists():
            panel = re.sub(r'<img class="studio-logo" [^>]+>', STATION, panel)
        return (panel.replace('@@SITE@@', SITE_URL)
                .replace('@@REV@@', STUDIO_REVISION)
                .replace('@@LOGOUT@@', logout).replace('@@LOWER@@', STATION.lower()).replace('@@NAME@@', STATION))
    return f"<h1>{STATION} Studio</h1>"

async def handle_index(request):
    # Refresh static files on a new page load without restarting the controller.
    global STUDIO_ASSETS, STUDIO_REVISION
    STUDIO_ASSETS, STUDIO_REVISION = await asyncio.to_thread(studio_assets)
    return web.Response(
        text=get_html_panel(),
        content_type="text/html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0"
        }
    )

async def handle_favicon(request):
    for fav_path in [str(BASE_DIR / "favicon.png"), str(BASE_DIR / "favicon.ico")]:
        if os.path.exists(fav_path):
            ct = 'image/png' if fav_path.endswith('.png') else 'image/x-icon'
            with open(fav_path, 'rb') as f:
                return web.Response(body=f.read(), content_type=ct)
    return web.Response(status=404)


async def handle_studio_logo(request):
    logo = SITE_DIR / "files/station.png"
    if not logo.is_file():
        logo = SITE_DIR / "files/img/logo-mobile.gif"
    if not logo.is_file():
        return web.Response(status=404)
    return web.FileResponse(logo)

async def handle_default_cover(request):
    if DEFAULT_COVER_PATH.exists():
        return web.FileResponse(DEFAULT_COVER_PATH, headers={"Cache-Control": "public, max-age=86400"})
    return web.Response(status=404)

async def handle_art(request):
    cover_hash = request.query.get("h", "")
    if cover_hash and not re.fullmatch(r"[0-9a-f]{32}", cover_hash):
        return web.Response(text="Invalid cover hash", status=400)
    artist = request.query.get("artist", "")
    title = request.query.get("title", "")
    is_default = request.query.get("default")

    if is_default or (not cover_hash and not (artist and title)):
        if DEFAULT_COVER_PATH.exists():
            return web.FileResponse(DEFAULT_COVER_PATH, headers={"Cache-Control": "public, max-age=86400"})

    if cover_hash:
        cached_file = SITE_COVERS_DIR / f"{cover_hash}.jpg"
        if cached_file.exists() and cached_file.stat().st_size > 500:
            return web.FileResponse(cached_file, headers={"Cache-Control": "public, max-age=86400"})

    if artist and title and artist.lower() not in (STATION.lower(), ""):
        query = f"{re.split(r'[,;]', artist, maxsplit=1)[0].strip()} {title}".strip()
        url = f"https://itunes.apple.com/search?term={urllib.parse.quote(query)}&entity=song&limit=1"
        try:
            async with ClientSession() as session:
                async with session.get(url, timeout=1.5, headers={"User-Agent": "FaeroFM/2.5"}) as r:
                    if r.status == 200:
                        res_data = await r.json()
                        if res_data.get("resultCount", 0) > 0:
                            art_url = res_data["results"][0].get("artworkUrl100", "").replace("100x100bb", "600x600bb")
                            if art_url:
                                async with session.get(art_url, timeout=2.0, headers={"User-Agent": "FaeroFM/2.5"}) as img_res:
                                    if img_res.status == 200:
                                        img_bytes = await img_res.read()
                                        if cover_hash and len(img_bytes) > 500:
                                            try:
                                                SITE_COVERS_DIR.mkdir(parents=True, exist_ok=True)
                                                (SITE_COVERS_DIR / f"{cover_hash}.jpg").write_bytes(img_bytes)
                                            except Exception:
                                                pass
                                        return web.Response(body=img_bytes, content_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})
        except Exception:
            pass

    if DEFAULT_COVER_PATH.exists():
        return web.FileResponse(DEFAULT_COVER_PATH, headers={"Cache-Control": "public, max-age=86400"})
    return web.Response(text=FALLBACK_SVG_COVER, content_type="image/svg+xml")

async def handle_nowplaying(request):
    cache = radio.now_playing_cache or {}
    song = cache.get("song") or {
        "id": "faerofm_stream",
        "text": DESCRIPTION,
        "artist": STATION,
        "title": "Прямой Эфир",
        "album": "",
        "art": "/api/art?default=1"
    }
    if song.get("is_jingle") and getattr(radio, "last_real_song", None):
        song = radio.last_real_song
    elapsed = cache.get("elapsed", 0)
    duration = cache.get("duration", 180)
    remaining = cache.get("remaining", max(0, duration - elapsed))

    if request.query.get("studio") == "1":
        upcoming = radio.queue[0] if radio.queue else None
        return web.json_response({
            "listeners": {"current": radio.listeners},
            "track_count": len(radio.library),
            "next_track": {key: upcoming.get(key) for key in ("artist", "title")} if upcoming else None,
            "now_playing": {
                "song": {key: song.get(key) for key in ("id", "artist", "title", "album", "art")},
                "elapsed": elapsed, "duration": duration,
            },
        }, headers={"Cache-Control": "no-store"})

    resp = {
        "station": {
            "id": 1,
            "name": STATION,
            "shortcode": re.sub(r"[^\w]+", "-", STATION.lower()).strip("-"),
            "description": DESCRIPTION,
            "is_online": cache.get("is_online", False)
        },
        "listeners": {
            "total": radio.listeners,
            "unique": radio.listener_peak,
            "current": radio.listeners
        },
        "now_playing": {
            "song": song,
            "elapsed": elapsed,
            "duration": duration,
            "remaining": remaining
        },
        "song_history": radio.history[:30]
    }
    return web.json_response(resp)

async def handle_requests_list(request):
    res = []
    for t in radio.library:
        t_id = t.get("request_id") or t.get("id") or ""
        art_hash = t.get("cover_hash") or hashlib.md5(f"{t.get('artist', '').lower().strip()} - {t.get('title', '').lower().strip()}".encode()).hexdigest()
        art_url = t.get("art") or f"/api/art?h={art_hash}&artist={urllib.parse.quote(t.get('artist', ''))}&title={urllib.parse.quote(t.get('title', ''))}"
        song_obj = t.get("song") if (isinstance(t.get("song"), dict)) else {
            "id": t_id,
            "text": t.get("text") or f"{t.get('artist', '')} - {t.get('title', '')}".strip(" -"),
            "artist": t.get("artist", ""),
            "title": t.get("title", ""),
            "album": t.get("album", ""),
            "genre": "Retro Web Radio",
            "art": art_url,
            "custom_fields": {"year": t.get("year", "")}
        }
        item_copy = dict(t)
        item_copy["request_id"] = t_id
        item_copy["id"] = t_id
        item_copy["request_url"] = f"/api/station/1/request/{t_id}"
        item_copy["art"] = art_url
        item_copy["cover_hash"] = art_hash
        item_copy["song"] = song_obj
        res.append(item_copy)
    return web.json_response(res)

async def handle_request_submit(request):
    params = dict(request.query)
    if request.content_type == "application/json":
        # The validation middleware already read the body; aiohttp caches it,
        # but can_read_body becomes false after the underlying stream is drained.
        body = await request.json()
        if not isinstance(body, dict):
            raise web.HTTPBadRequest(text="Ожидается объект JSON")
        params.update(body)
    elif request.can_read_body:
        params.update(await request.post())
    req_id = request.match_info.get("id") or params.get("request_id") or params.get("id")
    q_artist = str(params.get("artist") or "").lower().strip()
    q_title = str(params.get("title") or "").lower().strip()
    req_id = str(req_id) if req_id is not None else None

    track = None
    if req_id and req_id != "search":
        track = radio.library_by_id.get(req_id)
        if not track:
            for t in radio.library:
                if t.get("request_id") == req_id or t.get("id") == req_id or t.get("cover_hash") == req_id or t.get("filename") == req_id:
                    track = t
                    break

    if not track and (q_artist or q_title):
        for t in radio.library:
            t_art = t.get("artist", "").lower().strip()
            t_tit = t.get("title", "").lower().strip()
            if q_artist and t_art != q_artist:
                continue
            if q_artist and q_title and t_art == q_artist and t_tit == q_title:
                track = t
                break
            elif q_title and t_tit == q_title:
                track = t
                break
            elif q_title and len(q_title) > 3 and (q_title in t_tit or t_tit in q_title):
                track = t
                break

    if not track:
        return web.json_response({"success": False, "message": "Трек не найден в медиатеке"}, status=404)

    if radio.drop_prepared_fallback(track["path"]) is None:
        return web.json_response({"success": False, "message": "Движок не готов принять заказ. Попробуйте ещё раз."}, status=503)
    source_name = "Заказ слушателя" if "request" in str(request.rel_url) else "Панель управления"
    radio.add_to_queue(track, source=source_name, top=True)

    # Заказ попадает в общую очередь (radio.queue). Предбуферизация в poll_status_loop
    # сама отправит первый трек из очереди в Liquidsoap (requests.queue), поэтому
    # priority здесь не используем — иначе move/remove не синхронизируются с эфиром.
    return web.json_response({"success": True, "message": "Трек добавлен в очередь"})

async def handle_station_queue(request):
    queue = []
    orders_only = any(request.query.get(key) == "1" for key in ("orders_only", "requests_only", "only_orders"))
    live = radio.now_playing_cache or {}
    wait = live.get("remaining") if live.get("is_online") else None
    for entry in radio.queue:
        item = dict(entry)
        if orders_only:
            # Include rotation tracks ahead of an order even though they aren't displayed.
            item["estimated_wait_seconds"] = round(wait) if wait is not None else None
            duration = item.get("duration")
            wait = wait + duration if wait is not None and duration and duration > 0 else None
            if not item.get("is_request") and item.get("source") == "Ротация медиатеки":
                continue
        artist = item.get("artist") or ""
        title = item.get("title") or ""
        if artist and title:
            cover_hash = hashlib.md5(f"{artist.lower().strip()} - {title.lower().strip()}".encode()).hexdigest()
            art = f"/api/art?h={cover_hash}&artist={urllib.parse.quote(artist)}&title={urllib.parse.quote(title)}"
            item["art"] = art
            if isinstance(item.get("song"), dict):
                item["song"] = dict(item["song"], art=art)
        queue.append(item)
    return web.json_response(queue)

async def handle_queue_remove(request):
    qid = request.match_info.get("id")
    if not qid:
        return web.json_response({"success": False, "message": "ID не указан"}, status=400)
    item = next((it for it in radio.queue
                 if qid in (it.get("id"), it.get("media_id"), it.get("request_id"))), None)
    if item and item.get("path") in radio.inflight_paths:
        return web.json_response({
            "success": False,
            "message": "Трек уже подготовлен движком и не может быть безопасно отменён."
        }, status=409)
    success = radio.remove_from_queue(qid)
    return web.json_response({"success": success, "message": "Трек удален из очереди" if success else "Трек не найден в очереди"})

async def handle_queue_play_now(request):
    qid = request.match_info.get("id")
    if not qid:
        return web.json_response({"success": False, "message": "ID не указан"}, status=400)
    success = radio.play_now_from_queue(qid)
    return web.json_response({"success": success, "message": "Трек выбран для воспроизведения" if success else "Не удалось включить трек"})

async def handle_queue_shuffle(request):
    radio.shuffle_queue()
    return web.json_response({"success": True, "message": "Ротация в очереди перемешана"})

async def handle_queue_clear(request):
    if any(row["status"] in ("dispatching", "queued") for row in podcasts.items):
        return web.json_response({"success": False, "message": "Подкаст уже передан в эфир"}, status=409)
    success = radio.clear_queue()
    message = ("Очередь пересоздана"
               if success else "Не удалось пересоздать очередь. Проверьте движок и медиатеку.")
    return web.json_response({"success": success, "message": message}, status=200 if success else 503)

async def handle_queue_move(request):
    try:
        data = await request.json()
    except Exception:
        data = {}
    qid = data.get("id") or request.match_info.get("id")
    direction = str(data.get("direction", "up")).lower()
    if direction not in ("up", "down"):
        return web.json_response({"success": False, "message": "Направление должно быть up или down"}, status=400)
    if not qid:
        return web.json_response({"success": False, "message": "ID трека не указан"}, status=400)
    success = radio.move_queue_item(qid, direction)
    return web.json_response({"success": success, "message": "Позиция в очереди изменена" if success else "Не удалось переместить трек"})

async def handle_queue_reorder(request):
    try:
        data = await request.json()
    except Exception:
        data = {}
    order_ids = data.get("order") or data.get("order_ids") or data.get("ids") or []
    if not isinstance(order_ids, list):
        return web.json_response({"success": False, "message": "Неверный формат порядка"}, status=400)
    success = radio.reorder_queue(order_ids)
    return web.json_response({
        "success": success,
        "message": "Порядок очереди сохранён" if success else "Не удалось изменить порядок",
        "order": [it.get("id") for it in radio.queue]
    })

async def handle_recent_orders(request):
    orders = []
    log_path = SITE_REQUESTS_LOG
    if log_path.exists():
        try:
            raw = await asyncio.to_thread(lambda: json.loads(log_path.read_text(encoding="utf-8")))
            if isinstance(raw, list):
                for item in reversed(raw[-50:]):
                    art = item.get("artist", "")
                    tit = item.get("title", "")
                    cover_hash = hashlib.md5(f"{art.lower().strip()} - {tit.lower().strip()}".encode()).hexdigest()

                    media_id = ""
                    for t in radio.library:
                        t_art = t.get("artist", "").lower().strip()
                        t_tit = t.get("title", "").lower().strip()
                        if t_art == art.lower().strip() and t_tit == tit.lower().strip():
                            media_id = t.get("request_id", "")
                            cover_hash = t.get("cover_hash", cover_hash)
                            break

                    orders.append({
                        "request_id": item.get("request_id", ""),
                        "media_id": media_id,
                        "artist": art,
                        "title": tit,
                        "ip": item.get("ip", ""),
                        "time": item.get("time", 0),
                        "art": f"/api/art?h={cover_hash}&artist={urllib.parse.quote(art)}&title={urllib.parse.quote(tit)}"
                    })
        except Exception:
            pass
    return web.json_response(orders)

async def handle_station_history(request):
    return web.json_response(radio.history)

async def handle_station_listeners(request):
    listeners = await radio.fetch_detailed_listeners()
    return web.json_response(listeners)

async def handle_listener_kick(request):
    lid = request.match_info.get("id")
    if not lid:
        return web.json_response({"success": False}, status=400)
    success = await radio.kick_listener(lid)
    return web.json_response({"success": success})

async def handle_skip(request):
    if radio.queue:
        if not radio.refresh_inflight_paths():
            return web.json_response({"success": False, "message": "Движок ещё готовит очередь. Попробуйте через секунду."}, status=503)
        radio.reconcile_waiting_track()
        next_track = radio.queue[0]
        pending = radio.get_pending_requests()
        if pending:
            meta = radio.parse_metadata_output(radio.send_telnet(f"request.metadata {pending[0]}", timeout=1.0))
            if meta.get("filename") != next_track.get("path"):
                return web.json_response({"success": False, "message": "Следующий трек уже готовится. Попробуйте через секунду."}, status=503)
            radio.inflight_paths.add(next_track["path"])
        if next_track.get("path") in radio.inflight_paths:
            # The track is already in Liquidsoap's queue or decode buffer.
            # Pushing it again would play the same file twice.
            pass
        else:
            rid = radio.push_priority(
                next_track["path"],
                artist=next_track.get("artist", ""),
                title=next_track.get("title", ""),
                album=next_track.get("album", ""),
                wait_ready=True
            )
            if not rid:
                return web.json_response({"success": False, "message": "Не удалось подготовить следующий трек."}, status=503)
            radio.inflight_paths.add(next_track["path"])
    success = radio.skip()
    return web.json_response({"success": success})

async def handle_rescan(request):
    await radio.rescan()
    await asyncio.to_thread(radio.reload_library_in_engine)
    return web.json_response({"success": True, "count": len(radio.library)})

async def receive_audio_upload(request, directory):
    if not request.content_type.startswith("multipart/"):
        raise web.HTTPUnsupportedMediaType(text="Ожидается multipart/form-data")
    reader = await request.multipart()
    saved = []
    current = None
    total = 0
    try:
        while True:
            part = await reader.next()
            if part is None:
                break
            if not part.filename:
                continue
            name = Path(part.filename.replace("\\", "/")).name
            if any(ord(char) < 32 for char in name):
                raise ValueError("Недопустимое имя файла")
            ext = Path(name).suffix.lower()
            if ext not in (".mp3", ".flac", ".m4a", ".ogg", ".wav"):
                raise ValueError("Формат аудио не поддерживается")
            stem = Path(name).stem or "track"
            index = 0
            while True:
                current = directory / (stem + (f" ({index})" if index else "") + ext)
                try:
                    output = current.open("xb")
                    break
                except FileExistsError:
                    index += 1
            with output:
                while True:
                    chunk = await part.read_chunk(512 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > 2 * 1024**3:
                        raise ValueError("Файл слишком большой")
                    await asyncio.to_thread(output.write, chunk)
            probe = await asyncio.to_thread(subprocess.run, ["ffprobe", "-v", "error", "-select_streams", "a:0",
                                    "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(current)],
                                   capture_output=True, text=True, timeout=15)
            if probe.returncode or "audio" not in probe.stdout:
                raise ValueError("Файл не содержит читаемого аудио")
            saved.append(current)
            current = None
        if not saved:
            raise ValueError("Файл не получен")
        return saved
    except BaseException:
        for path in saved + ([current] if current is not None else []):
            path.unlink(missing_ok=True)
        raise

async def handle_library_upload(request):
    saved = await receive_audio_upload(request, MUSIC_DIR)
    await radio.rescan()
    await asyncio.to_thread(radio.reload_library_in_engine)
    names = [p.name for p in saved]
    return web.json_response({"success": True, "message": "Загружено: " + ", ".join(names), "files": names})

async def handle_podcasts_list(request):
    items = []
    for item in podcasts.items:
        row = {k: v for k, v in item.items() if k not in ("path", "cover_checked")}
        custom = podcasts.cover_path(item)
        embedded = podcasts.cover_path(item, True)
        cover = custom if custom.is_file() else embedded
        row.update(live=item["path"] == radio.current_on_air_path, custom=custom.is_file(),
                   embedded=embedded.is_file(), cover=str(cover.stat().st_mtime_ns) if cover.is_file() else None)
        items.append(row)
    return web.json_response({"items": items}, headers={"Cache-Control": "no-store"})


async def handle_podcast_file(request):
    item = podcasts.get(request.match_info["id"])
    if not item:
        raise web.HTTPNotFound()
    if request.match_info["kind"] == "preview":
        path = podcasts.audio_path(item)
    else:
        path = podcasts.cover_path(item)
        if not path.is_file():
            path = podcasts.cover_path(item, True)
    if not path.is_file() or path.is_symlink():
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers={"Cache-Control": "private, no-cache", "X-Content-Type-Options": "nosniff"})


async def handle_podcast_action(request):
    item = podcasts.get(request.match_info["id"])
    if not item:
        return web.json_response({"error": "Выпуск не найден"}, status=404)
    action = request.match_info["action"]
    try:
        if action == "play":
            started = podcasts.play_now(item, radio)
            return web.json_response({"success": True, "started": started})
        if action == "delete":
            if radio.track_delete_guard(item["path"]) is not True:
                raise ValueError("Выпуск занят или движок недоступен")
            podcasts.remove(item, SITE_COVERS_DIR)
        elif action == "restore-cover":
            if not podcasts.cover_path(item, True).is_file():
                raise ValueError("В аудиофайле нет обложки")
            podcasts.cover_path(item).unlink(missing_ok=True)
            podcasts.publish_cover(item, SITE_COVERS_DIR)
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=409)
    return web.json_response({"success": True})

async def handle_podcast_metadata(request):
    changes = await request.json()
    item = podcasts.get(request.match_info["id"])
    if not item:
        return web.json_response({"error": "Выпуск не найден"}, status=404)
    if item["status"] not in ("draft", "scheduled", "played", "missed") or item["path"] == radio.current_on_air_path:
        return web.json_response({"error": "Выпуск в эфире или уже передан на воспроизведение"}, status=409)
    previous = item["artist"], item["title"]
    try:
        podcasts.edit(item, changes)
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)
    if previous != (item["artist"], item["title"]):
        podcasts.clear_public_covers(dict(item, artist=previous[0], title=previous[1]), SITE_COVERS_DIR)
        podcasts.publish_cover(item, SITE_COVERS_DIR)
    return web.json_response({"success": True})

async def handle_podcast_upload(request):
    PODCASTS_DIR.mkdir(parents=True, exist_ok=True)
    saved = await receive_audio_upload(request, PODCASTS_DIR)
    if len(saved) != 1:
        for path in saved:
            path.unlink(missing_ok=True)
        raise ValueError("Загрузите один файл")
    path = saved[0]
    try:
        audio = await asyncio.to_thread(MutagenFile, str(path), easy=True) if MutagenFile else None
        def field(name, fallback=""):
            value = audio.get(name, [fallback])[0] if audio else fallback
            return re.sub(r"[\x00-\x1f\x7f\\]", " ", str(value)).strip()[:200] or fallback
        year = field("date")[:4]
        episode = field("tracknumber").split("/")[0]
        season = field("discnumber").split("/")[0]
        meta = {"artist": field("artist", STATION), "title": field("title", path.stem),
                "album": field("album"), "genre": field("genre"),
                "year": year if re.fullmatch(r"[0-9]{4}", year) else "",
                "episode": episode if re.fullmatch(r"[0-9]{1,6}", episode) else "",
                "season": season if re.fullmatch(r"[0-9]{1,4}", season) else "",
                "description": field("description") or field("comment"),
                "duration": float(audio.info.length) if audio is not None and audio.info else 0}
        meta["title"] = re.sub(r"[\x00-\x1f\x7f\\]", " ", meta["title"])
        new_path = PODCASTS_DIR / (uuid.uuid4().hex + path.suffix.lower())
        path.rename(new_path)
        path = new_path
        item = podcasts.add(path, meta)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    await podcasts.import_cover(item, SITE_COVERS_DIR)
    return web.json_response({"success": True, "id": item["id"]})

async def handle_podcast_schedule(request):
    data = await request.json()
    item = podcasts.get(data.get("id"))
    if item and item["path"] == radio.current_on_air_path:
        return web.json_response({"error": "Выпуск уже в эфире"}, status=409)
    try:
        podcasts.schedule(data.get("id"), data.get("scheduled_at"))
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)
    return web.json_response({"success": True})

async def handle_podcast_cancel(request):
    data = await request.json()
    podcasts.cancel(data.get("id"))
    return web.json_response({"success": True})

async def handle_podcast_cover(request):
    item = podcasts.get(request.match_info["id"])
    if not item:
        raise web.HTTPNotFound()
    reader = await request.multipart()
    part = await reader.next()
    if not part or not part.filename:
        raise ValueError("Нужна картинка")
    data = bytearray()
    while True:
        chunk = await part.read_chunk(65536)
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > 8 * 1024 * 1024:
            raise ValueError("Обложка больше 8 МБ")
    PODCASTS_DIR.mkdir(parents=True, exist_ok=True)
    if podcasts.get(item["id"]) is not item:
        raise web.HTTPNotFound()
    with tempfile.TemporaryDirectory(dir=PODCASTS_DIR) as tmp:
        source, output = Path(tmp) / "input", Path(tmp) / "cover.jpg"
        await asyncio.to_thread(source.write_bytes, data)
        result = await asyncio.to_thread(subprocess.run, ["ffmpeg", "-v", "error", "-protocol_whitelist", "file", "-f", "image2",
                                 "-pattern_type", "none", "-i", str(source), "-frames:v", "1",
                                 "-vf", "scale=600:600:force_original_aspect_ratio=decrease",
                                 "-y", str(output)], capture_output=True, timeout=20)
        if result.returncode or not output.exists():
            raise ValueError("Не удалось прочитать изображение")
        image = await asyncio.to_thread(output.read_bytes)
    if podcasts.get(item["id"]) is not item:
        raise web.HTTPNotFound()
    podcasts.publish_cover(item, SITE_COVERS_DIR, image)
    return web.json_response({"success": True})


async def handle_library_delete(request):
    """Удаление трека из фонотеки вместе с файлом."""
    track_id = request.match_info.get("id") or request.query.get("id")
    track = radio.library_by_id.get(track_id)
    if not track:
        return web.json_response({"success": False, "message": "Трек не найден"}, status=404)

    path = Path(track.get("path", ""))
    title = track.get("text") or track.get("title") or path.name

    safe = radio.track_delete_guard(str(path))
    if safe is not True:
        return web.json_response({
            "success": False,
            "message": ("Трек играет или подготовлен движком; попробуйте позже."
                        if safe is False else "Не удалось проверить состояние движка.")
        }, status=409 if safe is False else 503)

    # убрать из очереди, чтобы не пыталось играть удалённый файл
    try:
        radio.queue = [it for it in radio.queue if str(it.get("path", "")).lower() != str(path).lower()]
        radio.save_cache()
    except Exception:
        pass

    try:
        if path.exists():
            path.unlink()
    except Exception as e:
        return web.json_response({"success": False, "message": "Не удалось удалить файл: " + str(e)}, status=500)

    await radio.rescan()
    await asyncio.to_thread(radio.reload_library_in_engine)
    return web.json_response({"success": True, "message": "Удалено: " + title})


async def handle_sound_config_get(request):
    return web.json_response(radio.sound_config)

def validated_sound_config(data):
    if not isinstance(data, dict):
        raise ValueError("Ожидается объект JSON")
    result = dict(radio.sound_config)
    for key, value in data.items():
        if key not in result:
            continue
        if key == "jingle_enabled":
            if not isinstance(value, bool):
                raise ValueError("jingle_enabled должен быть true или false")
            result[key] = value
            continue
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Число должно быть конечным")
        low, high = (-60., 0.) if "threshold" in key else (0., 30.)
        if key == "silence_threshold": low, high = -60., -25.
        if key == "compressor_gain": low, high = -24., 24.
        if key == "compressor_ratio": low, high = 1., 20.
        if key == "jingle_interval": low, high = 1., 100.
        if not low <= number <= high:
            raise ValueError(f"Недопустимое значение {key}")
        if key == "jingle_interval" and not number.is_integer():
            raise ValueError("Интервал должен быть целым")
        result[key] = int(number) if key == "jingle_interval" else number
    return result

async def handle_sound_config_post(request):
    try:
        updated = validated_sound_config(await request.json())
    except (ValueError, TypeError):
        return web.json_response({"success": False, "error": "Некорректные параметры звука"}, status=400)
    radio.sound_config = updated
    radio.save_cache()
    radio.generate_radio_liq()
    restart_service("faerofm-engine")
    return web.json_response({"success": True, "message": "Настройки сохранены. Перезапуск эфира…"})

async def handle_jingles_list(request):
    await radio.rescan_jingles()
    return web.json_response({
        "jingles": radio.jingles,
        "config": {
            "enabled": radio.sound_config.get("jingle_enabled", True),
            "interval": radio.sound_config.get("jingle_interval", 4)
        }
    })

async def handle_jingle_play(request):
    try:
        data = {}
        try:
            data = await request.json()
        except Exception:
            data = {}
        jid = data.get("id") or data.get("jingle_id")
        ok = radio.push_jingle(jid, force=True)
        if ok:
            ok = radio.skip()
        return web.json_response({
            "success": ok,
            "message": "Джингл выбран" if ok else ("Нет джинглов" if not radio.jingles else "Не удалось включить джингл")
        })
    except Exception as e:
        return web.json_response({"success": False, "error": str(e)}, status=500)

async def handle_jingle_upload(request):
    saved = await receive_audio_upload(request, JINGLES_DIR)
    await radio.rescan_jingles()
    return web.json_response({"success": True, "message": f"Загружено {len(saved)} джинглов", "files": [p.name for p in saved]})

async def handle_jingle_delete(request):
    jid = request.match_info.get("id")
    target = next((item for item in radio.jingles if item.get("id") == jid), None)
    if not target:
        return web.json_response({"success": False, "message": "Джингл не найден"}, status=404)
    safe = radio.track_delete_guard(target["path"])
    if safe is not True:
        return web.json_response({
            "success": False,
            "message": ("Джингл играет или подготовлен движком; попробуйте позже."
                        if safe is False else "Не удалось проверить состояние движка.")
        }, status=409 if safe is False else 503)
    ok = radio.delete_jingle(jid)
    return web.json_response({"success": ok, "message": "Джингл удалён" if ok else "Не удалось удалить джингл"})

async def handle_jingle_preview(request):
    jid = request.match_info.get("id")
    for j in radio.jingles:
        if j["id"] == jid and Path(j["path"]).exists():
            return web.FileResponse(j["path"])
    return web.Response(text="Файл не найден", status=404)

async def handle_jingle_config(request):
    data = await request.json()
    updated = validated_sound_config({"jingle_" + k: v for k, v in data.items() if k in ("enabled", "interval")})
    radio.sound_config = updated
    radio.save_cache()
    return web.json_response({"success": True})

async def handle_media_preview(request):
    track_id = request.match_info.get("id")
    track = radio.library_by_id.get(track_id)
    if not track or not Path(track["path"]).exists():
        return web.Response(text="Файл не найден", status=404)
    return web.FileResponse(track["path"])


waveform_lock = asyncio.Lock()
waveform_cache = {}


async def handle_media_waveform(request):
    track = radio.library_by_id.get(request.match_info.get("id"))
    if not track:
        return web.Response(text="Трек не найден", status=404)
    source = Path(track["path"])
    if source.is_symlink() or not source.is_file():
        return web.Response(text="Файл недоступен", status=404)
    try:
        source.resolve().relative_to(MUSIC_DIR.resolve())
        info = source.stat()
        duration = float(track.get("duration") or 0)
        if not math.isfinite(duration) or duration <= 0 or duration > 7200:
            raise ValueError()
    except (ValueError, OSError):
        return web.Response(text="Не удалось построить волну для этого файла", status=400)
    key = (str(source), info.st_size, info.st_mtime_ns)
    if key in waveform_cache:
        return web.Response(body=waveform_cache[key], content_type="image/png")
    if waveform_lock.locked():
        return web.Response(text="Другая волна строится, попробуйте ещё раз", status=429)
    async with waveform_lock:
        process = None
        try:
            process = await asyncio.create_subprocess_exec(
                "nice", "-n", "10", "ffmpeg", "-nostdin", "-v", "error",
                "-threads", "1", "-filter_threads", "1", "-i", str(source),
                "-filter_complex", "aformat=channel_layouts=mono,showwavespic=s=1200x120:colors=0xe1aa2f:scale=lin",
                "-frames:v", "1", "-c:v", "png", "-threads", "1",
                "-f", "image2pipe", "pipe:1",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
            try:
                image, _ = await asyncio.wait_for(process.communicate(), 90)
            except BaseException:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
                raise
            if process.returncode != 0 or not image.startswith(b"\x89PNG\r\n\x1a\n"):
                return web.Response(text="Не удалось построить волну", status=500)
            if len(waveform_cache) >= 32:
                waveform_cache.pop(next(iter(waveform_cache)))
            waveform_cache[key] = image
            return web.Response(body=image, content_type="image/png")
        except asyncio.TimeoutError:
            return web.Response(text="Построение волны заняло слишком много времени", status=504)
        except OSError:
            logging.exception("Cannot generate media waveform")
            return web.Response(text="Не удалось построить волну", status=500)


trim_lock = asyncio.Lock()


async def handle_media_trim(request):
    data = await request.json()
    if not isinstance(data, dict):
        return web.json_response({"error": "Некорректные данные"}, status=400)
    track = radio.library_by_id.get(request.match_info.get("id"))
    if not track:
        return web.json_response({"error": "Трек не найден"}, status=404)
    try:
        start, end = float(data["start"]), float(data["end"])
        duration = float(track.get("duration") or 0)
        if (not all(math.isfinite(v) for v in (start, end, duration))
                or start < 0 or end <= start or duration <= 0 or end > duration
                or end - start > 7200):
            raise ValueError()
    except (KeyError, ValueError, TypeError, OverflowError):
        return web.json_response({"error": "Укажите допустимые начало и конец в секундах"}, status=400)
    source = Path(track["path"])
    if source.is_symlink() or not source.is_file():
        return web.json_response({"error": "Исходный файл недоступен"}, status=404)
    try:
        source.resolve().relative_to(MUSIC_DIR.resolve())
    except ValueError:
        return web.json_response({"error": "Недопустимый путь"}, status=400)
    codecs = {".mp3": "libmp3lame", ".m4a": "aac", ".flac": "flac",
              ".wav": "pcm_s16le", ".ogg": "libvorbis"}
    codec = codecs.get(source.suffix.lower())
    if not codec:
        return web.json_response({"error": "Формат файла не поддерживается"}, status=400)
    safe = radio.track_delete_guard(str(source))
    if safe is not True:
        return web.json_response({"error": "Трек играет или подготовлен к эфиру; попробуйте позже."
                                  if safe is False else "Не удалось проверить состояние движка."},
                                 status=409 if safe is False else 503)
    if trim_lock.locked():
        return web.json_response({"error": "Дождитесь завершения предыдущей обработки"}, status=409)
    async with trim_lock:
        original_stat = source.stat()
        fd, temporary = tempfile.mkstemp(prefix=".trim-", suffix=source.suffix.lower(), dir=source.parent)
        os.close(fd)
        process = None
        try:
            bitrate = ["-b:a", "192k"] if source.suffix.lower() in (".mp3", ".m4a", ".ogg") else []
            process = await asyncio.create_subprocess_exec(
                "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(source),
                "-ss", str(start), "-t", str(end - start), "-map", "0:a:0",
                "-map_metadata", "0", "-vn", "-c:a", codec, *bitrate,
                temporary, stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL)
            try:
                code = await asyncio.wait_for(process.wait(), 900)
            except BaseException:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
                raise
            if code != 0 or os.path.getsize(temporary) == 0:
                return web.json_response({"error": "Не удалось обработать аудио"}, status=500)
            safe = radio.track_delete_guard(str(source))
            if safe is not True:
                return web.json_response({"error": "Трек играет или подготовлен к эфиру; попробуйте позже."
                                          if safe is False else "Не удалось проверить состояние движка."},
                                         status=409 if safe is False else 503)
            current_stat = source.stat()
            if source.is_symlink() or (current_stat.st_dev, current_stat.st_ino, current_stat.st_size, current_stat.st_mtime_ns) != (
                    original_stat.st_dev, original_stat.st_ino, original_stat.st_size, original_stat.st_mtime_ns):
                return web.json_response({"error": "Файл изменился во время обработки; повторите попытку"}, status=409)
            os.chmod(temporary, original_stat.st_mode & 0o777)
            if os.geteuid() == 0:
                os.chown(temporary, original_stat.st_uid, original_stat.st_gid)
            os.replace(temporary, source)
            try:
                await radio.rescan()
                for item in radio.queue:
                    if item.get("path") == str(source):
                        item["duration"] = radio.library_by_id.get(request.match_info.get("id"), {}).get("duration", end - start)
                radio.save_cache()
                await asyncio.to_thread(radio.reload_library_in_engine)
            except Exception:
                logging.exception("Cannot refresh library after editing audio")
                return web.json_response({"success": True, "filename": source.name,
                                          "warning": "Файл изменён, но не удалось обновить медиатеку."})
            return web.json_response({"success": True, "filename": source.name})
        except asyncio.TimeoutError:
            return web.json_response({"error": "Обработка заняла слишком много времени"}, status=504)
        except OSError:
            logging.exception("Cannot trim media")
            return web.json_response({"error": "Ошибка обработки или записи файла"}, status=500)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

async def handle_media_download(request):
    track_id = request.match_info.get("id")
    track = radio.library_by_id.get(track_id)
    if not track or not Path(track["path"]).exists():
        return web.Response(text="Файл не найден", status=404)
    fname = urllib.parse.quote(track["filename"])
    return web.FileResponse(track["path"], headers={"Content-Disposition": f"attachment; filename*=UTF-8''{fname}"})

async def handle_media_edit(request):
    track_id = request.match_info.get("id")
    data = await request.json()
    if not isinstance(data, dict) or any(not isinstance(data.get(k, ""), str)
                                         for k in ("title", "artist", "album", "year")):
        return web.json_response({"success": False, "error": "Некорректные данные"}, status=400)
    title = data.get("title", "").strip()
    artist = data.get("artist", "").strip()
    album = data.get("album", "").strip()
    year = data.get("year", "").strip()
    if not title or any(len(value) > 300 for value in (title, artist, album)) or (year and not re.fullmatch(r"[0-9]{4}", year)):
        return web.json_response({"success": False, "error": "Проверьте название и год"}, status=400)
    track = radio.library_by_id.get(track_id)
    if not track:
        return web.json_response({"success": False, "error": "Трек не найден"}, status=404)
    safe = radio.track_delete_guard(track["path"])
    if safe is not True:
        return web.json_response({"success": False, "error": "Трек играет или подготовлен к эфиру; попробуйте позже."
                                  if safe is False else "Не удалось проверить состояние движка."},
                                 status=409 if safe is False else 503)

    ok = radio.edit_track_tags(track_id, title, artist, album, year)
    return web.json_response({"success": ok})

async def handle_media_upload(request):
    return await handle_library_upload(request)

async def handle_media_delete(request):
    req_id = request.match_info.get("id")
    track = radio.library_by_id.get(req_id)
    if not track:
        return web.json_response({"success": False, "message": "Трек не найден"}, status=404)
    safe = radio.track_delete_guard(track["path"])
    if safe is not True:
        return web.json_response({
            "success": False,
            "message": ("Трек играет или подготовлен движком; попробуйте позже."
                        if safe is False else "Не удалось проверить состояние движка.")
        }, status=409 if safe is False else 503)
    success = radio.delete_track(req_id)
    return web.json_response({"success": success})

@functools.lru_cache(maxsize=2)
def _listener_history(days, log_dir, minute):
    # Snapshot only finished sessions. Live sessions are merged on every request.
    now = time.time()
    cutoff = now - days * 86400
    ip_data = {}
    legacy = {}
    mapping = Path(log_dir) / "listener-history.json"
    if mapping.is_file():
        legacy = json.loads(mapping.read_text())
    current_log = Path(log_dir) / "access.log"
    if not current_log.is_file():
        raise FileNotFoundError("Текущий журнал Icecast недоступен")
    log_files = [current_log]
    archive_pattern = re.compile(r"access\.log\.(?:\d+(?:\.gz)?|\d{8}_\d{6}(?:\.gz)?)$")
    archives = sorted(p for p in Path(log_dir).glob("access.log.*")
                      if archive_pattern.fullmatch(p.name) and p.is_file())
    archive_names = {p.name for p in archives}
    log_files.extend(p for p in archives
                     if not (p.name.endswith(".gz") and p.name[:-3] in archive_names)
                     and p.stat().st_mtime >= cutoff)

    pattern = re.compile(
        r'^(\S+) \S+ \S+ \[([^\]]+)\] "GET (/(?:radio\.mp3|stream|live)(?:\?[^\s"]*)?) HTTP/[^"]+" (\d+) (\d+) "[^"]*" "([^"]*)" (\d+)?'
    )

    for lf in log_files:
        opener = gzip.open if lf.suffix == ".gz" else open
        try:
            with opener(lf, "rb") as f:
                for line in f:
                    line_str = line.decode("utf-8", errors="ignore").strip()
                    m = pattern.search(line_str)
                    if m:
                        ip, date_raw, req_path, status, bytes_sent, ua, duration = m.groups()
                        if ip in ("127.0.0.1", "::1", "localhost"):
                            continue
                        if status not in ("200", "206"):
                            continue
                        b_sent = int(bytes_sent) if bytes_sent else 0
                        dur_sec = int(duration) if duration else 0
                        ts, date_fmt = parse_access_date(date_raw)
                        if not cutoff <= ts <= now:
                            continue
                        if ip == STREAM_PROXY:
                            ip, ua = listener_identity(ip, ua)
                            if ip == STREAM_PROXY and legacy:
                                ip = legacy.get(hashlib.sha256(line_str.encode()).hexdigest(), ip)

                        if ip not in ip_data:
                            ip_data[ip] = {
                                "ip": ip,
                                "location": resolve_ip_location(ip),
                                "connections": 0,
                                "bytes": 0,
                                "seconds": 0,
                                "last_seen_ts": ts,
                                "last_seen": date_fmt,
                                "last_seen_raw": date_raw,
                                "raw_user_agent": ua,
                                "user_agent": clean_user_agent(ua),
                                "is_online": False,
                                "client_id": None
                            }
                        d = ip_data[ip]
                        d["connections"] += 1
                        d["bytes"] += b_sent
                        d["seconds"] += dur_sec
                        if ts >= d.get("last_seen_ts", 0):
                            d["last_seen_ts"] = ts
                            d["last_seen"] = date_fmt
                            d["last_seen_raw"] = date_raw
                            if ua and ua != "-":
                                d["raw_user_agent"] = ua
                                d["user_agent"] = clean_user_agent(ua)
        except FileNotFoundError:
            if lf == log_files[0]:
                raise
        except OSError as exc:
            raise RuntimeError("Не удалось прочитать журнал Icecast") from exc

    return ip_data


def _read_ip_stats_sync(active_clients, days=7, log_dir="/var/log/icecast2"):
    if days not in (7, 30):
        raise ValueError("Выберите период 7 или 30 дней")
    now = time.time()
    active_ips = {}
    for c in active_clients:
        cip = c.get("ip", "")
        if cip and cip not in ("127.0.0.1", "::1", "localhost"):
            active_ips.setdefault(cip, []).append(c)

    history = _listener_history(days, log_dir, int(now // 60))
    ip_data = {ip: row.copy() for ip, row in history.items()}
    bytes_per_second = int(os.getenv("FM_BITRATE") or 192) * 125
    for ip, sessions in active_ips.items():
        ac = sessions[0]
        ac_ua = ac.get("user_agent", "")
        ac_conn = sum(min(days * 86400, max(0, int(session.get("connected", 0)))) for session in sessions)
        if ip not in ip_data:
            ip_data[ip] = {
                "ip": ip,
                "location": ac.get("network") or resolve_ip_location(ip),
                "connections": len(sessions),
                "bytes": int(ac_conn * bytes_per_second),
                "seconds": ac_conn,
                "last_seen_ts": now,
                "last_seen": "Сейчас",
                "last_seen_raw": "online",
                "raw_user_agent": ac_ua,
                "user_agent": clean_user_agent(ac_ua),
                "is_online": True,
                "client_id": ac.get("id") if len(sessions) == 1 else None,
                "active_sessions": len(sessions)
            }
        else:
            d = ip_data[ip]
            d["is_online"] = True
            d["last_seen_ts"] = now
            d["last_seen"] = "Сейчас"
            d["client_id"] = ac.get("id") if len(sessions) == 1 else None
            d["active_sessions"] = len(sessions)
            d["connections"] += len(sessions)
            d["seconds"] += ac_conn
            d["bytes"] += int(ac_conn * bytes_per_second)
            if ac_ua and ac_ua != "-":
                d["raw_user_agent"] = ac_ua
                d["user_agent"] = clean_user_agent(ac_ua)

    stats = list(ip_data.values())
    stats.sort(key=lambda x: (1 if x["is_online"] else 0, x["last_seen_ts"], x["bytes"]), reverse=True)

    total_bytes = 0
    total_seconds = 0
    for s in stats:
        total_bytes += s["bytes"]
        total_seconds += s["seconds"]
        mb = s["bytes"] / (1024 * 1024)
        if mb >= 1024.0:
            s["traffic_str"] = f"{mb / 1024.0:.2f} ГБ"
        elif mb >= 1.0:
            s["traffic_str"] = f"{mb:.2f} МБ"
        else:
            s["traffic_str"] = f"{s['bytes'] / 1024:.1f} КБ"

        sec = s["seconds"]
        if sec >= 3600:
            s["duration_str"] = f"{sec // 3600}ч {(sec % 3600) // 60}м"
        elif sec >= 60:
            s["duration_str"] = f"{sec // 60}м {sec % 60}с"
        else:
            s["duration_str"] = f"{sec}с"

    tot_mb = total_bytes / (1024 * 1024)
    if tot_mb >= 1024.0:
        total_traffic_str = f"{tot_mb / 1024.0:.2f} ГБ"
    elif tot_mb >= 1.0:
        total_traffic_str = f"{tot_mb:.1f} МБ"
    else:
        total_traffic_str = f"{total_bytes / 1024:.0f} КБ"

    if total_seconds >= 3600:
        total_hours_str = f"{total_seconds // 3600}ч {(total_seconds % 3600) // 60}м"
    elif total_seconds >= 60:
        total_hours_str = f"{total_seconds // 60}м"
    else:
        total_hours_str = f"{total_seconds}с"

    unknown = ip_data.get(STREAM_PROXY, {})
    return {
        "total_unique": len(stats) - int(bool(unknown)),
        "unattributed_connections": unknown.get("connections", 0),
        "total_connections": sum(s["connections"] for s in stats),
        "period_days": days,
        "online_count": sum(len(sessions) for sessions in active_ips.values()),
        "online_ips": len(active_ips),
        "total_traffic_str": total_traffic_str,
        "total_hours_str": total_hours_str,
        "items": [s for s in stats if s["ip"] != STREAM_PROXY]
    }

ip_stats_lock = asyncio.Lock()


async def handle_station_ip_stats(request):
    try:
        period = request.query.get("days", "7")
        if period not in ("7", "30"):
            return web.json_response({"error": "Выберите период 7 или 30 дней", "items": []}, status=400)
        async with ip_stats_lock:
            active_clients = await radio.fetch_detailed_listeners()
            data = await asyncio.to_thread(_read_ip_stats_sync, active_clients, int(period))
        return web.json_response(data)
    except Exception as e:
        return web.json_response({"error": str(e), "items": []}, status=500)

async def handle_logs(request):
    return await asyncio.to_thread(read_logs, request.match_info.get("type", "liquidsoap"))

def read_logs(log_type):
    if log_type == "panel":
        try:
            if CONTAINER:
                return web.json_response({'log': studio_tools.tail(PANEL_LOG) or 'Лог пуст.'})
            proc = subprocess.run(["journalctl", "-u", "faerofm-panel", "-n", "80", "--no-pager"], capture_output=True, text=True)
            return web.json_response({"log": proc.stdout or "Лог пуст."})
        except Exception as e:
            return web.json_response({"log": str(e)})

    log_file = LIQUIDSOAP_LOG_FILE if log_type == "liquidsoap" else ICECAST_LOG_FILE
    if not log_file.exists():
        return web.json_response({"log": f"Файл журнала {log_file} еще не создан."})

    try:
        text = studio_tools.tail(log_file, exclude="[server:3]" if log_type == "liquidsoap" else None)
        return web.json_response({"log": text or "Лог пуст."})
    except Exception as e:
        return web.json_response({"log": f"Ошибка чтения лога: {e}"})

async def handle_services_status(request):
    services = ["faerofm-engine", "icecast2", "faerofm-panel"]
    res = {}
    if CONTAINER:
        res['faerofm-panel'] = True
        for service, port in [('icecast2', 8000), ('faerofm-engine', 8004)]:
            try:
                _, writer = await asyncio.wait_for(asyncio.open_connection('127.0.0.1', port), 1)
                writer.close()
                res[service] = True
            except OSError:
                res[service] = False
        return web.json_response({'services': res, 'success': True})
    for s in services:
        proc = await asyncio.to_thread(subprocess.run, ["systemctl", "is-active", s], capture_output=True, text=True, timeout=3)
        res[s] = proc.stdout.strip() == "active"
    return web.json_response({"services": res, "success": True})

async def handle_restart_service(request):
    data = await request.json()
    svc = data.get("service")
    if svc in ("faerofm-engine", "icecast2", "faerofm-panel"):
        restart_service(svc)
        return web.json_response({"success": True})
    return web.json_response({"success": False, "error": "Недопустимая служба"}, status=400)

playlist_sync = PlaylistSync(DATA_DIR, MUSIC_DIR, lambda: list(radio.library))


async def handle_playlist_sync_status(request):
    return web.json_response(playlist_sync.status())


async def handle_playlist_sync_config(request):
    try:
        return web.json_response(playlist_sync.update_config(await request.json()))
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)


async def handle_playlist_sync_run(request):
    try:
        data = await request.json() if request.content_type == "application/json" else {}
        if not isinstance(data, dict):
            raise ValueError("Ожидается объект JSON")
        if "url" in data and not isinstance(data["url"], str):
            raise ValueError("Укажите ссылку на плейлист")
        if "full" in data and not isinstance(data["full"], bool):
            raise ValueError("Некорректный режим загрузки")
        playlist_sync.start(data["url"] if "url" in data else None, full=data.get("full", False))
        return web.json_response(playlist_sync.status())
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)


async def handle_playlist_duplicates(request):
    pairs = playlist_sync.duplicate_list()
    by_path = {track.get("path"): track.get("request_id") for track in radio.library}
    for pair in pairs:
        stored = playlist_sync.state["duplicates"][pair["id"]]
        pair["existing_media_id"] = by_path.get(stored["existing_path"])
        downloaded = str(MUSIC_DIR / ("youtube-" + stored["video_id"] + ".mp3"))
        pair["downloaded_media_id"] = by_path.get(downloaded)
    return web.json_response(pairs)


async def handle_studio_health(request):
    warnings = []
    try:
        async with ClientSession() as session:
            async with session.get("http://127.0.0.1:8000/status-json.xsl", timeout=3) as response:
                if response.status != 200:
                    raise RuntimeError("Icecast недоступен")
                data = await response.json(content_type=None)
                sources = data.get("icestats", {}).get("source", [])
                if isinstance(sources, dict):
                    sources = [sources]
                if not any(str(item.get("listenurl", "")).split("?")[0].endswith("/radio.mp3")
                           for item in sources if isinstance(item, dict)):
                    warnings.append("Источник потока /radio.mp3 не подключён к Icecast.")
    except Exception:
        warnings.append("Не удалось проверить состояние Icecast.")
    if playlist_sync.state.get("last_error") and not (playlist_sync.task and not playlist_sync.task.done()):
        warnings.append("Ошибка последней проверки плейлиста: " + playlist_sync.state["last_error"])
    return web.json_response({"warnings": warnings})


async def handle_playlist_duplicate_resolve(request):
    if playlist_sync.task and not playlist_sync.task.done():
        return web.json_response({"error": "Дождитесь окончания автозагрузки"}, status=409)
    try:
        data = await request.json()

        deleted = False
        def delete_duplicate(path_string):
            nonlocal deleted
            track = next((t for t in radio.library if t.get("path") == path_string), None)
            path = Path(path_string)
            if not track or path.is_symlink() or not path.is_file():
                raise ValueError("Трек не найден в медиатеке; обновите страницу")
            try:
                path.resolve().relative_to(MUSIC_DIR.resolve())
            except ValueError:
                raise ValueError("Недопустимый путь к треку") from None
            if radio.track_delete_guard(str(path)) is not True:
                raise ValueError("Трек играет или подготовлен к эфиру; попробуйте позже")
            path.unlink()
            deleted = True
            radio.queue = [item for item in radio.queue if item.get("path") != str(path)]

        playlist_sync.resolve_duplicate(data.get("id"), data.get("choice"), delete_duplicate)
        if deleted:
            try:
                await radio.rescan()
                await asyncio.to_thread(radio.reload_library_in_engine)
            except Exception:
                logging.exception("Cannot refresh library after deleting duplicate")

        return web.json_response({"success": True})
    except (ValueError, OSError) as exc:
        return web.json_response({"error": str(exc)}, status=400)


@web.middleware
async def api_input_errors(request, handler):
    try:
        # Browsers send Origin on cross-site POSTs. Reject foreign origins even
        # when the LAN proxy lets a whitelisted device bypass Basic auth.
        # Non-browser local clients without Origin remain compatible.
        if request.method == "POST":
            origin = request.headers.get("Origin")
            fetch_site = request.headers.get("Sec-Fetch-Site", "").lower()
            if fetch_site == "cross-site":
                return web.json_response({"success": False, "error": "Запрос с другого сайта запрещён"}, status=403)
            if origin:
                parsed = urllib.parse.urlsplit(origin)
                if parsed.scheme not in ("http", "https") or parsed.netloc.lower() != request.host.lower():
                    return web.json_response({"success": False, "error": "Запрос с другого сайта запрещён"}, status=403)
        if request.method == "POST" and request.content_type == "application/json":
            data = await request.json()
            if not isinstance(data, dict):
                return web.json_response({"success": False, "error": "Ожидается объект JSON"}, status=400)
            for key in ("id", "request_id", "jingle_id", "title", "artist", "album", "year", "direction", "service", "type", "new_filename", "fade_in_curve", "fade_out_curve"):
                if key in data and data[key] is not None and not isinstance(data[key], str):
                    raise ValueError("Ожидается строка")
            for key in ("start", "end", "fade_in", "fade_out", "gain_db"):
                if key in data and data[key] is not None and not math.isfinite(float(data[key])):
                    raise ValueError("Число должно быть конечным")
            for key in ("normalize", "reverse", "save_as_new"):
                if key in data and not isinstance(data[key], bool):
                    raise ValueError("Ожидается true или false")
            for key in ("order", "order_ids", "ids"):
                if key in data and (not isinstance(data[key], list) or not all(isinstance(item, str) for item in data[key])):
                    raise ValueError("Ожидается массив идентификаторов")
        response = await handler(request)
        if (request.method == "GET" and isinstance(response, web.Response)
                and response.content_type in ("text/css", "application/javascript", "text/html", "application/json")
                and request.path != "/login" and (response.content_length or 0) >= 2048):
            response.enable_compression()
            response.headers.add("Vary", "Accept-Encoding")
        return response
    except (ValueError, TypeError):
        return web.json_response({"success": False, "error": "Некорректные параметры запроса"}, status=400)

def make_app():
    app = web.Application(client_max_size=2 * 1024**3, middlewares=[api_input_errors])  # до 2 ГБ: FLAC/WAV через панель

    if CONTAINER:
        import studio_auth
        studio_auth.install(app, STATION, os.environ.pop('FM_STUDIO_PASSWORD'), os.environ.pop('FM_STUDIO_USER', 'admin'), site_dir=SITE_DIR)
    # Web & Assets
    app.router.add_get("/", handle_index)
    app.router.add_get("/admin", handle_index)
    app.router.add_get("/studio/{name}", handle_studio_asset)
    app.router.add_get("/favicon.ico", handle_favicon)
    app.router.add_get("/favicon.png", handle_favicon)
    app.router.add_get("/studio-logo.png", handle_studio_logo)
    app.router.add_get("/files/Cover.png", handle_default_cover)
    app.router.add_get("/files/Cover.jpg", handle_default_cover)
    app.router.add_get("/Cover.png", handle_default_cover)
    app.router.add_get("/api/art", handle_art)
    app.router.add_get("/api/requests.php", handle_art)

    # Media & Tracks
    app.router.add_get("/api/media/preview/{id}", handle_media_preview)
    app.router.add_get("/api/media/waveform/{id}", handle_media_waveform)
    app.router.add_post("/api/media/trim/{id}", handle_media_trim)
    app.router.add_get("/api/media/download/{id}", handle_media_download)
    app.router.add_post("/api/media/edit/{id}", handle_media_edit)
    app.router.add_post("/api/media/upload", handle_media_upload)
    app.router.add_post("/api/media/delete/{id}", handle_media_delete)
    app.router.add_get("/api/podcasts", handle_podcasts_list)
    app.router.add_post("/api/podcasts/upload", handle_podcast_upload)
    app.router.add_post("/api/podcasts/schedule", handle_podcast_schedule)
    app.router.add_post("/api/podcasts/cancel", handle_podcast_cancel)
    app.router.add_post("/api/podcasts/{id}/cover", handle_podcast_cover)
    app.router.add_get("/api/podcasts/{id}/{kind:cover|preview}", handle_podcast_file)
    app.router.add_post("/api/podcasts/{id}/{action:play|delete|restore-cover}", handle_podcast_action)
    app.router.add_post("/api/podcasts/{id}/metadata", handle_podcast_metadata)

    # Audio Studio Editor

    # Jingles
    app.router.add_get("/api/jingles", handle_jingles_list)
    app.router.add_post("/api/jingles/play", handle_jingle_play)
    app.router.add_post("/api/jingles/upload", handle_jingle_upload)
    app.router.add_post("/api/jingles/delete/{id}", handle_jingle_delete)
    app.router.add_get("/api/jingles/preview/{id}", handle_jingle_preview)
    app.router.add_post("/api/jingles/config", handle_jingle_config)

    # Station & Engine
    app.router.add_get("/api/nowplaying/1", handle_nowplaying)
    app.router.add_get("/api/station/1/requests", handle_requests_list)
    app.router.add_post("/api/station/1/request/{id}", handle_request_submit)
    app.router.add_post("/api/station/1/request", handle_request_submit)
    app.router.add_post("/api/station/1/requests", handle_request_submit)
    app.router.add_post("/api/station/1/library/upload", handle_library_upload)
    app.router.add_post("/api/station/1/library/delete/{id}", handle_library_delete)
    app.router.add_get("/api/station/1/queue", handle_station_queue)
    app.router.add_get("/api/station/1/orders", handle_recent_orders)
    app.router.add_post("/api/station/1/queue/remove/{id}", handle_queue_remove)
    app.router.add_post("/api/station/1/queue/play_now/{id}", handle_queue_play_now)
    app.router.add_post("/api/station/1/queue/move", handle_queue_move)
    app.router.add_post("/api/station/1/queue/reorder", handle_queue_reorder)
    app.router.add_post("/api/station/1/queue/shuffle", handle_queue_shuffle)
    app.router.add_post("/api/station/1/queue/clear", handle_queue_clear)
    app.router.add_get("/api/station/1/history", handle_station_history)
    app.router.add_get("/api/station/1/listeners", handle_station_listeners)
    app.router.add_get("/api/station/1/ip_stats", handle_station_ip_stats)
    app.router.add_post("/api/station/1/listener/kick/{id}", handle_listener_kick)
    app.router.add_post("/api/station/1/skip", handle_skip)
    app.router.add_post("/api/station/1/backend/skip", handle_skip)
    app.router.add_post("/api/station/1/rescan", handle_rescan)
    app.router.add_get("/api/playlist-sync", handle_playlist_sync_status)
    app.router.add_post("/api/playlist-sync/config", handle_playlist_sync_config)
    app.router.add_post("/api/playlist-sync/run", handle_playlist_sync_run)
    app.router.add_get("/api/playlist-sync/duplicates", handle_playlist_duplicates)
    app.router.add_get("/api/studio/health", handle_studio_health)
    studio_tools.install(app, radio, MUSIC_DIR, DATA_DIR)
    app.router.add_post("/api/playlist-sync/duplicates/resolve", handle_playlist_duplicate_resolve)

    # DSP & Logs
    app.router.add_get("/api/sound/config", handle_sound_config_get)
    app.router.add_post("/api/sound/config", handle_sound_config_post)
    app.router.add_get("/api/logs/{type}", handle_logs)
    app.router.add_get("/api/services/status", handle_services_status)
    app.router.add_post("/api/services/restart", handle_restart_service)

    return app

async def import_podcast_art():
    for item in list(podcasts.items):
        await podcasts.import_cover(item, SITE_COVERS_DIR)

async def start_background_tasks(app):
    app["podcast_art_task"] = asyncio.create_task(import_podcast_art())
    app["poll_task"] = asyncio.create_task(radio.poll_status_loop())
    app["music_watch_task"] = asyncio.create_task(radio.watch_music_library())
    app["playlist_sync_task"] = asyncio.create_task(playlist_sync.scheduler())

async def cleanup_background_tasks(app):
    app["podcast_art_task"].cancel()
    await asyncio.gather(app["podcast_art_task"], return_exceptions=True)
    app["poll_task"].cancel()
    app["music_watch_task"].cancel()
    app["playlist_sync_task"].cancel()
    await asyncio.gather(app["poll_task"], app["music_watch_task"], app["playlist_sync_task"], return_exceptions=True)
    await playlist_sync.stop()

def main():
    if CONTAINER:
        from generate_config import valid_source
        legacy = os.environ.get('FAEROFM_LEGACY_SOURCE') == '1'
        if (not valid_source(ICECAST_SOURCE_PASS) or not ICECAST_ADMIN_PASS
                or (not legacy and ICECAST_ADMIN_PASS == ICECAST_SOURCE_PASS)):
            raise SystemExit('Check Icecast credentials and use distinct passwords')
        for url in (SITE_URL, STREAM_URL):
            if not re.fullmatch(r'https?://[a-zA-Z0-9.:-]+(?:/[a-zA-Z0-9._/-]*)?', url):
                raise SystemExit('Invalid station URL')
        logging.basicConfig(level=logging.INFO, handlers=[logging.StreamHandler(),
            RotatingFileHandler(PANEL_LOG, maxBytes=2**20, backupCount=2)])
        radio.generate_radio_liq()
        Path('/run/station/ready').touch()
    app = make_app()
    app.on_startup.append(start_background_tasks)
    app.on_cleanup.append(cleanup_background_tasks)
    web.run_app(app, host="127.0.0.1", port=7492)

if __name__ == "__main__":
    main()
