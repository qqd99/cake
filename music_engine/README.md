# Procedural Music Generator (`procedural_symphony_v2.py`)

Self-contained procedural soundtrack engine (NumPy + SciPy, 48 kHz stereo 16-bit WAV) supporting melodic reels, acoustic piano/choir sample banks, high-energy outbreak/cyberpunk metal, Warhammer 40k gothic-industrial (Jesper Kyd style), and anime/Vocaloid rave genres.

## Setup

Requires Python 3.10+:

```bash
pip install -r requirements.txt
```

## Quick Start (No Timeline JSON Needed!)

`.timeline.json` files are now **optional** — pass `--sound-world` directly via CLI:

```bash
# Anime Rave — Turbo Eurobeat / Touhou J-Core (162 BPM, 30 s)
python procedural_symphony_v2.py --sound-world anime_turbo_eurobeat --duration 30 --no-loop --fresh -o out/eurobeat.wav

# Anime Rave — Brazilian Drift Phonk (132 BPM, seamless loop)
python procedural_symphony_v2.py --sound-world anime_drift_phonk --duration 30 --fresh -o out/phonk.wav

# Anime Rave — J-Electro Complextro / Hyper-Contrast (144 BPM)
python procedural_symphony_v2.py --sound-world anime_complextro_hyper --duration 32 --fresh -o out/complextro.wav

# Warhammer 40k Darktide — Ceremonial Cathedral March / Disposal Unit / Nightsider
python procedural_symphony_v2.py --sound-world darktide_disposal_unit --duration 36 --no-loop --fresh -o out/darktide.wav

# Outbreak Battle — Cyberpunk 16th Acid Arp or Industrial Metal Guitar
python procedural_symphony_v2.py --sound-world outbreak_industrial_guitar --duration 30 --fresh -o out/outbreak_metal.wav
```

## Using Presets (`preset/` Folder)

All `.timeline.json` templates live inside `preset/`:

- `preset/agent_reel_template.timeline.json` — 32 s seamless `reel_reveal_loop` (auto melodic Sound World)
- `preset/coraline_choir_harp.timeline.json` — 32 s plucked harp + gibberish choir (pair with `--choir-samples-dir`)
- `preset/zombie_outbreak_template.timeline.json` — 33.5 s `outbreak_cinematic` with flatline outro
- `preset/darktide_template.timeline.json` — Warhammer 40k Darktide (`darktide_auto`)
- `preset/anime_rave_template.timeline.json` — Anime / Vocaloid Rave (`anime_rave_auto`)
- `preset/chiptune_boss_template.timeline.json` — Chiptune Boss / Complextro & Shred (`chiptune_boss_auto`)

```bash
python procedural_symphony_v2.py preset/agent_reel_template.timeline.json --fresh --strict -o out/reel.wav
python procedural_symphony_v2.py preset/darktide_template.timeline.json --sound-world darktide_immortal_imperium --fresh -o out/imperium.wav
```

## Available Sound Worlds (`--sound-world`)

- **Melodic Reels:** `crystal_bell_house`, `grand_piano_pulse`, `velvet_rhodes_lofi`, `plucked_harp_cinematic`, `neon_synth_anthem`
- **Battle / Outbreak:** `outbreak_cyber_arp`, `outbreak_industrial_guitar`, `zombie_outbreak_electro`, `hyper_glitch_rush`, `industrial_tension_surge`, `outbreak_auto`
- **Warhammer 40k Darktide:** `darktide_immortal_imperium`, `darktide_disposal_unit`, `darktide_nightsider`, `darktide_auto`
- **Anime / Vocaloid Rave (Instrumental):** `anime_drift_phonk`, `anime_complextro_hyper`, `anime_turbo_eurobeat`, `anime_rave_auto`
- **Chiptune Boss / Complextro & Shred (Danimal Cannon & Zef style — 3 reference-matched engines):**
  - `chip_complextro_shred` (*Long Live The New Fresh* — 127 BPM raw Game Boy LSDJ intro -> soaring vocal-choir build -> pumping club-chiptune electro drop -> heavy complextro battle -> screaming rock shred guitar solo)
  - `chip_trance_parallel` (*Chronos* / *Parallel Processing* — 136 BPM clockwork Game Boy ostinato -> dual stereo parallel arps & 58 Hz tracker chords -> euphoric supersaw chip-trance -> filthy talking-bass complextro breakdown -> 32nd-note arpeggio finale)
  - `chip_boss_neoclassical` (*The Lunar Whale* / *Corrupted* — 109 BPM heavy glitch-hop/moombahcore stomp + djent bass chugs & 8-bit chirps -> bluesy pitch-bending Game Boy lead -> crushing complextro boss drop -> double-time 32nd-note chip-metal shred finale)
  - `chiptune_boss_auto` (auto-selects one of the three above)

## Real Sample Banks & Christmas Replica

- **Salamander Piano:** add `--voice-profile acoustic_piano --piano-samples-dir "Salamander"` (add `--piano-only` for solo piano)
- **Sonatina Choir:** add `--choir-samples-dir "Sonatina Symphonic Orchestra" --choir-mode gibberish` (see `CHOIR_SETUP_GUIDE.md`)
- **Carol of the Bells (3/4):** `python replicate_carol_of_the_bells.py -o out/carol.wav`
