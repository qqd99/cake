# Choir Setup Guide (Sonatina Symphonic Orchestra & Custom Choir WAVs)

This package contains the complete procedural soundtrack engine (`procedural_symphony_v2.py`) and 3/4 *Carol of the Bells* renderer (`replicate_carol_of_the_bells.py`), both wired to load real multisampled choir WAV/SFZ banks via `WavChoirBank`.

---

## 1. Install Python Dependencies

Requires Python 3.10+ (NumPy + SciPy only for `.wav` files):

```bash
pip install -r requirements.txt
```

*(Optional: if a third-party choir pack uses `.flac` instead of `.wav`, also run `pip install soundfile` — or batch-convert `.flac` to `.wav` with FFmpeg.)*

---

## 2. Run with Sonatina Symphonic Orchestra Choir

Point `--choir-samples-dir` to either `Sonatina Symphonic Orchestra` or `Sonatina Symphonic Orchestra/Samples/Chorus` — `WavChoirBank` automatically filters out non-vocal orchestral instruments.

### A. Coraline-Style Plucked Harp + Bells + Real Choir (32 s Seamless Loop)
```bash
python procedural_symphony_v2.py preset/coraline_choir_harp.timeline.json ^
  --choir-samples-dir "Sonatina Symphonic Orchestra" ^
  --choir-mode gibberish ^
  --choir-ensemble 1 ^
  --fresh --strict ^
  --out out/coraline_sso_choir.wav
```

### B. Carol of the Bells (3/4 SATB) with Real SSO Choir
```bash
python replicate_carol_of_the_bells.py ^
  --choir-samples-dir "Sonatina Symphonic Orchestra" ^
  --choir-ensemble 1 ^
  --out out/carol_sso_choir.wav
```

### C. Export Isolated Stems + Beat/Drop Metadata JSON
```bash
python procedural_symphony_v2.py preset/coraline_choir_harp.timeline.json ^
  --choir-samples-dir "Sonatina Symphonic Orchestra" ^
  --choir-mode gibberish --fresh --strict ^
  --out out/coraline_sso.wav ^
  --export-stems out/stems ^
  --export-beats out/coraline_beats.json
```

---

## 3. Key CLI Flags for Choir Control

| Flag | Values | Purpose |
| :--- | :--- | :--- |
| `--choir-samples-dir PATH` | Folder path | Loads real choir `.sfz` / `.wav` samples into `WavChoirBank` |
| `--choir-mode` | `auto`, `lead`, `pad`, `satb`, `gibberish` | `gibberish` / `satb` uses choir for both melody and chord backing; `pad` keeps instrumental lead with choir chords; `lead` uses choir melody only |
| `--choir-ensemble N` | `1` to `8` (default `1`) | Keep `1` for already-recorded group choir packs (like SSO); use `2` or `3` to layer a solo vocalist pack into a chorus |
| `--piano-samples-dir PATH` | Folder path | Optional real multisampled piano WAV folder (e.g., `Salamander`) |
