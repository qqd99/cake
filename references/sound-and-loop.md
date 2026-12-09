# Procedural Symphony v2 score, action cues, and loop

The score driver (`E:\QStuffs\recipe-reel-production\scripts\render_recipe_score.py`) resolves the linked music generator through `E:\QStuffs\recipe-reel-production\music_engine\procedural_symphony_v2.py` (junctioned to `E:\QStuffs\procedural_music_generator_final`) for every render. Use an interpreter with NumPy and SciPy, and have FFmpeg and ffprobe on PATH. The Miniconda Python at `$env:USERPROFILE/miniconda3/python.exe` has the required libraries on this workstation. Check dependency availability in the interpreter you use before rendering.

## Build the score plan

- The driver defaults to v2's `soft_rhodes` voice profile. Set `music.voice_profile` for an explicitly requested sound and use v2's supported controls such as `harmony`, `build_style`, and `drop_impact` to shape it. For the downloaded template's sound, use `"voice_profile": "progressive_house"`, `"form_name": "reel_reveal_loop"`, `"sound_world": "auto"`, `"target_bpm": "auto"`, and `"melody_engine": "expressive"`. The `velvet_rhodes_lofi` sound world selects the palette from the 105 BPM sample. Use a fresh seed for a new track or record a fixed seed to repeat a v2 render.

- Start with the [example plan](symphony-score-example.json). Top-level keys: `seconds` (exact cut duration), `music` (Symphony settings), `cues` (independent Foley). A 120 BPM loop has two-second bars. For a locked picture do not change duration or render timing to fit a bar.
- By default the driver asks for 120 BPM, symmetric loop form and strict clock validation. Choose at most one of `target_bpm` (steady), `bpm_curve` (tempo shape), or `beat_anchors` (exact seconds-to-beats locks). For an anchored loop use increasing time and beat values, anchor [0,0] and [duration, whole bars * 4], with compatible closing/opening tempo. If the clock rejects the anchors, adjust the beat counts/spacing without shifting pictured action. Read the actual tempo range and boundary tempo in the report; a beat-grid match alone is not audio seam QA.
- For an exact musical drop, pair `climax_times_s` with the same timestamp in `beat_anchors` on a whole-bar downbeat; leave at least one closing groove bar to reset. Without a downbeat anchor a climax is a hint and can land on a neighboring downbeat. Check `drop_events` and `climax_alignment`, not just the requested times. `cue_points_sec` can steer bar roles; it is not sample-accurate. Adjust seed, timbre and layer settings supported by Symphony rather than editing pitches or scheduling a new melody.
- Foley cues use absolute `at` seconds, `kind` (crack, chop, pour, boil, sear, flip, shake, plate, land, fork, dip, herbs, butter), and optional `length`, `gain` (linear), `pan` (-1 to 1). Tie each cue to actual contact or release, not the nearest music beat. Keep cooking Foley distinct; optionally use Symphony's `action_cues` with `kind: melody_duck` and `snap_16th: false` to make room around an action.
   Run the driver with the recipe score plan:

  ```powershell
  & "$env:USERPROFILE/miniconda3/python.exe" -B "E:\QStuffs\recipe-reel-production\scripts\render_recipe_score.py" "<recipe-score.json>" "<new-empty-audio-folder>"
  ```

Use `full-mix.wav` for the mux. `--music-only` writes `music.wav` and the report without cooking sounds. The driver applies Foley ducking and mastering to the review stems when creating the full mix. Save the plan and `render-report.json`. Check that the report identifies the required v2 file by path and hash and records the selected profile and seed.

- **Musical Phrase Wrapping & High-Energy Presets (`anime_drift_phonk`, `anime_complextro`, etc.):**
  - Pick `target_bpm` so `n_bars` is a clean multiple of the sound world's harmonic phrase length (for example, `16` bars at `120 BPM` for a `32.0s` 8-bar progression loop like `anime_drift_phonk` so bar 15 lands on the dominant `V -> i` turnaround into bar 0). Avoid fractional phrase remainders (such as 18 bars ending on `[0, 0]`) that chop the progression.
  - For seamless loops, open and close on `"groove"` with `taper_loop_out: false` rather than placing `"intro"` on bar 0 or the final bar (which inserts a restart riser with missing kicks across the wrap).
  - Use `cue_points_sec` to park `"breakdown"` bars on quiet tactile prep (cracking, whisking, simmering, seasoning) and `"drop_a"` / `"drop_b"` on visual reveals, pours, and hero payoffs.
  - When pairing high-energy clipped presets (`anime_drift_phonk`) with cooking sounds, lower `music.target_rms_dbfs` (e.g., `-18.5`) and boost crisp Foley gains (`0.44–0.58` transients, `0.28–0.44` continuous beds) plus `melody_duck` transients (`0.18–0.24`) so cooking actions stay clearly audible alongside the beat before `-15.0 LUFS` mastering.
  - To also save isolated instrument stems inside the same numbered `out/audio/<N>/` folder when requested, run `render_recipe_score.py` first into the empty folder, then invoke `procedural_symphony_v2.py` with the matching music JSON and `--export-stems "<out_audio_folder>/stems_<world>" -o "<out_audio_folder>/<name>.wav"`.

## Seam and encoded QA

1. Close the groove at the correct downbeat, and verify that the generator’s final phrase leads into the opening. When the finale is much brighter than the opening, taper only the bright peak layers in the last 1–2 beats, leaving the pulse intact. Carry short decay over the start using circular convolution or render two passes and extract one steady-state cycle. A tiny downlifter can support the reset, but must not hide a large energy cliff. Never fade the whole score to digital silence at the wrap just to make a waveform metric pass.
2. Work in 48 kHz lossless PCM; derive the exact number of samples from the selected duration. Check both duration and the last/first sample jump. Also compare the level and timbre of the surrounding 0.25–0.5 seconds. A seamless waveform can still sound like a hard edit. With a playback path, listen through two continuous copies at matched level, then test the encoded export. Report when only automated checks were possible.
3. Mux AAC in MP4 for broad compatibility. In a rescore copy the encoded video stream and explicitly choose the new audio, for example:
   ```sh
   ffmpeg -n -i original.mp4 -i full-mix.wav -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -b:a 256k -use_editlist 1 -movflags +faststart revised.mp4
   python scripts/verify_reel.py revised.mp4 --duration 32 --fps 60 --original-video original.mp4
   ```
   Inspect decoded samples over the declared track duration; raw packet padding differs from timeline length. Container metadata and a clean decode can't promise gapless looping in every player. A lossless WAV is the reference for testing separate from MP4 playback. Run alternate codec or loop tests in temporary working storage and publish the one verified encode that best meets the brief to the established `_final.mp4` path.
4. For new visuals omit `--original-video`. The verifier reports structural errors and seam metrics, not a perceptual verdict. If an export measures a spike or a level cliff, adjust the arrangement/decay and test a new render. Do not fix it by changing cue timing or truncating the payoff.
