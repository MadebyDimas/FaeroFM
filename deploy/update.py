#!/usr/bin/env python3
"""Update tracked application files without touching station data or secrets."""
import argparse
from datetime import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import json

REPO = Path(__file__).resolve().parents[1]
ENGINE = Path("/opt/faerofm")
SITE = Path("/var/www/fm.faero.top/site")
STATE = ENGINE / "data" / "updater-state.json"


def run(*args, cwd=None, check=True):
    return subprocess.run(args, cwd=REPO if cwd is None else cwd, check=check, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True)


def git(*args):
    return run("git", *args).stdout


def managed(name):
    if name.startswith("engine/"):
        rel = name[len("engine/"):]
        if rel.startswith("test_") or rel.endswith(".md") or "/__pycache__/" in name:
            return None
        return ENGINE / rel
    if name.startswith("site/"):
        rel = name[len("site/"):]
        if rel.startswith(("cache/", "forclient/")) or rel in ("playlist.m3u", "playlist.pls"):
            return None
        return SITE / rel
    return None


def blob(revision, name):
    result = subprocess.run(["git", "show", revision + ":" + name], cwd=REPO,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        return None
    return result.stdout


def safe_destination(path, root):
    if root.is_symlink() or not root.is_dir():
        raise RuntimeError("Рабочий каталог отсутствует или является ссылкой: " + str(root))
    relative = path.relative_to(root)
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise RuntimeError("Обнаружена ссылка в пути: " + str(current))
    if path.exists() and not path.is_file():
        raise RuntimeError("Ожидался обычный файл: " + str(path))


def plan_update(old_revision, new_revision):
    names = git("ls-tree", "-r", "--name-only", new_revision, "--", "engine", "site").splitlines()
    changes, conflicts = [], []
    intermediate = None
    for name in names:
        target = managed(name)
        if target is None:
            continue
        root = ENGINE if name.startswith("engine/") else SITE
        safe_destination(target, root)
        new = blob(new_revision, name)
        old = blob(old_revision, name)
        current = target.read_bytes() if target.exists() else None
        if current == new:
            continue
        if current is not None and current != old:
            if intermediate is None:
                intermediate = git("rev-list", "--ancestry-path", old_revision + ".." + new_revision).splitlines()
            if not any(blob(revision, name) == current for revision in intermediate):
                conflicts.append(name)
                continue
        changes.append((name, target, current, new))
    return changes, conflicts


def validate(changes):
    php = shutil.which("php")
    if any(name.endswith(".php") for name, *_ in changes) and not php:
        raise RuntimeError("Для проверки файлов сайта нужен PHP CLI")
    with tempfile.TemporaryDirectory(prefix="faerofm-update-check-") as directory:
        for name, _, _, data in changes:
            if name.endswith(".py"):
                compile(data, name, "exec")
            elif name.endswith(".php"):
                candidate = Path(directory) / "check.php"
                candidate.write_bytes(data)
                result = run(php, "-l", str(candidate), check=False)
                if result.returncode:
                    raise RuntimeError("Ошибка PHP в " + name + ": " + result.stderr.strip())


def read_baseline(default):
    if not STATE.exists():
        return default
    if STATE.is_symlink() or not STATE.is_file():
        raise RuntimeError("Недопустимый файл состояния обновлятора")
    try:
        value = json.loads(STATE.read_text(encoding="utf-8"))["revision"]
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise RuntimeError("Не удалось прочитать состояние обновлятора") from exc
    if not isinstance(value, str) or len(value) != 40 or any(c not in "0123456789abcdef" for c in value):
        raise RuntimeError("Некорректная версия в состоянии обновлятора")
    if run("git", "cat-file", "-e", value + "^{commit}", check=False).returncode:
        raise RuntimeError("Установленный коммит отсутствует в репозитории")
    return value


def write_baseline(revision):
    root = ENGINE
    safe_destination(STATE, root)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".update-state-", dir=STATE.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"revision": revision}, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, STATE)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def status_json(path):
    with urllib.request.urlopen("http://127.0.0.1:7492" + path, timeout=5) as response:
        return json.load(response)


def check_station(engine_restart):
    try:
        sync = status_json("/api/playlist-sync")
        if sync.get("running"):
            raise RuntimeError("Автозагрузка выполняется; повторите обновление позже")
        config = sync.get("config", {})
        if config.get("enabled"):
            now = datetime.now().astimezone()
            minute = now.hour * 60 + now.minute
            for value in config.get("times", []):
                hour, minutes = map(int, value.split(":"))
                if (hour * 60 + minutes - minute) % 1440 <= 5:
                    raise RuntimeError("Скоро запуск автозагрузки; повторите обновление позже")
        if run("systemctl", "is-active", "--quiet", "faerofm-automix-analyze.service",
               check=False).returncode == 0:
            raise RuntimeError("Анализ автомикса выполняется; повторите обновление позже")
        if engine_restart:
            now = status_json("/api/nowplaying/1")
            orders = status_json("/api/station/1/queue?orders_only=1")
            listeners = now.get("listeners", {}).get("current")
            if listeners is None or listeners != 0 or not isinstance(orders, list) or orders:
                raise RuntimeError("Перезапуск эфира отложен: есть слушатели, заказы или неизвестно состояние")
    except (OSError, urllib.error.URLError, ValueError, KeyError) as exc:
        raise RuntimeError("Не удалось безопасно проверить состояние станции") from exc


