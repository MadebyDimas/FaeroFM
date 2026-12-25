"""Cached, fail-open beat analysis for FaeroFM. No work on the audio thread."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
CACHE = ROOT_DIR / 'media' / 'Automix'
VERSION = 1

def cache_path(path):
    return CACHE / (hashlib.sha256(str(Path(path).resolve()).encode()).hexdigest() + '.json')

def cached(path):
    try:
        st = Path(path).stat()
        d = json.loads(cache_path(path).read_text())
        if d['version'] == VERSION and d['size'] == st.st_size and d['mtime_ns'] == st.st_mtime_ns:
            return d
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {}

def annotations(path):
    d = cached(path)
    silence = d.get('silence_edges')
    if d.get('eligible'):
        cue_in, cue_out = d["cue_in"], d["cue_out"]
        if silence:
            cue_in = max(cue_in, silence[0])
            cue_out = min(cue_out, silence[1])
        if cue_out <= cue_in:
            return ''
        return (f'automix_bpm="{d["bpm"]:.5f}",automix_ok="1",'
                f'liq_cue_in="{cue_in:.5f}",liq_cue_out="{cue_out:.5f}",'
                f'liq_cross_duration="{480/d["bpm"]:.5f}",')
    if silence:
        return f'liq_cue_in="{silence[0]:.5f}",liq_cue_out="{silence[1]:.5f}",'
    return ''

def detect_silence_edges(path, duration, threshold=-50):
    """Detect short silent edges offline; leave long or uncertain edges untouched."""
    result = subprocess.run(
        ['ffmpeg', '-nostdin', '-hide_banner', '-i', str(path),
         '-af', f'silencedetect=noise={threshold:g}dB:d=0.3', '-f', 'null', '-'],
        capture_output=True, text=True, errors='replace', timeout=120, check=True)
    events = re.findall(r'silence_(start|end):\s*([0-9.]+)', result.stderr)
    segments, start = [], None
    for kind, value in events:
        value = float(value)
        if kind == 'start':
            start = value
        elif start is not None:
            segments.append((start, value))
            start = None
    if start is not None:
        segments.append((start, duration))
    if any(a <= 0.02 and b >= duration - 0.15 for a, b in segments):
        return None
    lead = next((b for a, b in segments if a <= 0.02), 0.0)
    tail = next((a for a, b in reversed(segments) if b >= duration - 0.15), duration)
    if lead > 5 or duration - tail > 10 or tail <= lead:
        return None
    return [max(0.0, lead - 0.1), min(duration, tail + 0.1)]

def add_silence_edges(path, data, threshold=-50):
    """Add edge analysis to an existing valid cache without redoing beat analysis."""
    edges = detect_silence_edges(path, float(data['duration']), threshold)
    # The file must not have changed while ffmpeg read it.
    st = Path(path).stat()
    if data['size'] != st.st_size or data['mtime_ns'] != st.st_mtime_ns:
        raise ValueError('file changed during silence analysis')
    data['silence_edges'] = edges
    data['silence_checked'] = True
    data['silence_threshold'] = threshold
    target = cache_path(path)
    tmp = target.with_suffix('.silence.tmp')
    tmp.write_text(json.dumps(data))
    tmp.replace(target)
    return data

def analyze(path):
    import subprocess
    import numpy as np
    import librosa
    st = Path(path).stat()
    duration = float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(path)], text=True, timeout=15).strip())
    sr = 22050
    def segment(start):
        raw = subprocess.check_output(['ffmpeg','-v','error','-nostdin','-ss',str(start),'-i',str(path),'-t','40','-ac','1','-ar',str(sr),'-f','f32le','-'], timeout=45)
        y = np.frombuffer(raw, dtype='<f4')
        onset = librosa.onset.onset_strength(y=y,sr=sr,hop_length=256)
        tempo, frames = librosa.beat.beat_track(onset_envelope=onset,sr=sr,hop_length=256,trim=False)
        times = librosa.frames_to_time(frames,sr=sr,hop_length=256)
        intervals = np.diff(times)
        bpm = float(np.asarray(tempo).reshape(-1)[0])
        regularity = float(np.mean(np.abs(intervals-60/bpm)<0.06)) if len(intervals) else 0
        contrast = float(np.mean(onset[frames]) / (np.mean(onset)+1e-8)) if len(frames) else 0
        return bpm,times,regularity,contrast
    head = segment(0)
    tail_start = max(0,duration-40)
    tail = segment(tail_start)
    bpm = (head[0]+tail[0])/2
    # Do not force ambiguous or changing rhythms into beat matching.
    good = (duration>90 and 70<=bpm<=180 and abs(head[0]/tail[0]-1)<0.025
            and min(head[2],tail[2])>=0.8 and min(head[3],tail[3])>=1.25)
    starts = head[1][head[1]<=1.5]
    ends = tail[1]+tail_start
    ends = ends[(ends>=duration-2.0)&(ends<=duration-0.05)]
    good = bool(good and len(starts) and len(ends))
    result = dict(version=VERSION,path=str(path),size=st.st_size,mtime_ns=st.st_mtime_ns,
                  duration=duration,bpm=bpm,eligible=good,cue_in=float(starts[0]) if len(starts) else 0,
                  cue_out=float(ends[-1]) if len(ends) else duration,
                  regularity=min(head[2],tail[2]),contrast=min(head[3],tail[3]))
    CACHE.mkdir(parents=True,exist_ok=True)
    target=cache_path(path); tmp=target.with_suffix('.tmp');tmp.write_text(json.dumps(result));tmp.replace(target)
    return result

if __name__=='__main__':
    import sys,urllib.request
    config = ROOT_DIR / 'config' / 'config.json'
    threshold = float(json.loads(config.read_text()).get('silence_threshold', -50)) if config.exists() else -50
    if not -60 <= threshold <= -25:
        raise ValueError('Invalid silence threshold')
    paths = list(sys.argv[1:])
    if not paths:
        tracks=json.load(urllib.request.urlopen('http://127.0.0.1:7492/api/station/1/requests',timeout=10))
        paths=[t['path'] for t in tracks if t.get('path') and Path(t['path']).is_file()]
    for path in dict.fromkeys(paths):
        try:
            d=cached(path) or analyze(path)
            if not d.get('silence_checked') or d.get('silence_threshold', -50) != threshold:
                d=add_silence_edges(path, d, threshold)
            print(json.dumps({k:d[k] for k in ('path','bpm','eligible')},ensure_ascii=False),flush=True)
        except Exception as e:
            print(json.dumps({'path':path,'error':str(e)}),flush=True)
