import subprocess
import re
import tempfile
from pathlib import Path
import unittest

from automix import detect_silence_edges


class SilenceEdgeTests(unittest.TestCase):
    def make_audio(self, path, duration):
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
            f"aevalsrc=if(lt(t\\,4)\\,0.5*sin(2*PI*440*t)\\,0):s=8000:d={duration}",
            "-y", str(path)
        ], check=True)

    def test_short_silent_tail_is_safely_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "audio.wav"
            self.make_audio(path, 12)
            edges = detect_silence_edges(path, 12)
            self.assertIsNotNone(edges)
            self.assertEqual(edges[0], 0)
            self.assertGreater(edges[1], 4)
            self.assertLess(edges[1], 4.3)

    def test_very_long_silence_still_requires_review(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "audio.wav"
            self.make_audio(path, 16)
            self.assertIsNone(detect_silence_edges(path, 16))

    def test_cue_removes_long_silent_gap_from_transition(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first, second = root / "first.wav", root / "second.wav"
            subprocess.run([
                "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                "aevalsrc=if(lt(t\\,8)\\,0.5*sin(2*PI*440*t)\\,0):s=8000:d=16",
                "-y", str(first)
            ], check=True)
            subprocess.run([
                "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                "sine=frequency=660:duration=8", "-y", str(second)
            ], check=True)
            edges = detect_silence_edges(first, 16)
            self.assertIsNotNone(edges)
            transitions = (Path(__file__).resolve().parents[1] / "engine").joinpath("test_transitions.liq").read_text()
            automix_liq = (Path(__file__).resolve().parents[1] / "engine").joinpath("automix.liq").resolve()
            results = {}
            for name, cue in (("before", False), ("after", True)):
                entry = f'annotate:liq_cue_out="{edges[1]:.3f}":{first}' if cue else str(first)
                playlist = root / (name + ".m3u")
                playlist.write_text(entry + "\n" + str(second) + "\n")
                output = root / (name + ".wav")
                script = root / (name + ".liq")
                script.write_text(
                    "settings.init.allow_root.set(true)\nsettings.log.level.set(2)\n" + transitions +
                    f'\n%include "{automix_liq}"\n'
                    f's=playlist(loop=false,mode="normal",reload_mode="never","{playlist}")\n'
                    's=cue_cut(s)\ns=cross(duration=4.5,minimum=0.,automix_transition,s)\n'
                    f'output.file(fallible=true,on_stop=shutdown,%wav,"{output}",s)\n')
                subprocess.run(["liquidsoap", str(script)], capture_output=True, timeout=60, check=True)
                analysis = subprocess.run([
                    "ffmpeg", "-nostdin", "-hide_banner", "-v", "info", "-i", str(output),
                    "-af", "silencedetect=noise=-55dB:d=0.2", "-f", "null", "-"
                ], capture_output=True, text=True, timeout=30, check=True)
                durations = [float(value) for value in re.findall(r"silence_duration: ([0-9.]+)", analysis.stderr)]
                results[name] = max(durations, default=0)
            self.assertGreater(results["before"], 1)
            self.assertLess(results["after"], .2)
