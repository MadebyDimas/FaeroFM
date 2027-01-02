"""Read-only tools for Studio. No access to broadcast control commands."""
import asyncio
import math
from pathlib import Path
import shutil
import time

from aiohttp import web
from automix import cached


def tail(path, exclude=None):
    with path.open("rb") as stream:
        stream.seek(max(0, stream.seek(0, 2) - 256 * 1024))
        lines = stream.read().decode(errors="replace").splitlines()
    return "\n".join([line for line in lines if not exclude or exclude not in line][-80:])


def metrics(music, data, cgroup=Path("/sys/fs/cgroup")):
    def number(name, key=None):
        try:
            raw = (cgroup / name).read_text()
            if key:
                raw = dict(line.split() for line in raw.splitlines())[key]
            return int(raw)
        except (OSError, ValueError, KeyError):
            return None

    def free(path):
        try:
            return shutil.disk_usage(path).free
        except OSError:
            return None

    return dict(memory=number("memory.current"), limit=number("memory.max"),
                cpu_us=number("cpu.stat", "usage_usec"), oom=number("memory.events", "oom_kill"),
                music_free=free(music), data_free=free(data))


def transition_inputs(track, music):
    path = Path(track["path"])
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(music.resolve()):
        raise ValueError("Файл недоступен. Обновите фонотеку.")
    analysis = cached(path)
    duration = float(analysis.get("duration") or track["duration"])
    start, end = analysis.get("silence_edges") or (0, duration)
    bpm = 0
    if analysis.get("eligible"):
        start = max(start, analysis["cue_in"])
        end = min(end, analysis["cue_out"])
        bpm = analysis["bpm"]
    if not 0 <= start < end <= duration + 0.2 or end - start < 1:
        raise ValueError("Для сравнения нужны треки с известной длительностью от секунды.")
    return str(path), start, end, bpm


def preview_command(first, second, music, config, override):
    a, a_in, a_out, bpm_a = transition_inputs(first, music)
    b, b_in, b_out, bpm_b = transition_inputs(second, music)
    beat = bpm_a > 0 and bpm_b > 0 and 0.96 <= bpm_a / bpm_b <= 1.04
    overlap = 480 / bpm_a if beat else config["crossfade_duration"]
    if override is not None:
        overlap = float(override)
        if not math.isfinite(overlap) or not 0.1 <= overlap <= 30:
            raise ValueError("Длительность перехода — от 0,1 до 30 секунд.")
    overlap = min(overlap, a_out - a_in, b_out - b_in, 30)
    length_a = min(a_out - a_in, overlap + 6)
    length_b = min(b_out - b_in, overlap + 6)
    fade_in = fade_out = overlap
    if not beat and override is None:
        fade_in = min(config["fade_in"], length_b)
        fade_out = min(config["fade_out"], length_a)
    args = ["ffmpeg", "-nostdin", "-v", "error", "-filter_complex_threads", "1"]
    for path, start, duration in [(a, a_out - length_a, length_a), (b, b_in, length_b)]:
        args += ["-protocol_whitelist", "file", "-ss", str(start), "-t", str(duration),
                 "-threads", "1", "-i", path]
    fmt = "aresample=44100,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS"
    out_filter = f",afade=t=out:st={length_a-fade_out}:d={fade_out}:curve=log" if fade_out else ""
    in_filter = f",afade=t=in:d={fade_in}:curve=log" if fade_in else ""
    mix = (f"[0:a:0]{fmt}{out_filter}[a];[1:a:0]{fmt}{in_filter},"
           f"adelay={round((length_a-overlap)*1000)}:all=1[b];"
           "[a][b]amix=inputs=2:normalize=0,alimiter=limit=0.9:level=0[out]")
    return args + ["-filter_complex", mix, "-map", "[out]", "-t", "42", "-b:a", "160k",
                   "-f", "mp3", "pipe:1"], overlap


async def render(command):
    process = await asyncio.create_subprocess_exec(
        *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        audio, _ = await asyncio.wait_for(process.communicate(), timeout=25)
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    if process.returncode or not audio:
        raise ValueError("Не удалось собрать переход. Проверьте оба файла.")
    return audio


def install(app, radio, music, data):
    started = time.monotonic()
    busy = asyncio.Lock()
    previous = None

    async def diagnostics(request):
        nonlocal previous
        info = await asyncio.to_thread(metrics, music, data)
        now = time.monotonic()
        cpu = info.pop("cpu_us")
        info["cpu"] = None
        if cpu is not None:
            if previous and now - previous[0] >= 0.25:
                info["cpu"] = round(max(0, cpu - previous[1]) / (now - previous[0]) / 10000, 1)
            if not previous or now - previous[0] >= 0.25:
                previous = now, cpu
        info.update(uptime=int(now - started), listeners=radio.listeners, queue=len(radio.queue),
                    tracks=len(radio.library), online=bool(radio.now_playing_cache.get("is_online")))
        return web.json_response(info, headers={"Cache-Control": "no-store"})

    async def preview(request):
        if busy.locked():
            return web.json_response({"error": "Уже готовится другой переход."}, status=409)
        async with busy:
            try:
                params = await request.json()
                if not isinstance(params, dict):
                    raise ValueError("Выберите два трека.")
                first, second = [radio.library_by_id.get(str(params.get(key))) for key in ("first", "second")]
                if not first or not second or first is second:
                    raise ValueError("Выберите два разных трека.")
                command, overlap = await asyncio.to_thread(
                    preview_command, first, second, music, radio.sound_config, params.get("seconds"))
                audio = await render(command)
            except (OSError, asyncio.TimeoutError):
                return web.json_response({"error": "Не удалось подготовить звук вовремя."}, status=503)
            except (ValueError, TypeError, KeyError) as exc:
                return web.json_response({"error": str(exc) if isinstance(exc, ValueError)
                                          else "Проверьте параметры перехода."}, status=400)
            return web.Response(body=audio, content_type="audio/mpeg",
                                headers={"Cache-Control": "no-store", "X-Overlap": f"{overlap:.2f}"})

    app.router.add_get("/api/studio/diagnostics", diagnostics)
    app.router.add_post("/api/studio/transition", preview)