def replace_file(target, original, data):
    root = ENGINE if target.is_relative_to(ENGINE) else SITE
    safe_destination(target, root)
    current = target.read_bytes() if target.exists() else None
    if current != original:
        raise RuntimeError("Файл изменился во время обновления: " + str(target))
    target.parent.mkdir(parents=True, exist_ok=True)
    parent = target.parent.stat()
    stat = target.stat() if target.exists() else None
    fd, temporary = tempfile.mkstemp(prefix=".faerofm-update-", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, (stat.st_mode & 0o777) if stat else 0o644)
        if os.geteuid() == 0:
            os.chown(temporary, stat.st_uid if stat else parent.st_uid,
                     stat.st_gid if stat else parent.st_gid)
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def verify_station():
    for unit in ("faerofm-panel.service", "faerofm-engine.service", "icecast2.service"):
        if run("systemctl", "is-active", "--quiet", unit, check=False).returncode:
            raise RuntimeError("Служба не работает: " + unit)
    last_error = None
    for _ in range(12):
        try:
            health = status_json("/api/studio/health")
            print("Предупреждения станции:", len(health.get("warnings", [])))
            return
        except (OSError, ValueError, urllib.error.URLError) as exc:
            last_error = exc
            time.sleep(0.5)
    raise RuntimeError("Панель не ответила после обновления") from last_error


def main():
    parser = argparse.ArgumentParser(description="Безопасное обновление FaeroFM из origin/main")
    parser.add_argument("--dry-run", action="store_true", help="только показать план")
    args = parser.parse_args()
    if (REPO / "public").is_dir() and (REPO / "site").is_symlink():
        if args.dry_run:
            print("Локальная сборка: проверка веб-сайта из Git, без обновления движка.", flush=True)
            subprocess.run(["/usr/local/bin/site-deploy", "fm"], check=True)
            return
        raise RuntimeError("Новая структура: сайт публикуется через site-deploy fm --apply. "
                           "Движок обновляется отдельно от сайта.")
    if os.geteuid() != 0 and not args.dry_run:
        raise RuntimeError("Запустите обновление от root")
    if git("status", "--porcelain", "--untracked-files=normal").strip():
        raise RuntimeError("В репозитории есть незакоммиченные или неотслеживаемые изменения")
    if git("branch", "--show-current").strip() != "main":
        raise RuntimeError("Переключитесь на ветку main")
    old = git("rev-parse", "HEAD").strip()
    run("git", "fetch", "origin", "main")
    new = git("rev-parse", "origin/main").strip()
    if run("git", "merge-base", "--is-ancestor", old, new, check=False).returncode:
        raise RuntimeError("Локальная ветка не является предком origin/main; объедините изменения вручную")
    baseline = read_baseline(old)
    if run("git", "merge-base", "--is-ancestor", baseline, new, check=False).returncode:
        raise RuntimeError("Установленная версия не является предком origin/main")
    changes, conflicts = plan_update(baseline, new)
    if conflicts:
        raise RuntimeError("Локально изменённые файлы не будут перезаписаны:\n" + "\n".join(conflicts))
    validate(changes)
    for name, *_ in changes:
        print("Обновить:", name)
    if not changes:
        print("Рабочие файлы уже актуальны.")
    engine_restart = any(name.startswith("engine/") and name.endswith(".liq") for name, *_ in changes)
    panel_restart = any(name.startswith("engine/") and name.endswith(".py") for name, *_ in changes)
    if engine_restart:
        print("Для обновления Liquidsoap потребуется короткий перезапуск эфира.")
    if args.dry_run:
        print("Проверка завершена; файлы и службы не менялись.")
        return
    if changes:
        check_station(engine_restart)
    # Preserve a predictable checkout, but never force it over local commits.
    if old != new:
        run("git", "merge", "--ff-only", "origin/main")
    applied = 0
    try:
        for name, target, current, data in changes:
            replace_file(target, current, data)
            applied += 1
        if engine_restart:
            run("systemctl", "restart", "faerofm-engine.service")
        if panel_restart:
            run("systemctl", "restart", "faerofm-panel.service")
        if changes:
            verify_station()
        write_baseline(new)
    except Exception as exc:
        raise RuntimeError(f"Обновлено файлов: {applied} из {len(changes)}. "
                           "Обновление остановлено; автоматического отката нет. "
                           "Проверьте состояние служб и файлов.") from exc
    print("Обновление завершено.")
    if engine_restart or panel_restart:
        print("Проверьте состояние служб и прослушайте поток.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print("Обновление остановлено:", exc, file=sys.stderr)
        sys.exit(1)
