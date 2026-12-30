import json
import subprocess
import tempfile
import unittest
import wave
import audioop
from pathlib import Path
import automix

class CacheTests(unittest.TestCase):
    def test_missing_and_changed_tracks_fall_back(self):
        old=automix.CACHE
        try:
            with tempfile.TemporaryDirectory() as td:
                automix.CACHE=Path(td)
                p=Path(td)/'track.mp3';p.write_bytes(b'original')
                self.assertEqual(automix.annotations(p),'')
                st=p.stat()
                d=dict(version=automix.VERSION,size=st.st_size,mtime_ns=st.st_mtime_ns,
                       eligible=True,bpm=120,cue_in=.25,cue_out=180)
                automix.cache_path(p).write_text(json.dumps(d))
                self.assertIn('liq_cross_duration="4.00000"',automix.annotations(p))
                p.write_bytes(b'changed track')
                self.assertEqual(automix.annotations(p),'')
                p.unlink();self.assertEqual(automix.annotations(p),'')
        finally:
            automix.CACHE=old

    def test_rendered_beatmatch_and_fallback(self):
        # Render the checked-in transition snapshot.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for i in range(3):
                subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-f', 'lavfi',
                                '-i', f'sine=frequency={400+i*150}:duration=8',
                                str(root / f'{i}.wav')], check=True, capture_output=True)
            playlist = root / 'list.m3u'
            playlist.write_text('\n'.join(
                f'annotate:automix_ok="1",automix_bpm="{bpm}",liq_cross_duration="2":{root}/{i}.wav'
                for i, bpm in enumerate((120, 124, 160))))
            # A secret-free snapshot: generated production radio.liq contains credentials.
            transitions = (Path(__file__).resolve().parents[1] / "src/engine").joinpath('test_transitions.liq').read_text()
            script = root / 'test.liq'
            script.write_text(
                'settings.init.allow_root.set(true)\nsettings.log.level.set(3)\n' + transitions +
                f'\n%include "{(Path(__file__).resolve().parents[1] / "src/engine").joinpath("automix.liq")}"\n'
                f's=playlist(loop=false,mode="normal",reload_mode="never","{playlist}")\n'
                's=cross(duration=4.5,automix_transition,s)\n'
                f'output.file(fallible=true,on_stop=shutdown,%wav,"{root}/mix.wav",s)\n')
            result = subprocess.run(['liquidsoap', str(script)], capture_output=True,
                                    text=True, timeout=60, check=True)
            log = result.stdout + result.stderr
            self.assertRegex(log, r'AUTOMIX compatible 120\.0* -> 124\.0*, no tempo shift')
            self.assertIn('AUTOMIX fallback: incompatible tempo', log)
            with wave.open(str(root / 'mix.wav'), 'rb') as audio:
                self.assertGreater(audio.getnframes() / audio.getframerate(), 10)
                self.assertEqual(audio.getsampwidth(), 2)
                chunk = audio.getframerate() // 10
                levels = []
                while data := audio.readframes(chunk):
                    levels.append(audioop.rms(data, 2))
                self.assertGreater(min(levels[10:-10]), 30, 'silence in rendered transition')

if __name__=='__main__':unittest.main()
