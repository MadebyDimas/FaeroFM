# FaeroFM Automix

Enabled 2026-11-17. Source music files are never rewritten.

`automix.py` analyzes 40-second heads and tails via ffmpeg/librosa in a separate venv. File-stat validated JSON caches live in `/srv/Data/Faero.Top/FaeroFM/Automix`. Conservative rhythm/tempo gates reject unstable tracks. Beat cues trim at most 1.5 seconds from the beginning and 2 seconds from the end. Separate silence detection may set cues for near-silent edges up to 5 seconds at the beginning and 10 seconds at the end; longer or uncertain edges are left unchanged.

The panel annotates request/priority tracks using cached beat/cue metadata. `cue_cut` applies cue points. For analyzed pairs within +/-4% BPM, `automix.liq` uses an eight-beat-length logarithmic crossfade. SoundTouch tempo adjustment is disabled because it caused audible dropouts; BPM selection does not synchronize beats or change tempo. Other pairs and jingles use the regular transition function. Unannotated fallback-library tracks also use ordinary transitions.

Rotation follows a shuffled library cycle; user requests retain their order. Cache misses, modified files and uncertain rhythm fall back to ordinary transitions. Analysis never runs inside the panel or audio path.

`faerofm-automix-analyze.service`: queue first, then entire library; nice 10, maximum 3 CPU cores, 3 GB RAM. Timer scans new/changed tracks daily at 05:30. Existing analysis is reused. Inspect progress with journalctl -u faerofm-automix-analyze.

Validation: `python3 -m unittest -v test_automix` renders synthetic 120->124 and 124->160 transitions using `test_transitions.liq` and checks for long silence. The snapshot must be updated when production transitions change. The test does not prove beat synchronization or replace listening to real music and jingles.

Rollback: restore server.py and radio.liq from `/root/backups/faerofm-automix-20261117/`, then restart faerofm-engine and faerofm-panel; disable analyzer timer if desired. No original music needs restoring.
